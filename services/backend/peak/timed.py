"""Timed engine (PRD F14, s5.7, s7; docs/V2.md W1).

Module assembly to the official blueprint, a server-held clock, draft responses, one-shot grading, pacing stats and the
stamina ladder. Storage reuses existing tables, so there is no migration:

  * a timed module is a `Session(purpose="timed", mode="timed")`; its plan JSON is `{"timed": {...}}` (item order, kind,
    stage, clock), nested so the guided planner never mistakes it for one of its own sessions;
  * drafts are append-only `Event(kind="responses")` rows keyed by the client's `seq` (>= 0); Desmos use is an
    `Event(kind="desmos")` with a negative seq, so the two never collide on (session_id, seq);
  * submit writes one append-only `Attempt` per item, keyed `timed-module:<session>:item:<item>`.

Invariants (items.py): no key, rationale or correctness leaves the server before submit; after submit a miss stays
hidden until a later cold-retry attempt exists (items.review); attempts and events are never mutated; saves and submits
are idempotent. Never a scaled score: the Module 1 route hint is always labeled an estimate.
"""
from __future__ import annotations

import json
import math
import random
import threading
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from . import items as item_svc
from .db import now as db_now
from .db import study_day
from .exam import DOMAIN_SHARES, ITEM_CAP_SECONDS, MODULES, Section
from .models import Attempt, Benchmark, Event, Item, Session, Skill
from .taxonomy import DOMAINS, OFFICIAL_SKILLS, skill_id as make_skill_id

KINDS = ("paced", "micro", "module", "hard_m2")
SECTIONS = ("math", "rw")
SECTION_NAME = {"math": "Math", "rw": "Reading and Writing"}
# Official order of domains in a module (R&W order is how Bluebook presents them).
DOMAIN_ORDER = {s: [d.key for d in DOMAINS if d.section.value == s] for s in SECTIONS}
SKILL_ORDER = {make_skill_id(d, name): i for d, names in OFFICIAL_SKILLS.items() for i, name in enumerate(names)}
DIFF_RANK = {"easy": 0, "medium": 1, "hard": 2}
ADJACENT = {"easy": ("medium",), "medium": ("easy", "hard"), "hard": ("medium",)}
# Difficulty mix per kind. Module 1 is a broad mix; Hard Module 2 is medium/hard only.
DIFF_MIX = {
    "module": {"easy": 0.3, "medium": 0.4, "hard": 0.3},
    "hard_m2": {"hard": 0.6, "medium": 0.4},
    "micro": {"easy": 0.25, "medium": 0.5, "hard": 0.25},
    "paced": {"easy": 0.25, "medium": 0.5, "hard": 0.25},
}
NUMERIC_SHARE = 0.25  # about a quarter of Math is student-produced response
SIZES = {"micro": (10, 15, 12), "paced": (5, 15, 10)}  # (min, max, default)
NUDGE_S = {"math": 60, "rw": 90}  # two-pass rule (PRD s7)
GRACE_S = 30  # after deadline + grace, the next call auto-submits
PROMOTE_ACCURACY = 0.80
PROMOTE_SESSIONS = 2
MIN_FRESH = 5  # a session needs this many fresh answers in the section to count on the ladder
KIND_STAGE = {"paced": 2, "micro": 3, "module": 4, "hard_m2": 5}
STAGES = {
    1: ("Untimed practice", "Guided sessions with no clock. Get it right first.", "paced"),
    2: ("Paced questions", "A cap on each question: 45 s for conventions, 60 s for standard math, "
                           "90 s for dense reading or hard math.", "paced"),
    3: ("Timed micro-set", "10 to 15 mixed questions at real module pace.", "micro"),
    4: ("Full module", "22 Math questions in 35 minutes, or 27 Reading and Writing questions in 32 minutes.", "module"),
    5: ("Hard Module 2", "Medium and hard only, hardest first. A hard start means you routed up.", "hard_m2"),
    6: ("Full Bluebook test", "A full practice test in Bluebook, then log the score in Progress.", "hard_m2"),
}

_LOCK = threading.RLock()  # one submit or create at a time (local single-process app; IntegrityError covers the rest)


