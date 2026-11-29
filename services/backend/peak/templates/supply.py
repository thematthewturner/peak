"""Fresh template items for a skill x difficulty cell (the planner's and the timed assembler's fallback).

Fresh means never attempted by this user and not a repeat of a question she has seen: two seeds that land on the
same parameters share a fingerprint, and only one of them is ever stored. Families are interleaved so a set gets
variety, and a family listed in `avoid_families` (the family of the miss a ticket is about) is never used.
"""
from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Iterator

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ..db import now, uid
from ..models import Attempt, Item
from . import families_for
from .base import Family
from .materialize import build, refresh, store

MAX_NEW_SEEDS = 60  # per family per call: a family that keeps failing verification stops, it doesn't spin


def _fingerprint(fam: Family, item: Item) -> str | None:
    """Recomputed from the stored params with the family's CURRENT rule, so a row stored under an older fingerprint
    (linear_system_constant once included c2) still matches the identical question generated today."""
    params = json.loads(item.content or "{}").get("template", {}).get("params")
    return fam.fingerprint(params) if params is not None else None


def _cursor_ref(fam: Family, difficulty: str) -> str:
    return f"{fam.name}:cursor:{difficulty}"


def _save_cursor(db, fam: Family, difficulty: str, seed: int, row: Item | None) -> None:
    """The last seed examined for (family, difficulty), kept in one never-servable row (status "pulled", no skill)
    so a search that ends in duplicates resumes after them next time. Joins the caller's transaction."""
    if row is not None:
        row.content = json.dumps({"cursor": seed})
        return
    values = {"id": uid(), "created": now(), "version": 1, "origin": "template", "source_ref": _cursor_ref(fam, difficulty),
              "family_id": f"tpl:{fam.name}", "skill_id": None, "difficulty": difficulty, "format": fam.format,
              "benchmark_locked": False, "status": "pulled", "rights": "original", "content": json.dumps({"cursor": seed}),
              "key": "[]", "rationale": None, "source_document_id": None}
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    db.execute(insert(Item).values(**values).on_conflict_do_nothing(index_elements=["origin", "source_ref"]))


def _candidates(db, fam: Family, difficulty: str, attempted: set[str], skip: set[str]) -> Iterator[Item]:
    rows = db.scalars(select(Item).where(Item.origin == "template", Item.family_id == f"tpl:{fam.name}")).all()
    by_seed: dict[int, Item] = {}
    cursor_row = next((it for it in rows if it.source_ref == _cursor_ref(fam, difficulty)), None)
    for it in rows:
        try:
            by_seed[int((it.source_ref or "").rsplit(":", 1)[1])] = it
        except (IndexError, ValueError):
            continue  # the cursor row, or anything else that isn't a seed
    used = {_fingerprint(fam, it) for it in rows if it.id in attempted}
    present = {fp for it in by_seed.values() if (fp := _fingerprint(fam, it))}
    # 1. Already materialized and still unseen (an earlier plan made it but she never got to it), brought up to date.
    for seed in sorted(by_seed):
        it = by_seed[seed]
        if (it.difficulty == difficulty and it.status == "verified" and not it.benchmark_locked
                and it.id not in skip and _fingerprint(fam, it) not in used):
            it = refresh(db, it)
            if it is not None and _fingerprint(fam, it) not in used:
                yield it
    # 2. New seeds of this difficulty, resuming after the last examined one: the larger of the last stored seed and
    # the saved cursor, so a search that ended in duplicates doesn't re-spend its budget on them every call.
    examined = [s for s in by_seed if fam.difficulty_for(s) == difficulty]
    if cursor_row is not None:
        examined.append(json.loads(cursor_row.content or "{}").get("cursor", -1))
    start = max(examined) + 1 if examined else 0
    tries, last = 0, None
    for seed in fam.seeds_for(difficulty, start):
        if seed in by_seed:
            continue
        tries += 1
        if tries > MAX_NEW_SEEDS:
            if last is not None:
                _save_cursor(db, fam, difficulty, last, cursor_row)
            return
        last = seed
        inst = build(fam, seed)
        if not inst.ok:
            continue  # never stored, never served
        fp = fam.fingerprint(inst.params)
        if fp in present:
            continue
        present.add(fp)
        item = store(db, inst)
        if item is not None and item.id not in skip:
            yield item


def template_supply(db, user_id: str, *, skill_id: str, difficulty: str, n: int, exclude: Iterable[str] = (),
                    avoid_families: Iterable[str] = (), formats: dict[str, int] | None = None) -> list[Item]:
    """Up to `n` persisted, verified template Items for this skill and difficulty that this user has never
    attempted, none of them in `exclude` (item ids), drawn round-robin across the skill's families.

    Families already used by the items in `exclude` (the rest of the plan or module) go last, so one-at-a-time
    callers still rotate. `formats` caps the count per item format ({"numeric": 2, "mc": 1}) for a timed cell's
    numeric/MC quota. Nothing is committed: new instances join the caller's transaction."""
    exclude = set(exclude)
    avoid = set(avoid_families)
    fams = [f for f in families_for(skill_id) if f"tpl:{f.name}" not in avoid and difficulty in f.levels]
    if formats is not None:
        fams = [f for f in fams if formats.get(f.format, 0) > 0]
    if n <= 0 or not fams:
        return []
    used = Counter(db.scalars(select(Item.family_id).where(Item.id.in_(exclude)))) if exclude else Counter()
    fams.sort(key=lambda f: used[f"tpl:{f.name}"])  # stable: registry order breaks ties
    attempted = set(db.scalars(select(Attempt.item_id).where(Attempt.user_id == user_id)))
    skip = attempted | exclude
    left = dict(formats) if formats is not None else None
    streams = [(f, _candidates(db, f, difficulty, attempted, skip)) for f in fams]
    out: list[Item] = []
    while streams and len(out) < n:
        for entry in list(streams):
            fam, stream = entry
            if left is not None and left.get(fam.format, 0) <= 0:
                streams.remove(entry)
                continue
            it = next(stream, None)
            if it is None:
                streams.remove(entry)
                continue
            if it.id in skip:
                continue
            skip.add(it.id)
            out.append(it)
            if left is not None:
                left[fam.format] -= 1
            if len(out) >= n:
                break
    return out