class TimedError(ValueError):
    """`detail` is the HTTP detail: a string, or for the active-module 409 {message, active_id}."""

    def __init__(self, detail, status=422):
        super().__init__(detail if isinstance(detail, str) else detail.get("message", ""))
        self.detail = detail
        self.status = status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _out(dt: datetime) -> str:
    """Millisecond UTC timestamps with a Z: every browser's Date parses these."""
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _parse(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def attempt_key(session_id: str, item_id: str) -> str:
    # Longer than POST /api/attempts allows (80), so the public route can never pre-empt a timed attempt.
    return f"timed-module:{session_id}:item:{item_id}"


# ---- W3 hook ---------------------------------------------------------------------------------
def template_supply(db, user_id: str, *, skill_id: str, difficulty: str, n: int, exclude: set[str],
                    formats: dict[str, int] | None = None) -> list[Item]:
    """Up to `n` persisted, verified template Items (origin="template") for this skill and difficulty that this user
    hasn't attempted, none of them in `exclude` (PRD F12), at most formats[f] of each format when given. The assembler
    calls it only when a blueprint cell has no unseen official item left, and re-checks every item it gets."""
    from .templates.supply import template_supply as supply

    return supply(db, user_id, skill_id=skill_id, difficulty=difficulty, n=n, exclude=exclude, formats=formats)


# ---- assembly --------------------------------------------------------------------------------
def apportion(total: int, weights: list[float]) -> list[int]:
    """Largest-remainder split of `total` by `weights` (ties go to the earlier entry)."""
    s = sum(weights)
    if total <= 0 or s <= 0:
        return [0] * len(weights)
    raw = [total * w / s for w in weights]
    out = [int(r) for r in raw]
    for i in sorted(range(len(raw)), key=lambda i: (-(raw[i] - out[i]), i))[: total - sum(out)]:
        out[i] += 1
    return out


def cap_seconds(section: str, domain: str, difficulty: str | None) -> int:
    """Per-item caps for paced sets (PRD s5.7 stage 2)."""
    if section == "math":
        return ITEM_CAP_SECONDS["math_hard"] if difficulty == "hard" else ITEM_CAP_SECONDS["math_standard"]
    return ITEM_CAP_SECONDS["rw_conventions"] if domain == "standard_english_conventions" else ITEM_CAP_SECONDS["dense_reading"]


def module_size(kind: str, section: str, size: int | None) -> int:
    if kind in ("module", "hard_m2"):
        return MODULES[Section(section)].items
    lo, hi, default = SIZES[kind]
    if size is None:
        return default
    if not lo <= size <= hi:
        raise TimedError(f"size for {kind} must be {lo} to {hi}")
    return size


def blueprint(section: str, kind: str, n: int) -> list[tuple[str, str, int, int]]:
    """Cells of (domain, difficulty, count, numeric count) in official domain order."""
    domains = DOMAIN_ORDER[section]
    per_domain = apportion(n, [DOMAIN_SHARES[d] for d in domains])
    mix = DIFF_MIX[kind]
    cells = []
    for d, k in zip(domains, per_domain):
        for diff, c in zip(mix, apportion(k, list(mix.values()))):
            if c:
                cells.append((d, diff, c))
    numeric = int(n * NUMERIC_SHARE + 0.5) if section == "math" else 0
    return [(d, diff, c, q) for (d, diff, c), q in zip(cells, apportion(numeric, [c for _, _, c in cells]))]


REPEAT_COST = 100  # one more seen-before item costs more than any number of adjacent-difficulty swaps


def _allocate(demand: dict[str, int], tiers: list[dict[str, int]]) -> dict[tuple[int, str, str], int]:
    """How many items each difficulty cell takes from each (tier, difficulty) pool, where tier 0 is unseen and tier 1
    seen-before. A min-cost max-flow: fill as many slots as the pools allow, then use as few seen items as possible,
    then as few adjacent-difficulty swaps. Solving the tiers together keeps a scarce unseen item where no repeat can
    stand in for it, and solving across the domain keeps a scarce difficulty where nothing else can stand in for it
    (medium items fill the hard cell while easy items fill the medium one). Returns {(tier, cell, pool): count}."""
    levels = tuple(DIFF_RANK)
    src, sink = 0, 1
    cell_node = {d: 2 + i for i, d in enumerate(levels)}
    pool_node = {(t, d): 5 + 3 * t + i for t in range(len(tiers)) for i, d in enumerate(levels)}
    size = 5 + 3 * len(tiers)
    graph: list[list[list]] = [[] for _ in range(size)]
    big = sum(demand.values())

    def edge(u, v, cap, cost):
        graph[u].append([v, cap, cost, len(graph[v])])
        graph[v].append([u, 0, -cost, len(graph[u]) - 1])
        return graph[u][-1]

    for d in levels:
        edge(cell_node[d], sink, demand.get(d, 0), 0)
    for (t, d), node in pool_node.items():
        edge(src, node, tiers[t].get(d, 0), 0)
    forward = {(t, c, d): edge(pool_node[(t, d)], cell_node[c], big, REPEAT_COST * t + (0 if d == c else 1))
               for t in range(len(tiers)) for c in levels for d in (c, *ADJACENT[c])}
    while True:  # successive shortest paths; Bellman-Ford because residual edges carry negative costs
        dist, prev = [math.inf] * size, [None] * size
        dist[src] = 0
        for _ in range(size):
            changed = False
            for u in range(size):
                if dist[u] == math.inf:
                    continue
                for i, (v, cap, cost, _) in enumerate(graph[u]):
                    if cap > 0 and dist[u] + cost < dist[v]:
                        dist[v], prev[v], changed = dist[u] + cost, (u, i), True
            if not changed:
                break
        if dist[sink] == math.inf:
            break
        f, v = math.inf, sink
        while v != src:
            u, i = prev[v]
            f, v = min(f, graph[u][i][1]), u
        v = sink
        while v != src:
            u, i = prev[v]
            e = graph[u][i]
            e[1] -= f
            graph[v][e[3]][1] += f
            v = u
    return {k: big - e[1] for k, e in forward.items() if big - e[1] > 0}


class _Assembler:
    """Pools hold only selection metadata (id, skill, family, difficulty, format, domain); full items are loaded for
    the chosen ids at the end."""

    def __init__(self, db, user_id: str, section: str, kind: str, rng: random.Random):
        self.db, self.user_id, self.section, self.kind, self.rng = db, user_id, section, kind, rng
        self.allowed = ("medium", "hard") if kind == "hard_m2" else ("easy", "medium", "hard")
        self.domain_of = dict(db.execute(select(Skill.id, Skill.domain).where(Skill.section == section)).all())
        self.last_seen = dict(db.execute(
            select(Attempt.item_id, func.max(Attempt.created)).where(Attempt.user_id == user_id).group_by(Attempt.item_id)
        ).all())
        rows = db.execute(
            select(Item.id, Item.skill_id, Item.family_id, Item.difficulty, Item.format, Skill.domain)
            .join(Skill, Skill.id == Item.skill_id)
            .where(Item.status == "verified", Item.benchmark_locked.is_(False), Skill.section == section,
                   Item.origin != "template")  # template variants come in only through template_supply
            .order_by(Item.id)
        ).all()
        self.unseen: dict[tuple, list] = defaultdict(list)
        self.seen: dict[tuple, list] = defaultdict(list)
        for row in rows:
            diff = row.difficulty if row.difficulty in DIFF_RANK else (None if kind == "hard_m2" else "medium")
            if diff not in self.allowed:
                continue
            (self.seen if row.id in self.last_seen else self.unseen)[(row.domain, diff)].append(row)
        for pool in self.unseen.values():
            rng.shuffle(pool)
        for pool in self.seen.values():
            pool.sort(key=lambda it: (self.last_seen[it.id], it.id))  # least recently seen first
        self.used: set[str] = set()
        self.families: set[str] = set()
        self.skill_use: Counter = Counter()
        self.picks: list[dict] = []
        self._weak: list[str] | None = None

    def _choose(self, pool: list, fmt: str | None):
        """Spread skills and avoid repeating an item family; pool order breaks ties (random or least recent)."""
        best, best_score = None, None
        for it in pool:
            if it.id in self.used or (fmt and it.format != fmt):
                continue
            score = (bool(it.family_id and it.family_id in self.families), self.skill_use[it.skill_id])
            if best is None or score < best_score:
                best, best_score = it, score
                if score == (False, 0):
                    break
        return best

    def _add(self, item, domain: str, diff: str, source: str):
        self.used.add(item.id)
        if item.family_id:
            self.families.add(item.family_id)
        self.skill_use[item.skill_id] += 1
        self.picks.append({"item": item, "domain": domain, "difficulty": diff, "source": source,
                           "seen_before": item.id in self.last_seen})

    def _skills_weakest_first(self, domain: str) -> list[str]:
        if self._weak is None:
            from .session_plan import skill_stats
            st = skill_stats(self.db, self.user_id)

            def miss(sid):
                s = st.get(sid)
                return 1 - s["correct"] / s["attempts"] if s and s["attempts"] else 0.35
            self._weak = sorted((sid for sid in self.domain_of if not sid.startswith("micro.")),
                                key=lambda sid: (-miss(sid), sid))
        return [sid for sid in self._weak if self.domain_of.get(sid) == domain]

    def fill(self, domain: str, cells: list[tuple[str, int, int]]):
        """One domain's (difficulty, count, numeric) cells: unseen items, exact then adjacent difficulty allocated
        across the whole domain; then W3 template items; then seen-before items, allocated the same way."""
        quota = {diff: (n, numeric) for diff, n, numeric in cells}
        got = {diff: {"n": 0, "numeric": 0} for diff in quota}

        def short() -> dict[str, int]:
            return {d: n - got[d]["n"] for d, (n, _) in quota.items() if n > got[d]["n"]}

        def add(it, cell, d, source):
            self._add(it, domain, d, source)
            got[cell]["n"] += 1
            got[cell]["numeric"] += it.format == "numeric"

        def supply(pools) -> dict[str, int]:
            return {d: sum(1 for it in pools.get((domain, d), []) if it.id not in self.used) for d in self.allowed}

        def tier(pools, seen: bool, alloc: dict):
            for (cell, d), k in sorted(alloc.items(), key=lambda kv: kv[0][0] != kv[0][1]):  # exact matches first
                pool = pools.get((domain, d), [])
                for _ in range(k):
                    fmt = None
                    if self.section == "math":
                        fmt = "numeric" if got[cell]["numeric"] < quota[cell][1] else "mc"
                    it = self._choose(pool, fmt) or self._choose(pool, None)
                    if not it:
                        break
                    add(it, cell, d, "seen" if seen else ("unseen" if d == cell else "adjacent"))

        # Unseen items, planned together with the seen pool so a repeat can still cover what they can't.
        joint = _allocate(short(), [supply(self.unseen), supply(self.seen)])
        tier(self.unseen, False, {(c, d): k for (t, c, d), k in joint.items() if t == 0})
        for cell in list(short()):  # then W3 template items: the cell's numeric/MC split first, then anything
            for strict in ((True, False) if self.section == "math" else (False,)):
                for sid in self._skills_weakest_first(domain):
                    need = quota[cell][0] - got[cell]["n"]
                    if need <= 0:
                        break
                    formats = None
                    if strict:
                        numeric_left = max(0, quota[cell][1] - got[cell]["numeric"])
                        formats = {"numeric": numeric_left, "mc": max(0, need - numeric_left)}
                    for it in template_supply(self.db, self.user_id, skill_id=sid, difficulty=cell, n=need,
                                              exclude=set(self.used), formats=formats)[:need]:
                        if (not isinstance(it, Item) or it.id in self.used or not item_svc.servable(it, purpose="timed")
                                or self.domain_of.get(it.skill_id) != domain
                                or (it.difficulty or "medium") not in self.allowed
                                or (formats is not None and formats.get(it.format, 0) <= 0)):
                            continue
                        if formats is not None:
                            formats[it.format] -= 1
                        add(it, cell, cell, "template")
        # last resort: seen before (flagged, never a first exposure)
        tier(self.seen, True, {(c, d): k for (_, c, d), k in _allocate(short(), [supply(self.seen)]).items()})

    def ordered(self) -> list[dict]:
        from .session_plan import interleave
        dom_idx = {d: i for i, d in enumerate(DOMAIN_ORDER[self.section])}

        def official(p):  # R&W: domain order, same question types together, easier first
            return (dom_idx[p["domain"]], SKILL_ORDER.get(p["item"].skill_id, 99), DIFF_RANK[p["difficulty"]])

        def mixed(ps):
            return interleave(ps, self.rng)

        if self.kind in ("micro", "paced"):
            return mixed(self.picks)
        if self.kind == "module":
            if self.section == "rw":
                return sorted(self.picks, key=official)
            bands = ("easy", "medium", "hard")  # Math Module 1: easier first
        else:
            bands = ("hard", "medium")  # Hard Module 2: hardest first, for composure (PRD s7)
        out = []
        for b in bands:
            band = [p for p in self.picks if p["difficulty"] == b]
            out += sorted(band, key=official) if self.section == "rw" else mixed(band)
        return out


def assemble(db, user_id: str, section: str, kind: str, size: int | None = None, *, seed: int | None = None) -> list[dict]:
    n = module_size(kind, section, size)
    asm = _Assembler(db, user_id, section, kind, random.Random(seed))
    cells: dict[str, list] = defaultdict(list)
    for domain, diff, count, numeric in blueprint(section, kind, n):
        cells[domain].append((diff, count, numeric))
    for domain in DOMAIN_ORDER[section]:
        if cells.get(domain):
            asm.fill(domain, cells[domain])
    picks = asm.ordered()
    ids = [p["item"].id for p in picks if not isinstance(p["item"], Item)]
    full = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_(ids)))} if ids else {}
    for p in picks:
        p["item"] = full.get(p["item"].id, p["item"])
    return picks


# ---- module lifecycle --------------------------------------------------------------------------
def is_module(s: Session | None) -> bool:
    return bool(s and s.purpose == "timed" and "timed" in _plan_raw(s))


def _plan_raw(s: Session) -> dict:
    try:
        p = json.loads(s.plan or "{}")
    except ValueError:
        return {}
    return p if isinstance(p, dict) else {}


def plan(s: Session) -> dict:
    return _plan_raw(s)["timed"]


def _write(s: Session, t: dict):
    s.plan = json.dumps({"timed": t})


def submitted(s: Session) -> bool:
    return bool(plan(s).get("submit"))


def _open_modules(db, user_id: str) -> list[Session]:
    rows = db.scalars(select(Session).where(Session.user_id == user_id, Session.purpose == "timed",
                                            Session.ended.is_(None)).order_by(Session.started.desc())).all()
    return [s for s in rows if is_module(s) and not submitted(s)]


def _finished(s: Session) -> bool:
    sub = plan(s).get("submit") or {}
    return bool(sub.get("tickets_applied")) and "stamina" in sub


def settle(db, s: Session) -> Session:
    """The next call after deadline + 30 s auto-submits; a submit cut short finishes its ticket and stamina step."""
    if not submitted(s) and _now() > _parse(plan(s)["deadline_at"]) + timedelta(seconds=GRACE_S):
        submit(db, s, key="auto-submit", auto=True)
        s = db.get(Session, s.id)
    elif submitted(s) and not _finished(s):
        with _LOCK:
            db.expire_all()
            s = db.get(Session, s.id)
            _finish(db, s)
    return s


def active(db, user_id: str) -> Session | None:
    for s in _open_modules(db, user_id):
        settle(db, s)
    rows = _open_modules(db, user_id)
    return rows[0] if rows else None


def in_active_module(db, user_id: str, item_id: str) -> bool:
    """True while this item sits in her unsubmitted module: nothing about it may be revealed elsewhere."""
    s = active(db, user_id)
    return bool(s and any(e["item_id"] == item_id for e in plan(s)["items"]))


def create(db, user_id: str, section: str, kind: str, size: int | None = None, *, seed: int | None = None) -> Session:
    if section not in SECTIONS or kind not in KINDS:
        raise TimedError("Unknown section or kind")
    with _LOCK:
        db.expire_all()
        current = active(db, user_id)
        if current:
            raise TimedError({"message": "A timed module is already in progress", "active_id": current.id}, 409)
        wanted = module_size(kind, section, size)
        picks = assemble(db, user_id, section, kind, size, seed=seed)
        if not picks:
            raise TimedError("No questions are ready for a timed set yet")
        full = len(picks) == wanted
        spec = MODULES[Section(section)]
        caps = [cap_seconds(section, p["domain"], p["difficulty"]) for p in picks] if kind == "paced" else None
        if caps:
            seconds = sum(caps)
            per_cap = sorted(Counter(caps).items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            target = round(seconds / len(caps))
        else:
            seconds = round(spec.minutes * 60 * len(picks) / spec.items)
            per_cap, target = None, round(spec.seconds_per_item)
        n = len(picks)
        label = {
            "module": f"{SECTION_NAME[section]} · Module 1 of 2",
            "hard_m2": f"{SECTION_NAME[section]} · Hard Module 2",
            "micro": f"Timed set · {n} questions",
            "paced": f"Paced set · {n} questions",
        }[kind]
        if not full and kind in ("module", "hard_m2"):
            label += f" · {n} of {wanted} questions"  # a short set: practice, but no full-module ladder credit
        start = _now()
        start = start.replace(microsecond=start.microsecond // 1000 * 1000)
        t = {
            "v": 1, "section": section, "kind": kind, "label": label, "seconds_total": seconds,
            "started_at": start.isoformat(), "deadline_at": (start + timedelta(seconds=seconds)).isoformat(),
            "per_item_cap_s": per_cap, "pace": {"target_s": target, "nudge_s": NUDGE_S[section]},
            "stage_before": ladder_stage(db, user_id, section), "full": full,
            "items": [{"item_id": p["item"].id, "version": p["item"].version, "skill_id": p["item"].skill_id,
                       "domain": p["domain"],
                       "difficulty": p["difficulty"], "format": p["item"].format, "source": p["source"],
                       "seen_before": p["seen_before"], "cap_s": caps[i] if caps else None}
                      for i, p in enumerate(picks)],
            "submit": None,
        }
        s = Session(user_id=user_id, purpose="timed", mode="timed", minutes=math.ceil(seconds / 60),
                    started=start.isoformat())
        _write(s, t)
        db.add(s)
        db.commit()
        return s


def _obj(text: str | None) -> dict:
    try:
        v = json.loads(text or "{}")
    except ValueError:
        return {}
    return v if isinstance(v, dict) else {}


def drafts(db, s: Session) -> tuple[dict, int]:
    """Merged drafts and the last saved seq (0 before any save). Each item keeps the response from the highest seq
    that names it, so a delayed lower-seq save still lands for items no later save touched."""
    rows = db.scalars(select(Event).where(Event.session_id == s.id, Event.kind == "responses").order_by(Event.seq)).all()
    merged: dict = {}
    for r in rows:
        got = _obj(r.data).get("responses")
        merged.update({k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {})
    return merged, (rows[-1].seq if rows else 0)


def _last_seq(db, s: Session) -> int | None:
    return db.scalar(select(func.max(Event.seq)).where(Event.session_id == s.id, Event.kind == "responses"))


def _fresh_state(db, s: Session) -> Session:
    """Under the lock: re-read the module (a concurrent submit may have landed), then apply the deadline."""
    db.expire_all()
    return settle(db, db.get(Session, s.id))


def save(db, s: Session, seq: int, responses: dict[str, dict]) -> int:
    with _LOCK:  # a save never slips in between submit reading the drafts and committing the grades
        s = _fresh_state(db, s)
        if submitted(s):
            raise TimedError("This module is already submitted", 409)
        ids = {e["item_id"] for e in plan(s)["items"]}
        if set(responses) - ids:
            raise TimedError("Responses name a question that isn't in this module")
        if db.scalar(select(Event.id).where(Event.session_id == s.id, Event.kind == "responses", Event.seq == seq)):
            return _last_seq(db, s) or 0  # a repeated save is a no-op
        # A lower seq than the last is still stored: drafts() resolves per item, so it only fills items that no
        # higher seq has written.
        db.add(Event(session_id=s.id, seq=seq, kind="responses",
                     data=json.dumps({"responses": responses, "at": db_now()})))
        try:
            db.commit()
        except IntegrityError:  # the same seq raced in from another process: first write wins
            db.rollback()
        return _last_seq(db, s) or 0


def desmos_items(db, s: Session) -> set[str]:
    rows = db.scalars(select(Event.data).where(Event.session_id == s.id, Event.kind == "desmos")).all()
    return {_obj(d).get("item_id") for d in rows}


def record_desmos(db, s: Session, item_id: str):
    with _LOCK:
        s = _fresh_state(db, s)
        if submitted(s):
            raise TimedError("This module is already submitted", 409)
        t = plan(s)
        if t["section"] != "math":
            raise TimedError("Desmos is for Math modules")
        if item_id not in {e["item_id"] for e in t["items"]}:
            raise TimedError("That question isn't in this module")
        for _ in range(3):
            if item_id in desmos_items(db, s):
                return
            low = db.scalar(select(func.min(Event.seq)).where(Event.session_id == s.id)) or 0
            db.add(Event(session_id=s.id, seq=min(low, 0) - 1, kind="desmos",
                         data=json.dumps({"item_id": item_id, "at": db_now()})))
            try:
                db.commit()
                return
            except IntegrityError:  # another process took that seq: re-read and retry
                db.rollback()
        raise TimedError("Couldn't record that. Try again.", 409)


# ---- submit and review ---------------------------------------------------------------------------
def _limit_s(t: dict, entry: dict) -> int:
    return entry.get("cap_s") or t["pace"]["target_s"]


def _usable(item: Item | None, entry: dict) -> bool:
    """Still verified and unlocked, and the same version she was shown (a re-import that changes the question or key
    mid-module withdraws it rather than grading her answer against a different key)."""
    return bool(item and item_svc.servable(item, purpose="timed") and item.version == entry.get("version", item.version))


def _record(db, *, user_id: str, session_id: str, item: Item, answer: str | None, elapsed_ms: int,
            flags: dict, at: datetime) -> Attempt:
    """items.record_attempt for a timed submit: same invariants (append-only, idempotent key, servable, first exposure),
    except an invalid numeric entry grades as wrong with its reason instead of raising."""
    key = attempt_key(session_id, item.id)
    existing = db.scalar(select(Attempt).where(Attempt.user_id == user_id, Attempt.idempotency_key == key))
    if existing:
        return existing
    correct, entry_error = item_svc.grade(item, answer)
    if entry_error:
        correct, flags = False, {**flags, "entry_error": entry_error}
    attempt = Attempt(
        user_id=user_id, session_id=session_id, item_id=item.id, item_version=item.version,
        first_exposure=not item_svc.has_attempt(db, user_id, item.id), answer=answer or None, correct=bool(correct),
        confidence=None, elapsed_ms=elapsed_ms, flags=json.dumps(flags), idempotency_key=key,
        params=json.dumps(item_svc.attempt_params(item)),
        created=at.isoformat(timespec="microseconds"),
    )
    db.add(attempt)
    db.flush()
    return attempt


def submit(db, s: Session, *, key: str, auto: bool = False) -> dict:
    """Grade every item once. Idempotent: a repeat (any key) returns the same review."""
    with _LOCK:
        db.expire_all()  # see what a concurrent submit may have committed
        s = db.get(Session, s.id)
        if not submitted(s):
            t = plan(s)
            responses, _ = drafts(db, s)
            desmos = desmos_items(db, s)
            at = _now()
            started, deadline = _parse(t["started_at"]), _parse(t["deadline_at"])
            effective = min(at, deadline)  # an auto-submit days later still dates the work to the module
            used = max(0, min(t["seconds_total"], round((effective - started).total_seconds())))
            graded = []
            for e in t["items"]:
                item = db.get(Item, e["item_id"])
                if _usable(item, e):
                    graded.append((e, item))
            # pulled, locked or changed mid-module: not graded, and the set no longer counts as a full one
            t["full"] = bool(t.get("full")) and len(graded) == len(t["items"])
            mixed = len({e["domain"] for e, _ in graded}) >= 2  # unlabeled *mixed* evidence needs several types
            for e, item in graded:
                r = responses.get(item.id) or {}
                answer = r.get("answer")
                answer = answer.strip() if isinstance(answer, str) and answer.strip() else None
                elapsed = max(0, min(int(r.get("elapsed_ms") or 0), t["seconds_total"] * 1000))
                flags = {
                    "timed": True, "kind": t["kind"], "module_id": s.id, "flagged": bool(r.get("flagged")),
                    "eliminated": list(r.get("eliminated") or []), "answer_changes": int(r.get("changes") or 0),
                    "desmos_used": item.id in desmos, "seen_before": bool(e["seen_before"]),
                    "mixed_unlabeled": mixed, "under_pace": 0 < elapsed <= _limit_s(t, e) * 1000,  # 0 = not measured
                }
                _record(db, user_id=s.user_id, session_id=s.id, item=item, answer=answer, elapsed_ms=elapsed,
                        flags=flags, at=effective)
            t["submit"] = {"key": key, "at": at.isoformat(), "effective_at": effective.isoformat(), "auto": auto,
                           "seconds_used": used}
            _write(s, t)
            s.ended = s.ended or effective.isoformat(timespec="microseconds")
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                s = db.get(Session, s.id)
                if not submitted(s):
                    raise
        _finish(db, s)
        return review(db, s)


def _module_attempts(db, s: Session) -> list[tuple[dict, Attempt, Item]]:
    t = plan(s)
    keys = {attempt_key(s.id, e["item_id"]): e for e in t["items"]}
    atts = {a.idempotency_key: a for a in db.scalars(
        select(Attempt).where(Attempt.user_id == s.user_id, Attempt.idempotency_key.in_(list(keys))))}
    items = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_([e["item_id"] for e in t["items"]])))}
    return [(e, atts[k], items[e["item_id"]]) for k, e in keys.items() if k in atts]


def _finish(db, s: Session):
    """After grading: feed tickets (as POST /api/attempts does) and settle the stamina result. Re-runnable."""
    t = plan(s)
    sub = t["submit"]
    if sub.get("tickets_applied") and "stamina" in sub:
        return
    if not sub.get("tickets_applied"):
        from . import ticket_service
        for _, a, item in _module_attempts(db, s):
            ticket_service.apply_attempt(db, a, item)  # idempotent per attempt
        sub["tickets_applied"] = True
    if "stamina" not in sub:
        sub["stamina"] = _stamina(db, s, t)
    _write(s, t)
    db.commit()


def _fresh(rows) -> tuple[int, int]:
    fresh = [a for _, a, _ in rows if a.first_exposure and a.correct is not None]
    return sum(1 for a in fresh if a.correct), len(fresh)


def _stamina(db, s: Session, t: dict) -> dict:
    before = t["stage_before"]
    after = ladder_stage(db, s.user_id, t["section"])
    c, n = _fresh(_module_attempts(db, s))
    if after > before:
        msg = f"You moved up to stage {after}: {STAGES[after][0]}. Two strong sessions did it."
    elif n < MIN_FRESH:
        msg = "Most of these were questions you'd seen, so this one doesn't count toward moving up."
    elif before == 6:
        msg = f"{round(100 * c / n)}% on first tries. Full Bluebook tests are the real check from here."
    else:
        msg = f"{round(100 * c / n)}% on first tries. Two sessions in a row at 80% or better moves you up."
    return {"stage_before": before, "stage_after": after, "promoted": after > before, "message": msg}


def _pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    v = sorted(values)
    return round(v[max(0, math.ceil(q * len(v)) - 1)], 1)


def route_hint(correct: int, total: int) -> dict | None:
    """Coaching context only, never a score: College Board doesn't publish the routing cutoff."""
    if not total:
        return None
    acc = correct / total
    if acc >= 0.70:
        label = "Estimate: on track for the harder Module 2"
    elif acc >= 0.55:
        label = "Estimate: close to the line for the harder Module 2"
    else:
        label = "Estimate: likely the easier Module 2 this time"
    return {"label": label + ". The real cutoff isn't published.", "estimate": True}


def is_timed_attempt(a: Attempt) -> bool:
    """Written by a module's submit. Provenance is the exact server key (session + item), which no public route can
    produce (their keys stop at 80 characters), not a prefix a client could borrow."""
    return bool(a.session_id) and a.idempotency_key == attempt_key(a.session_id, a.item_id)


def _is_cold_retry(x: Attempt) -> bool:
    """What unlocks a timed miss: an answered (nonblank), unaided attempt outside any timed module."""
    if is_timed_attempt(x) or x.correct is None or not (x.answer or "").strip():
        return False
    f = _obj(x.flags)
    return not (f.get("aided") or f.get("worked_example") or f.get("timed"))


def _retry_times(db, user_id: str, item_ids) -> dict[str, list[str]]:
    rows = db.execute(select(Attempt, Session).outerjoin(Session, Session.id == Attempt.session_id).where(
        Attempt.user_id == user_id, Attempt.item_id.in_(list(item_ids)))).all()
    out: dict[str, list[str]] = defaultdict(list)
    for x, sess in rows:
        if sess is not None and sess.mode == "timed":
            continue  # anything filed under a timed session (a module or the older kind) is timed work, not a retry
        if _is_cold_retry(x):
            out[x.item_id].append(x.created)
    return out


def _retried(db, a: Attempt) -> bool:
    """A qualifying cold retry after this attempt. Earlier history on a seen-before item doesn't count."""
    return any(c > a.created for c in _retry_times(db, a.user_id, [a.item_id]).get(a.item_id, []))


def pending_retries(db, user_id: str, item_ids=None) -> dict[str, str]:
    """{item: its original miss} for items with a timed miss that hasn't had its cold retry. The original miss is the
    earliest such attempt: the one result on the item that may show as wrong. Every other attempt on the item (older
    history, a later module's answer, an aided or blank retry) stays closed whatever its grade until the retry."""
    q = select(Attempt).where(Attempt.user_id == user_id, Attempt.idempotency_key.like("timed-module:%"),
                              Attempt.correct.is_not(True))
    if item_ids is not None:
        q = q.where(Attempt.item_id.in_(list(item_ids)))
    misses = sorted((m for m in db.scalars(q) if is_timed_attempt(m)), key=lambda m: (m.created, m.id))
    if not misses:
        return {}
    retries = _retry_times(db, user_id, {m.item_id for m in misses})
    out: dict[str, str] = {}
    for m in misses:
        if m.item_id not in out and not any(c > m.created for c in retries.get(m.item_id, [])):
            out[m.item_id] = m.id
    return out


def pending_retry_item_ids(db, user_id: str, item_ids=None) -> set[str]:
    return set(pending_retries(db, user_id, item_ids))


def awaiting_cold_retry(db, user_id: str, item_id: str) -> bool:
    """A timed miss on this item hasn't had its cold retry yet, so its solution stays closed."""
    return item_id in pending_retries(db, user_id, [item_id])


def grade_hidden(db, a: Attempt) -> bool:
    """This attempt's result is not hers to see yet: its item is in her running module, or a timed miss on it awaits
    its cold retry and this isn't that original miss."""
    if a.item_id in active_item_ids(db, a.user_id):
        return True
    original = pending_retries(db, a.user_id, [a.item_id]).get(a.item_id)
    return original is not None and original != a.id


def active_item_ids(db, user_id: str) -> set[str]:
    s = active(db, user_id)
    return {e["item_id"] for e in plan(s)["items"]} if s else set()


def reserved_item_ids(db, user_id: str) -> set[str]:
    """Items in her running module, for ordinary practice selection (/api/items/next, session_plan.pick) to leave
    alone. A module past its deadline is auto-submitted first, so its items are released (and graded) right away."""
    return active_item_ids(db, user_id)


def closed_item_ids(db, user_id: str) -> set[str]:
    """Items whose correctness stays hidden right now: in her running module, or a timed miss awaiting its retry."""
    return active_item_ids(db, user_id) | pending_retry_item_ids(db, user_id)


def review_attempt(db, a: Attempt, item: Item, session: Session | None = None, *,
                   hidden: set[str] | None = None, pending: dict[str, str] | None = None) -> dict:
    """The one reveal decision for any attempt (POST /api/attempts, GET /api/attempts/{id}/review, module reviews):
    nothing while a timed session runs or while the item sits in her running module; nothing for any attempt on an
    item whose timed miss awaits its cold retry; everything else per items.review."""
    closed = {"attempt_id": a.id, "correct": None, "revealed": False}
    if session is not None and session.mode == "timed" and session.ended is None:
        return closed
    if item.id in (hidden if hidden is not None else active_item_ids(db, a.user_id)):
        return closed
    pending = pending if pending is not None else pending_retries(db, a.user_id, [item.id])
    if item.id in pending:
        # Only the original timed miss says "wrong"; every other attempt (older history, a later module's answer, an
        # aided or blank retry) shows the same closed result whatever its grade, so none can be used to test an answer.
        original = pending[item.id] == a.id
        return {"attempt_id": a.id, "correct": False if original else None, "revealed": False, "needs_cold_retry": True}
    return item_svc.review(db, a, item, timed=False)


def review(db, s: Session) -> dict:
    """ModuleReview. Reveal state is live: a miss reveals once its own cold retry exists. A row is redacted (no answer,
    counted as wrong) while its item is in her running module, or while a timed miss on it awaits its cold retry and this
    row isn't that original miss, whatever its grade. Correct totals use the redacted values."""
    t = plan(s)
    sub = t["submit"]
    desmos = desmos_items(db, s)
    rows = _module_attempts(db, s)
    hidden = active_item_ids(db, s.user_id)
    pending = pending_retries(db, s.user_id, [item.id for _, _, item in rows])
    out, by_domain = [], {}
    for e, a, item in rows:
        flags = _obj(a.flags)
        rv = review_attempt(db, a, item, hidden=hidden, pending=pending)
        redacted = item.id in hidden or (item.id in pending and pending[item.id] != a.id)  # whatever its grade
        elapsed = a.elapsed_ms or 0
        row = {
            "n": len(out) + 1, "item_id": item.id, "attempt_id": a.id, "skill_id": item.skill_id, "domain": e["domain"],
            "answer": None if redacted else a.answer, "correct": False if redacted else bool(a.correct),
            "elapsed_ms": elapsed, "flagged": bool(flags.get("flagged")),
            "over_pace": elapsed > _limit_s(t, e) * 1000, "revealed": rv["revealed"],
            "entry_error": None if redacted else flags.get("entry_error"), "seen_before": bool(e["seen_before"]),
            "desmos_used": item.id in desmos, "redacted": redacted,
        }
        if rv["revealed"]:
            row["key"], row["rationale"] = rv["key"], rv["rationale"]
            if rv.get("solutions"):  # template items: both paths, only once the row is revealed
                row["solutions"] = rv["solutions"]
        out.append(row)
        d = by_domain.setdefault(e["domain"], {"correct": 0, "total": 0})
        d["correct"] += row["correct"]
        d["total"] += 1
    secs = [r["elapsed_ms"] / 1000 for r in out if r["elapsed_ms"] > 0]
    tail = [r["elapsed_ms"] for r in out[len(out) - math.ceil(len(out) / 4):] if r["elapsed_ms"] > 0] if out else []
    fresh = [(r, a) for r, (_, a, _) in zip(out, rows) if a.first_exposure]
    stamina = sub.get("stamina") or _stamina(db, s, t)
    if any(r["redacted"] for r in out) and not stamina["promoted"]:
        # its first-try percentage would let the visible rows give the hidden ones away
        stamina = {**stamina, "message": "Some results here stay hidden while you work on those questions again."}
    return {
        # answered and blank come from what she submitted, which redaction hides but doesn't change
        "module_id": s.id, "total": len(out), "answered": sum(1 for _, a, _ in rows if a.answer is not None),
        "correct": sum(1 for r in out if r["correct"]), "seconds_used": sub["seconds_used"],
        "by_domain": by_domain,
        "route_hint": route_hint(sum(1 for r, _ in fresh if r["correct"]), len(fresh)) if t["kind"] == "module" else None,
        "pacing": {
            "p50_s": _pct(secs, 0.5), "p90_s": _pct(secs, 0.9),
            "over_nudge": sum(1 for r in out if r["elapsed_ms"] > t["pace"]["nudge_s"] * 1000),
            "blanks": sum(1 for _, a, _ in rows if a.answer is None),
            # measured items only; 0.0 when none of the last quarter has a recorded time
            "last_quarter_s_per_item": round(sum(tail) / 1000 / len(tail), 1) if tail else 0.0,
        },
        "items": out,
        "stamina": stamina,
    }


def view(db, s: Session) -> dict:
    """TimedModule: student-safe items in test order, drafts and the server clock. Never a key before submit."""
    t = plan(s)
    found = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_([e["item_id"] for e in t["items"]])))}
    items = []
    for e in t["items"]:
        it = found.get(e["item_id"])
        if _usable(it, e):
            items.append({**item_svc.student_safe(it), "seen_before": bool(e["seen_before"]), "cap_s": e.get("cap_s")})
    responses, seq = drafts(db, s)
    done = submitted(s)
    rv = review(db, s) if done else None
    for r in rv["items"] if rv else []:
        if r["redacted"]:
            responses.pop(r["item_id"], None)  # her old draft would give the redacted answer away
    return {
        "id": s.id, "section": t["section"], "kind": t["kind"], "label": t["label"],
        "seconds_total": t["seconds_total"], "started_at": _out(_parse(t["started_at"])),
        "deadline_at": _out(_parse(t["deadline_at"])), "server_now": _out(_now()),
        "per_item_cap_s": t["per_item_cap_s"], "pace": t["pace"], "items": items,
        "responses": responses, "saved_seq": seq, "submitted": done, "review": rv,
    }


# ---- stamina ladder (PRD s5.7): derived from history, never stored ----------------------------------
def _groups(db, user_id: str, section: str) -> dict[int, list[tuple[str, int, int]]]:
    """Per stage, chronological (when, fresh correct, fresh total) for each session that counts."""
    rows = db.execute(
        select(Attempt.session_id, Attempt.created, Attempt.correct, Attempt.flags)
        .join(Item, Item.id == Attempt.item_id).join(Skill, Skill.id == Item.skill_id)
        .where(Attempt.user_id == user_id, Attempt.first_exposure.is_(True), Attempt.correct.is_not(None),
               Skill.section == section)
    ).all()
    sessions = {s.id: s for s in db.scalars(select(Session).where(Session.user_id == user_id))}
    acc: dict[tuple[int, str], list] = {}
    for sid, created, correct, flags in rows:
        f = json.loads(flags or "{}")
        if f.get("aided") or f.get("worked_example") or f.get("cold_retry"):
            continue
        s = sessions.get(sid) if sid else None
        if s and s.purpose == "timed":
            if not is_module(s) or not submitted(s) or not f.get("timed") or not plan(s).get("full"):
                continue  # old-style, still running, a later retry filed under it, or a short set
            key, when = (KIND_STAGE[plan(s)["kind"]], s.id), s.started
        elif s and s.mode == "timed":
            continue
        else:  # untimed practice: a guided session, or loose practice grouped by day
            key, when = (1, sid or f"day:{study_day(created).isoformat()}"), created
        g = acc.setdefault(key, [when, 0, 0])
        g[0] = min(g[0], when)
        g[1] += bool(correct)
        g[2] += 1
    out: dict[int, list] = defaultdict(list)
    for (stage, _), (when, c, n) in acc.items():
        if n >= MIN_FRESH:
            out[stage].append((when, c, n))
    for g in out.values():
        g.sort()
    return out


def _walk(groups: dict[int, list[tuple[str, int, int]]]) -> tuple[int, list[tuple[str, int, int]]]:
    """Replay her history in order. Only sessions at her current stage count toward it; two in a row with pooled
    fresh accuracy of 80% or better move her up. She can practice any stage, but that never skips a rung.
    Returns (stage, the counted sessions at that stage)."""
    stage, window = 1, []
    for when, st, c, n in sorted((g[0], st, g[1], g[2]) for st, gs in groups.items() for g in gs):
        if stage == 6:
            break
        if st != stage:
            continue
        window.append((when, c, n))
        last = window[-PROMOTE_SESSIONS:]
        if len(last) == PROMOTE_SESSIONS and sum(g[1] for g in last) / sum(g[2] for g in last) >= PROMOTE_ACCURACY:
            stage, window = stage + 1, []
    return stage, window


def ladder_stage(db, user_id: str, section: str) -> int:
    return _walk(_groups(db, user_id, section))[0]


def stage_view(db, user_id: str, section: str) -> dict:
    stage, here = _walk(_groups(db, user_id, section))
    name, detail, recommended = STAGES[stage]
    if stage == 6:
        count = db.scalar(select(func.count()).select_from(Benchmark).where(
            Benchmark.user_id == user_id, Benchmark.series.in_(["bluebook_clean", "bluebook_exposed"]),
            (Benchmark.math_score if section == "math" else Benchmark.rw_score).is_not(None))) or 0
        recent, rule = None, "Top of the ladder. Keep logging full Bluebook tests in Progress."
    else:
        count = len(here)
        last = here[-PROMOTE_SESSIONS:]
        recent = round(sum(g[1] for g in last) / sum(g[2] for g in last), 3) if last else None
        rule = f"80% or better on first tries over 2 sessions here moves you up to {STAGES[stage + 1][0]}."
    return {"stage": stage, "name": name, "detail": detail, "recommended": recommended, "sessions_at_stage": count,
            "recent_accuracy": recent, "promote_rule": rule}


def ladder(db, user_id: str) -> dict:
    for s in _open_modules(db, user_id):
        settle(db, s)
    return {section: stage_view(db, user_id, section) for section in SECTIONS}
