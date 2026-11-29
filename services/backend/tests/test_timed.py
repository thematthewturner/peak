import json
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from peak import timed
from peak.models import Attempt, Benchmark, Event, Item, Session, Ticket
from peak.seed import seed_skills
from peak.taxonomy import OFFICIAL_SKILLS, skill_id

MATH = ["algebra", "advanced_math", "problem_solving_data_analysis", "geometry_trigonometry"]
RW = ["craft_and_structure", "information_and_ideas", "standard_english_conventions", "expression_of_ideas"]
CHOICES = {"A": "1", "B": "2", "C": "3", "D": "4"}


@pytest.fixture(autouse=True)
def official_items_only(request, monkeypatch):
    """These tests pin the official-pool rules (fallbacks, seen-before, short sets) on a tiny bank, so the real
    template supply is off unless a test asks for it with @pytest.mark.real_templates."""
    if "real_templates" not in request.keywords:
        monkeypatch.setattr(timed, "template_supply", lambda *a, **k: [])


def bank(db, per_cell=3, domains=MATH + RW, difficulties=("easy", "medium", "hard"), **kw):
    """Original placeholder items: every skill x difficulty, a third of Math as numeric entry (key 3/2)."""
    seed_skills(db)
    start = db.scalar(select(func.count()).select_from(Item)) or 0
    n = start
    for dom in domains:
        for name in OFFICIAL_SKILLS[dom]:
            sid = skill_id(dom, name)
            for diff in difficulties:
                for i in range(per_cell):
                    n += 1
                    numeric = dom in MATH and i % 3 == 0
                    db.add(Item(origin="official", source_ref=f"T{n}", skill_id=sid, family_id=f"fam-{n}", difficulty=diff,
                                format="numeric" if numeric else "mc", status=kw.get("status", "verified"),
                                benchmark_locked=kw.get("locked", False),
                                content=json.dumps({"stem": f"<p>Question {n}</p>", "choices": None if numeric else CHOICES}),
                                key='["3/2"]' if numeric else '["B"]', rationale=f"<p>Because {n}</p>"))
    db.commit()


def right(item):
    return "3/2" if item["format"] == "numeric" else "B"


def wrong(item):
    return "7" if item["format"] == "numeric" else "A"


def start(student, section="math", kind="module", **kw):
    r = student.post("/api/timed/modules", json={"section": section, "kind": kind, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def answers(module, fn, **extra):
    return {it["id"]: {"answer": fn(it), "flagged": False, "eliminated": [], "elapsed_ms": 40_000, "changes": 0, **extra}
            for it in module["items"]}


def submit(student, module, key="submit-0001"):
    r = student.post(f"/api/timed/modules/{module['id']}/submit", json={"idempotency_key": key})
    assert r.status_code == 200, r.text
    return r.json()


def domains_of(db, module):
    from peak.models import Skill
    out = []
    for it in module["items"]:
        out.append(db.get(Skill, it["skill_id"]).domain)
    return out


def travel(monkeypatch, seconds):
    monkeypatch.setattr(timed, "_now", lambda: datetime.now(timezone.utc) + timedelta(seconds=seconds))


def no_secrets(body):
    text = json.dumps(body)
    return "rationale" not in text and "Because" not in text and '"key"' not in text and '"correct"' not in text


# ---- assembly -------------------------------------------------------------------------------------
def test_math_module_follows_the_blueprint(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    assert m["label"] == "Math · Module 1 of 2" and m["kind"] == "module" and m["section"] == "math"
    assert len(m["items"]) == 22 and m["seconds_total"] == 35 * 60
    assert Counter(domains_of(db, m)) == {"algebra": 8, "advanced_math": 8, "problem_solving_data_analysis": 3,
                                          "geometry_trigonometry": 3}
    assert sum(it["format"] == "numeric" for it in m["items"]) == 6  # about 25%
    ranks = [timed.DIFF_RANK[it["difficulty"]] for it in m["items"]]
    assert ranks == sorted(ranks)  # easier first
    assert m["per_item_cap_s"] is None and m["pace"] == {"target_s": 95, "nudge_s": 60}
    started, deadline = (datetime.fromisoformat(m[k].replace("Z", "+00:00")) for k in ("started_at", "deadline_at"))
    assert (deadline - started).total_seconds() == 35 * 60
    assert len({it["id"] for it in m["items"]}) == 22
    assert m["responses"] == {} and m["saved_seq"] == 0 and m["submitted"] is False and m["review"] is None
    assert no_secrets(m)


def test_rw_module_is_in_official_domain_order(clients, db):
    bank(db)
    _, student = clients
    m = start(student, "rw")
    doms = domains_of(db, m)
    assert len(doms) == 27 and m["seconds_total"] == 32 * 60 and m["pace"] == {"target_s": 71, "nudge_s": 90}
    assert Counter(doms) == {"craft_and_structure": 8, "information_and_ideas": 7, "standard_english_conventions": 7,
                             "expression_of_ideas": 5}
    assert [RW.index(d) for d in doms] == sorted(RW.index(d) for d in doms)
    assert not any(it["format"] == "numeric" for it in m["items"])


def test_hard_m2_is_medium_and_hard_only_hardest_first(clients, db):
    bank(db, per_cell=1, difficulties=("hard",))  # too few hard items: falls back to medium, never to easy
    bank(db, per_cell=3, difficulties=("easy", "medium"))
    _, student = clients
    m = start(student, kind="hard_m2")
    diffs = [it["difficulty"] for it in m["items"]]
    assert len(diffs) == 22 and set(diffs) <= {"medium", "hard"} and "hard" in diffs
    assert diffs == sorted(diffs, key=lambda d: d != "hard")  # hardest first
    assert m["label"] == "Math · Hard Module 2"
    assert Counter(domains_of(db, m))["algebra"] == 8


def test_never_benchmark_locked_or_unverified(clients, db):
    bank(db, per_cell=4, domains=["algebra"], locked=True)
    bank(db, per_cell=4, domains=["algebra"], status="review")
    bank(db, per_cell=4, domains=["advanced_math", "problem_solving_data_analysis", "geometry_trigonometry"])
    _, student = clients
    m = start(student)
    served = [db.get(Item, it["id"]) for it in m["items"]]
    assert served and all(i.status == "verified" and not i.benchmark_locked for i in served)
    assert "algebra" not in domains_of(db, m)  # the cell stays short rather than serve a locked or draft item
    assert len(served) == 14 and m["seconds_total"] == round(35 * 60 * 14 / 22)


def test_unseen_first_then_seen_before_flagged_and_not_fresh(clients, db):
    bank(db, per_cell=1, domains=MATH)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    alg = db.scalars(select(Item).where(Item.skill_id.like("algebra.%")).order_by(Item.id)).all()
    seen = alg[:10]
    for i, item in enumerate(seen):
        db.add(Attempt(user_id=uid, item_id=item.id, answer="A", correct=False, idempotency_key=f"old-{i}",
                       created=(datetime.now(timezone.utc) - timedelta(days=30 - i)).isoformat()))
    db.commit()
    m = start(student)
    alg_items = [it for it in m["items"] if it["skill_id"].startswith("algebra.")]
    fresh_ids = {i.id for i in alg[10:]}
    assert len(alg_items) == 8
    assert {it["id"] for it in alg_items if not it["seen_before"]} == fresh_ids  # all 5 unseen ones used first
    old = [it for it in alg_items if it["seen_before"]]
    assert len(old) == 3 and all(it["id"] in {s.id for s in seen} for it in old)
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": answers(m, right)})
    review = submit(student, m)
    flagged = {r["item_id"]: r["seen_before"] for r in review["items"]}
    assert sum(flagged.values()) == 3
    for r in review["items"]:
        a = db.get(Attempt, r["attempt_id"])
        assert a.first_exposure is (not r["seen_before"])


def test_template_hook_fills_a_short_cell_before_seen_items(clients, db, monkeypatch):
    bank(db, per_cell=1, domains=["advanced_math", "problem_solving_data_analysis", "geometry_trigonometry"])
    seed_skills(db)
    calls = []

    def supply(db_, user_id, *, skill_id, difficulty, n, exclude, **_):
        calls.append((skill_id, difficulty, n))
        made = []
        for i in range(n):
            it = Item(origin="template", source_ref=f"lin:{skill_id}:{difficulty}:{len(calls)}:{i}", skill_id=skill_id,
                      family_id="tpl:lin", difficulty=difficulty, format="mc", status="verified",
                      content=json.dumps({"stem": "t", "choices": CHOICES}), key='["B"]')
            db_.add(it)
            made.append(it)
        db_.commit()
        return made

    monkeypatch.setattr(timed, "template_supply", supply)
    _, student = clients
    m = start(student)
    alg = [db.get(Item, it["id"]) for it in m["items"] if it["skill_id"].startswith("algebra.")]
    assert len(alg) == 8 and all(i.origin == "template" for i in alg)
    assert calls and all(c[0].startswith("algebra.") for c in calls)


def test_paced_set_carries_per_item_caps(clients, db):
    bank(db)
    _, student = clients
    m = start(student, kind="paced")
    assert len(m["items"]) == 10 and m["label"] == "Paced set · 10 questions"
    for it in m["items"]:
        assert it["cap_s"] == (90 if it["difficulty"] == "hard" else 60)
    assert m["seconds_total"] == sum(it["cap_s"] for it in m["items"]) and m["per_item_cap_s"] == 60
    student.post(f"/api/timed/modules/{m['id']}/submit", json={"idempotency_key": "submit-paced"})
    rw = start(student, "rw", "paced")
    caps = {db.get(Item, it["id"]).skill_id.split(".")[0]: it["cap_s"] for it in rw["items"]}
    assert caps["standard_english_conventions"] == 45 and caps["craft_and_structure"] == 90


def test_micro_set_size_and_pace(clients, db):
    bank(db)
    _, student = clients
    assert student.post("/api/timed/modules", json={"section": "math", "kind": "micro", "size": 20}).status_code == 422
    m = start(student, kind="micro", size=12)
    assert len(m["items"]) == 12 and m["label"] == "Timed set · 12 questions"
    assert m["seconds_total"] == round(12 * 35 * 60 / 22) and m["per_item_cap_s"] is None


def test_empty_bank_is_a_clear_error(clients, db):
    _, student = clients
    r = student.post("/api/timed/modules", json={"section": "math", "kind": "module"})
    assert r.status_code == 422 and "No questions" in r.json()["detail"]


# ---- clock, drafts, submit ----------------------------------------------------------------------
def test_nothing_revealed_before_submit(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    first = m["items"][0]
    assert student.put(f"/api/timed/modules/{m['id']}/responses",
                       json={"seq": 1, "responses": {first["id"]: {"answer": right(first)}}}).json() == {"saved_seq": 1}
    again = student.get(f"/api/timed/modules/{m['id']}").json()
    assert no_secrets(again) and again["review"] is None
    assert no_secrets(student.get("/api/timed/modules/active").json())
    # the other reveal paths refuse a question that sits in the running module
    r = student.post("/api/attempts", json={"item_id": first["id"], "idempotency_key": "peek-0001", "answer": "B"})
    assert r.status_code == 409 and "timed module" in r.json()["detail"]
    assert student.post(f"/api/items/{first['id']}/study", json={"idempotency_key": "peek-0002"}).status_code == 409
    assert db.scalar(select(func.count()).select_from(Attempt)) == 0


def test_resume_returns_drafts_and_server_remaining_time(clients, db, monkeypatch):
    bank(db)
    _, student = clients
    m = start(student)
    a, b = m["items"][:2]
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {
        a["id"]: {"answer": "C", "flagged": True, "eliminated": ["A"], "elapsed_ms": 30_000, "changes": 1}}})
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 2, "responses": {
        b["id"]: {"answer": "D", "elapsed_ms": 5000}}})
    travel(monkeypatch, 600)  # reload ten minutes later
    act = student.get("/api/timed/modules/active").json()
    assert act["id"] == m["id"] and act["saved_seq"] == 2
    assert act["responses"][a["id"]] == {"answer": "C", "flagged": True, "eliminated": ["A"], "elapsed_ms": 30_000,
                                         "changes": 1}
    assert act["responses"][b["id"]]["answer"] == "D"
    now = datetime.fromisoformat(act["server_now"].replace("Z", "+00:00"))
    deadline = datetime.fromisoformat(act["deadline_at"].replace("Z", "+00:00"))
    assert abs((deadline - now).total_seconds() - (35 * 60 - 600)) < 5
    assert act["deadline_at"] == m["deadline_at"]  # the clock never resets on reload


def test_lower_or_repeated_seq_is_ignored(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    item = m["items"][0]["id"]
    url = f"/api/timed/modules/{m['id']}/responses"
    assert student.put(url, json={"seq": 5, "responses": {item: {"answer": "B"}}}).json() == {"saved_seq": 5}
    assert student.put(url, json={"seq": 3, "responses": {item: {"answer": "C"}}}).json() == {"saved_seq": 5}
    assert student.put(url, json={"seq": 5, "responses": {item: {"answer": "D"}}}).json() == {"saved_seq": 5}
    assert student.get(f"/api/timed/modules/{m['id']}").json()["responses"][item]["answer"] == "B"
    assert db.scalar(select(func.count()).select_from(Event).where(Event.kind == "responses")) == 2  # the repeat isn't
    assert student.put(url, json={"seq": 6, "responses": {"not-in-module": {"answer": "B"}}}).status_code == 422


def test_a_delayed_lower_seq_save_still_lands_for_items_only_it_touched(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    x, y = m["items"][0], m["items"][1]
    url = f"/api/timed/modules/{m['id']}/responses"
    assert student.put(url, json={"seq": 5, "responses": {y["id"]: {"answer": "C"}}}).json() == {"saved_seq": 5}
    # seq 3 was sent earlier but arrives late; it carries X (only it) and an older value for Y
    assert student.put(url, json={"seq": 3, "responses": {x["id"]: {"answer": right(x)}, y["id"]: {"answer": "A"}}}
                       ).json() == {"saved_seq": 5}
    got = student.get(f"/api/timed/modules/{m['id']}").json()
    assert got["responses"][x["id"]]["answer"] == right(x) and got["responses"][y["id"]]["answer"] == "C"
    rows = {r["item_id"]: r for r in submit(student, m)["items"]}
    assert rows[x["id"]]["correct"] is True and rows[x["id"]]["answer"] == right(x)
    assert rows[y["id"]]["answer"] == "C"


def test_double_submit_writes_one_attempt_per_item(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": answers(m, right)})
    one = submit(student, m, "submit-aaaa")
    two = submit(student, m, "submit-aaaa")
    three = submit(student, m, "submit-other-key")
    assert one == two == three
    assert db.scalar(select(func.count()).select_from(Attempt)) == 22
    assert one["total"] == 22 and one["correct"] == 22 and one["answered"] == 22
    assert one["by_domain"]["algebra"] == {"correct": 8, "total": 8}
    flags = json.loads(db.get(Attempt, one["items"][0]["attempt_id"]).flags)
    assert {"timed", "kind", "flagged", "eliminated", "answer_changes", "desmos_used"} <= set(flags)
    assert flags["timed"] is True and flags["kind"] == "module"
    assert student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 2, "responses": {}}).status_code == 409
    got = student.get(f"/api/timed/modules/{m['id']}").json()
    assert got["submitted"] is True and got["review"]["module_id"] == m["id"]
    assert student.get("/api/timed/modules/active").json() is None


def test_auto_submit_after_deadline_plus_grace(clients, db, monkeypatch):
    bank(db)
    _, student = clients
    m = start(student)
    item = m["items"][0]
    url = f"/api/timed/modules/{m['id']}/responses"
    travel(monkeypatch, 35 * 60 + 10)  # past the deadline but inside the 30 s grace: a late save still lands
    assert student.put(url, json={"seq": 1, "responses": {item["id"]: {"answer": right(item)}}}).json() == {"saved_seq": 1}
    assert student.get(f"/api/timed/modules/{m['id']}").json()["submitted"] is False
    travel(monkeypatch, 35 * 60 + 31)
    assert student.put(url, json={"seq": 2, "responses": {item["id"]: {"answer": wrong(item)}}}).status_code == 409
    got = student.get(f"/api/timed/modules/{m['id']}").json()
    assert got["submitted"] is True and got["review"]["seconds_used"] == 35 * 60
    assert got["review"]["items"][0]["correct"] is True and got["review"]["answered"] == 1
    assert db.scalar(select(func.count()).select_from(Attempt)) == 22
    plan = json.loads(db.get(Session, m["id"]).plan)["timed"]
    assert plan["submit"]["auto"] is True


def test_expired_module_is_auto_submitted_by_the_next_create(clients, db, monkeypatch):
    bank(db)
    _, student = clients
    m = start(student, kind="micro")
    dup = student.post("/api/timed/modules", json={"section": "rw", "kind": "micro"})
    assert dup.status_code == 409 and dup.json()["detail"]["active_id"] == m["id"]
    travel(monkeypatch, 3600)
    nxt = start(student, "rw", "micro")
    assert nxt["id"] != m["id"]
    assert db.scalar(select(func.count()).select_from(Attempt).where(Attempt.session_id == m["id"])) == 12


def test_invalid_numeric_entry_is_wrong_with_its_reason(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    numeric = [it for it in m["items"] if it["format"] == "numeric"]
    bad, blank, good = numeric[0], numeric[1], numeric[2]
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {
        bad["id"]: {"answer": "1 1/2"}, blank["id"]: {"answer": ""}, good["id"]: {"answer": "1.5"}}})
    r = student.post(f"/api/timed/modules/{m['id']}/submit", json={"idempotency_key": "submit-num1"})
    assert r.status_code == 200
    rows = {x["item_id"]: x for x in r.json()["items"]}
    assert rows[bad["id"]]["correct"] is False and "Mixed" in rows[bad["id"]]["entry_error"]
    assert rows[bad["id"]]["answer"] == "1 1/2"
    assert rows[blank["id"]]["correct"] is False and rows[blank["id"]]["answer"] is None
    assert rows[good["id"]]["correct"] is True and rows[good["id"]]["entry_error"] is None
    assert r.json()["pacing"]["blanks"] == 20


def test_misses_stay_hidden_until_cold_retry(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    hit, miss = m["items"][0], m["items"][1]
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {
        hit["id"]: {"answer": right(hit)}, miss["id"]: {"answer": wrong(miss)}}})
    review = submit(student, m)
    rows = {x["item_id"]: x for x in review["items"]}
    assert rows[hit["id"]]["revealed"] is True and rows[hit["id"]]["key"] and rows[hit["id"]]["rationale"]
    assert rows[miss["id"]]["revealed"] is False and "key" not in rows[miss["id"]] and "rationale" not in rows[miss["id"]]
    aid = rows[miss["id"]]["attempt_id"]
    assert student.get(f"/api/attempts/{aid}/review").json()["revealed"] is False
    retry = student.post("/api/attempts", json={"item_id": miss["id"], "idempotency_key": "cold-0001",
                                                "answer": right(miss), "flags": {"cold_retry": True}}).json()
    assert retry["revealed"] is True
    assert student.get(f"/api/attempts/{aid}/review").json()["revealed"] is True
    after = {x["item_id"]: x for x in student.get(f"/api/timed/modules/{m['id']}").json()["review"]["items"]}
    assert after[miss["id"]]["revealed"] is True and after[miss["id"]]["key"]


def test_desmos_use_is_recorded(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    a, b = m["items"][:2]
    url = f"/api/timed/modules/{m['id']}/desmos"
    assert student.post(url, json={"item_id": a["id"]}).json() == {}
    assert student.post(url, json={"item_id": a["id"]}).json() == {}  # once per item
    assert student.post(url, json={"item_id": "nope"}).status_code == 422
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {a["id"]: {"answer": "B"}}})
    review = submit(student, m)
    by_item = {x["item_id"]: json.loads(db.get(Attempt, x["attempt_id"]).flags) for x in review["items"]}
    assert by_item[a["id"]]["desmos_used"] is True and by_item[b["id"]]["desmos_used"] is False
    assert db.scalar(select(func.count()).select_from(Event).where(Event.kind == "desmos")) == 1
    assert student.post(url, json={"item_id": a["id"]}).status_code == 409


def test_desmos_is_math_only(clients, db):
    bank(db)
    _, student = clients
    m = start(student, "rw", "micro")
    r = student.post(f"/api/timed/modules/{m['id']}/desmos", json={"item_id": m["items"][0]["id"]})
    assert r.status_code == 422


def test_review_pacing_and_route_hint(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    resp = {}
    for i, it in enumerate(m["items"]):
        resp[it["id"]] = {"answer": right(it) if i < 17 else wrong(it), "elapsed_ms": (i + 1) * 10_000,
                          "flagged": i == 3}
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": resp})
    review = submit(student, m)
    assert review["correct"] == 17 and review["answered"] == 22
    assert review["route_hint"]["estimate"] is True and "Estimate" in review["route_hint"]["label"]
    assert "score" not in json.dumps(review["route_hint"]).lower()
    p = review["pacing"]
    assert p["p50_s"] == 110.0 and p["p90_s"] == 200.0 and p["over_nudge"] == 16 and p["blanks"] == 0
    assert p["last_quarter_s_per_item"] == 195.0  # the last 6 items: 170..220 s
    assert review["items"][3]["flagged"] is True and review["items"][9]["over_pace"] is True
    assert review["items"][8]["over_pace"] is False
    micro = start(student, kind="micro")
    assert submit(student, micro, "submit-micro")["route_hint"] is None


def test_timed_miss_reopens_an_awaiting_ticket(clients, db):
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    m = start(student)
    target = m["items"][0]
    origin = db.scalars(select(Item).where(Item.skill_id == target["skill_id"], Item.id.not_in(
        [it["id"] for it in m["items"]]))).first()
    a = Attempt(user_id=uid, item_id=origin.id, answer="A", correct=False, idempotency_key="origin-01")
    db.add(a)
    db.flush()
    t = Ticket(user_id=uid, skill_id=target["skill_id"], origin_attempt_id=a.id, cause="content_gap",
               state="TRANSFER_DUE", repaired_at=(datetime.now(timezone.utc) - timedelta(days=9)).date().isoformat())
    db.add(t)
    db.commit()
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {
        target["id"]: {"answer": wrong(target)}}})
    submit(student, m)
    db.expire_all()
    assert db.get(Ticket, t.id).state == "REOPENED"


# ---- ladder ---------------------------------------------------------------------------------------
def guided(db, uid, section, correct, total=10):
    """One untimed guided session with `total` fresh answers in the section."""
    s = Session(user_id=uid, purpose="drill", mode="learning")
    db.add(s)
    db.flush()
    doms = MATH if section == "math" else RW
    pool = db.scalars(select(Item).where(Item.id.not_in(select(Attempt.item_id))).order_by(Item.id)).all()
    pool = [i for i in pool if i.skill_id.split(".")[0] in doms][:total]
    for i, item in enumerate(pool):
        db.add(Attempt(user_id=uid, session_id=s.id, item_id=item.id, answer="B", correct=i < correct,
                       idempotency_key=f"g-{s.id}-{i}"))
    db.commit()


def test_ladder_starts_at_one_and_counts_guided_practice(clients, db):
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    lad = student.get("/api/timed/ladder").json()
    assert lad["math"]["stage"] == 1 and lad["rw"]["stage"] == 1
    assert lad["math"]["recommended"] == "paced" and lad["math"]["recent_accuracy"] is None
    assert lad["math"]["sessions_at_stage"] == 0 and "80%" in lad["math"]["promote_rule"]
    guided(db, uid, "math", 9)
    lad = student.get("/api/timed/ladder").json()["math"]
    assert lad["stage"] == 1 and lad["sessions_at_stage"] == 1 and lad["recent_accuracy"] == 0.9
    guided(db, uid, "math", 7)  # pooled 16/20 = 80%: promoted
    lad = student.get("/api/timed/ladder").json()
    assert lad["math"]["stage"] == 2 and lad["math"]["recommended"] == "paced" and lad["rw"]["stage"] == 1
    assert lad["math"]["sessions_at_stage"] == 0


def test_ladder_needs_80_percent_over_two_sessions(clients, db):
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    guided(db, uid, "rw", 10)
    guided(db, uid, "rw", 5)  # pooled 75%
    assert student.get("/api/timed/ladder").json()["rw"]["stage"] == 1
    # a worked example or an aided answer never counts as fresh
    s = Session(user_id=uid, purpose="drill", mode="learning")
    db.add(s)
    db.flush()
    for i, item in enumerate(db.scalars(select(Item).where(Item.skill_id.like("craft%"),
                                                            Item.id.not_in(select(Attempt.item_id)))).all()[:6]):
        db.add(Attempt(user_id=uid, session_id=s.id, item_id=item.id, answer="B", correct=True,
                       flags=json.dumps({"aided": True}), idempotency_key=f"aided-{i}"))
    db.commit()
    assert student.get("/api/timed/ladder").json()["rw"]["stage"] == 1
    guided(db, uid, "rw", 8)  # last two: 5/10 then 8/10 = 65%; the 10/10 + 5/10 pair is 75%
    assert student.get("/api/timed/ladder").json()["rw"]["stage"] == 1
    guided(db, uid, "rw", 9)  # 8/10 + 9/10 = 85%
    assert student.get("/api/timed/ladder").json()["rw"]["stage"] == 2


def test_timed_sessions_promote_through_submit(clients, db):
    bank(db, per_cell=4)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    guided(db, uid, "math", 10)
    guided(db, uid, "math", 10)
    assert student.get("/api/timed/ladder").json()["math"]["stage"] == 2
    first = start(student, kind="paced")
    student.put(f"/api/timed/modules/{first['id']}/responses", json={"seq": 1, "responses": answers(first, right)})
    r1 = submit(student, first, "submit-p1")
    assert r1["stamina"]["stage_before"] == 2 and r1["stamina"]["stage_after"] == 2 and not r1["stamina"]["promoted"]
    assert "100% on first tries" in r1["stamina"]["message"]
    lad = student.get("/api/timed/ladder").json()["math"]
    assert lad["sessions_at_stage"] == 1 and lad["recent_accuracy"] == 1.0
    second = start(student, kind="paced")
    student.put(f"/api/timed/modules/{second['id']}/responses", json={"seq": 1, "responses": answers(second, right)})
    r2 = submit(student, second, "submit-p2")
    assert r2["stamina"] == {**r2["stamina"], "stage_before": 2, "stage_after": 3, "promoted": True}
    assert "moved up" in r2["stamina"]["message"]
    assert student.get("/api/timed/ladder").json()["math"]["recommended"] == "micro"
    # the stored result stays put even as the ladder moves on
    assert student.get(f"/api/timed/modules/{first['id']}").json()["review"]["stamina"] == r1["stamina"]


def test_stage_six_counts_bluebook_tests(clients, db, monkeypatch):
    seed_skills(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    monkeypatch.setattr(timed, "_walk", lambda groups: (6, []))
    db.add(Benchmark(user_id=uid, series="bluebook_clean", taken_on="2027-01-10", math_score=650, rw_score=600))
    db.add(Benchmark(user_id=uid, series="psat", taken_on="2026-10-10", math_score=620, rw_score=500))
    db.commit()
    six = student.get("/api/timed/ladder").json()["math"]
    assert six["stage"] == 6 and six["sessions_at_stage"] == 1 and six["recent_accuracy"] is None
    assert six["recommended"] in timed.KINDS


def test_ladder_promotion_rule_unit():
    g = [("2027-01-01", 10, 10), ("2027-01-02", 5, 10), ("2027-01-03", 8, 10), ("2027-01-04", 9, 10)]
    assert timed._walk({1: g[:3]}) == (1, g[:3]) and timed._walk({1: g})[0] == 2 and timed._walk({1: g[:1]})[0] == 1
    # practicing a higher stage never skips a rung, and only sessions after reaching a stage count there
    early = [("2027-01-01", 10, 10), ("2027-01-02", 10, 10)]
    assert timed._walk({5: early})[0] == 1
    assert timed._walk({1: [("2027-01-03", 9, 10), ("2027-01-04", 9, 10)], 2: early}) == (2, [])
    up = timed._walk({1: [("2027-01-01", 9, 10), ("2027-01-02", 9, 10)], 2: [("2027-01-03", 10, 10)]})
    assert up == (2, [("2027-01-03", 10, 10)])


def test_practicing_a_higher_stage_never_skips_a_rung(clients, db):
    bank(db, per_cell=4)
    _, student = clients
    for i in range(2):
        m = start(student, kind="hard_m2")
        student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": answers(m, right)})
        assert submit(student, m, f"submit-h{i}")["correct"] == 22
    lad = student.get("/api/timed/ladder").json()["math"]
    assert lad["stage"] == 1 and lad["sessions_at_stage"] == 0


def test_blueprint_cells_sum_to_the_module():
    for section, n in (("math", 22), ("rw", 27)):
        for kind in ("module", "hard_m2"):
            cells = timed.blueprint(section, kind, n)
            assert sum(c for _, _, c, _ in cells) == n
            if kind == "hard_m2":
                assert {d for _, d, _, _ in cells} <= {"medium", "hard"}
    assert sum(q for *_, q in timed.blueprint("math", "module", 22)) == 6
    assert sum(q for *_, q in timed.blueprint("rw", "module", 27)) == 0


# ---- ownership ----------------------------------------------------------------------------------
def test_another_user_gets_404(clients, db):
    bank(db)
    parent, student = clients
    m = start(student)
    base = f"/api/timed/modules/{m['id']}"
    assert parent.get(base).status_code == 404
    assert parent.put(f"{base}/responses", json={"seq": 1, "responses": {}}).status_code == 404
    assert parent.post(f"{base}/submit", json={"idempotency_key": "steal-0001"}).status_code == 404
    assert parent.post(f"{base}/desmos", json={"item_id": m["items"][0]["id"]}).status_code == 404
    assert parent.get("/api/timed/modules/active").json() is None
    assert student.get("/api/timed/modules/not-a-module").status_code == 404
    guided_id = student.post("/api/sessions", json={"purpose": "drill"}).json()["id"]
    assert student.get(f"/api/timed/modules/{guided_id}").status_code == 404  # only timed modules
    assert db.scalar(select(func.count()).select_from(Attempt)) == 0


def test_requires_login(db):
    from fastapi.testclient import TestClient

    from peak.api import app
    with TestClient(app) as anon:
        assert anon.get("/api/timed/ladder").status_code == 401
        assert anon.get("/api/timed/modules/active").status_code == 401


# ---- reveal and integrity edges ---------------------------------------------------------------------
def seen_module(db, student, answer="A", retried=True):
    """A Math module whose algebra cells must reuse items she has answered before (one prior attempt each,
    plus a cold retry when `retried`)."""
    bank(db, per_cell=1, domains=MATH)
    uid = student.get("/api/me").json()["id"]
    alg = db.scalars(select(Item).where(Item.skill_id.like("algebra.%")).order_by(Item.id)).all()
    old = {}
    for i, item in enumerate(alg[:12]):
        a = Attempt(user_id=uid, item_id=item.id, answer=answer, correct=answer == "B", idempotency_key=f"old-key-{i:04d}",
                    created=(datetime.now(timezone.utc) - timedelta(days=20 - i)).isoformat())
        db.add(a)
        if retried:
            db.add(Attempt(user_id=uid, item_id=item.id, answer="B", correct=True, first_exposure=False,
                           idempotency_key=f"old-r{i}",
                           created=(datetime.now(timezone.utc) - timedelta(days=19 - i)).isoformat()))
        db.flush()
        old[item.id] = a.id
    db.commit()
    m = start(student)
    reused = [it for it in m["items"] if it["seen_before"]]
    assert reused
    return m, reused, old


def test_history_stays_closed_while_its_item_is_in_the_running_module(clients, db):
    _, student = clients
    m, reused, old = seen_module(db, student, answer="B")
    item = reused[0]
    r = student.get(f"/api/attempts/{old[item['id']]}/review").json()
    assert r["revealed"] is False and "key" not in r and r["correct"] is None
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {item["id"]: {"answer": right(item)}}})
    submit(student, m)
    assert student.get(f"/api/attempts/{old[item['id']]}/review").json()["revealed"] is True


def test_an_older_attempt_stays_closed_while_a_timed_miss_awaits_its_retry(clients, db):
    _, student = clients
    m, reused, old = seen_module(db, student, answer="B")  # she got these right before
    item = reused[0]
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {item["id"]: {"answer": wrong(item)}}})
    submit(student, m)
    r = student.get(f"/api/attempts/{old[item['id']]}/review").json()
    assert r["revealed"] is False and "key" not in r and r["correct"] is None and r["needs_cold_retry"] is True
    key = db.get(Attempt, old[item["id"]]).idempotency_key  # an idempotent replay of the older attempt
    replay = student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": key, "answer": "B"}).json()
    assert replay["created"] is False and replay["revealed"] is False and "key" not in replay
    mine = [a for a in student.get("/api/attempts").json() if a["item_id"] == item["id"]]
    assert len(mine) == 3 and all(a["correct"] is False and a["hidden"] is True for a in mine)  # right ones too
    student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "cold-7777", "answer": right(item)})
    assert student.get(f"/api/attempts/{old[item['id']]}/review").json()["revealed"] is True


def test_seen_before_miss_still_needs_its_own_cold_retry(clients, db):
    _, student = clients
    m, reused, _ = seen_module(db, student, answer="A", retried=True)  # missed before, retried, key already seen
    item = reused[0]
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {item["id"]: {"answer": wrong(item)}}})
    row = next(r for r in submit(student, m)["items"] if r["item_id"] == item["id"])
    assert row["revealed"] is False and "key" not in row
    assert student.get(f"/api/attempts/{row['attempt_id']}/review").json()["revealed"] is False
    student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "cold-0101", "answer": right(item)})
    assert student.get(f"/api/attempts/{row['attempt_id']}/review").json()["revealed"] is True


def test_previous_module_review_hides_an_item_reused_by_the_running_one(clients, db, monkeypatch):
    bank(db, per_cell=1, domains=MATH)
    _, student = clients
    first = start(student)
    student.put(f"/api/timed/modules/{first['id']}/responses", json={"seq": 1, "responses": answers(first, right)})
    submit(student, first)
    # the second module has to reuse the first one's items
    second = start(student)
    shared = {it["id"] for it in second["items"]} & {it["id"] for it in first["items"]}
    assert shared
    old = student.get(f"/api/timed/modules/{first['id']}").json()
    rows = old["review"]["items"]
    for r in rows:
        if r["item_id"] in shared:  # her right answer would give the key away while she's answering it again
            assert r["revealed"] is False and "key" not in r and r["answer"] is None and r["correct"] is False
            assert r["redacted"] is True and r["item_id"] not in old["responses"]
        else:
            assert r["redacted"] is False and r["correct"] is True
    assert old["review"]["correct"] == 22 - len(shared)  # totals don't give it away either
    assert "%" not in old["review"]["stamina"]["message"] and "hidden" in old["review"]["stamina"]["message"]
    assert old["review"]["answered"] == 22 and old["review"]["pacing"]["blanks"] == 0  # hidden, not unanswered
    listed = [a for a in student.get("/api/attempts?limit=200").json() if a["item_id"] in shared]
    assert listed and all(a["correct"] is False and a["hidden"] is True for a in listed)
    student.put(f"/api/timed/modules/{second['id']}/responses", json={"seq": 1, "responses": answers(second, right)})
    submit(student, second, "submit-second")
    after = student.get(f"/api/timed/modules/{first['id']}").json()
    assert not any(r["redacted"] for r in after["review"]["items"]) and after["review"]["correct"] == 22


def test_worked_example_waits_for_the_cold_retry_of_a_timed_miss(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    item = m["items"][0]
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {item["id"]: {"answer": wrong(item)}}})
    submit(student, m)
    r = student.post(f"/api/items/{item['id']}/study", json={"idempotency_key": "study-0909"})
    assert r.status_code == 409 and "cold" in r.json()["detail"]
    student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "cold-0909", "answer": wrong(item)})
    assert student.post(f"/api/items/{item['id']}/study", json={"idempotency_key": "study-0910"}).status_code == 200


def test_generic_session_routes_cannot_touch_a_running_module(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    ev = student.post(f"/api/sessions/{m['id']}/events", json={"events": [{"seq": 1, "kind": "responses", "data": {}}]})
    assert ev.status_code == 409
    assert student.post(f"/api/sessions/{m['id']}/end", json={"usefulness": 3}).status_code == 409
    assert student.get("/api/timed/modules/active").json()["id"] == m["id"]
    submit(student, m)
    assert student.post(f"/api/sessions/{m['id']}/end", json={"usefulness": 4}).status_code == 200


def test_an_item_changed_mid_module_is_withdrawn_not_misgraded(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    item = m["items"][0]
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {item["id"]: {"answer": right(item)}}})
    row = db.get(Item, item["id"])
    row.key, row.version = '["C"]', row.version + 1  # a re-import replaced the question
    db.commit()
    assert item["id"] not in {it["id"] for it in student.get(f"/api/timed/modules/{m['id']}").json()["items"]}
    review = submit(student, m)
    assert review["total"] == 21 and item["id"] not in {r["item_id"] for r in review["items"]}
    assert not db.scalar(select(Attempt).where(Attempt.item_id == item["id"]))


def test_unmeasured_time_is_never_under_or_over_pace(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    a, b = m["items"][:2]
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": {
        a["id"]: {"answer": right(a)}, b["id"]: {"answer": right(b), "elapsed_ms": 20_000}}})
    rows = {r["item_id"]: r for r in submit(student, m)["items"]}
    flags = {i: json.loads(db.get(Attempt, rows[i]["attempt_id"]).flags) for i in (a["id"], b["id"])}
    assert flags[a["id"]]["under_pace"] is False and rows[a["id"]]["over_pace"] is False
    assert flags[b["id"]]["under_pace"] is True


def test_late_auto_submit_dates_the_work_to_the_deadline(clients, db, monkeypatch):
    bank(db)
    _, student = clients
    m = start(student)
    travel(monkeypatch, 3 * 86400)  # she comes back three days later
    got = student.get(f"/api/timed/modules/{m['id']}").json()
    assert got["submitted"] is True
    deadline = datetime.fromisoformat(m["deadline_at"].replace("Z", "+00:00"))
    for r in got["review"]["items"]:
        assert abs((datetime.fromisoformat(db.get(Attempt, r["attempt_id"]).created) - deadline).total_seconds()) < 1


def test_an_interrupted_submit_finishes_on_the_next_load(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    submit(student, m)
    s = db.get(Session, m["id"])
    p = json.loads(s.plan)
    del p["timed"]["submit"]["stamina"]
    p["timed"]["submit"]["tickets_applied"] = False
    s.plan = json.dumps(p)
    db.commit()
    student.get(f"/api/timed/modules/{m['id']}")
    db.expire_all()
    sub = json.loads(db.get(Session, m["id"]).plan)["timed"]["submit"]
    assert sub["tickets_applied"] is True and sub["stamina"]["stage_before"] == 1


def test_short_set_is_labeled_and_earns_no_full_module_credit(clients, db):
    bank(db, per_cell=4, domains=["advanced_math", "problem_solving_data_analysis", "geometry_trigonometry"])
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    m = start(student)
    assert m["label"] == "Math · Module 1 of 2 · 14 of 22 questions"
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": answers(m, right)})
    submit(student, m)
    assert 4 not in timed._groups(db, uid, "math")


def test_persisted_template_items_wait_for_the_template_tier(clients, db):
    bank(db)
    for n in range(40):
        db.add(Item(origin="template", source_ref=f"tpl:lin:{n}", skill_id=skill_id("algebra", "Linear functions"),
                    family_id="tpl:lin", difficulty=["easy", "medium", "hard"][n % 3], format="mc", status="verified",
                    content=json.dumps({"stem": "t", "choices": CHOICES}), key='["B"]'))
    db.commit()
    _, student = clients
    m = start(student)
    assert all(db.get(Item, it["id"]).origin == "official" for it in m["items"])


# ---- second review round -----------------------------------------------------------------------------
def test_only_an_answered_unaided_untimed_attempt_unlocks_a_timed_miss(clients, db):
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    m = start(student)
    item = m["items"][0]
    row = next(r for r in submit(student, m)["items"] if r["item_id"] == item["id"])  # blank: a timed miss
    url = f"/api/attempts/{row['attempt_id']}/review"
    student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "skip-0001"})  # a blank
    student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "aided-0001", "answer": right(item),
                                        "flags": {"aided": True}})
    db.add(Attempt(user_id=uid, item_id=item["id"], answer=None, correct=False, first_exposure=False,  # a later module
                   idempotency_key=f"timed-module:later:item:{item['id']}", flags=json.dumps({"timed": True})))
    db.commit()
    assert student.get(url).json()["revealed"] is False
    assert timed.awaiting_cold_retry(db, uid, item["id"])
    student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "cold-0002", "answer": wrong(item)})
    assert student.get(url).json()["revealed"] is True


def test_scarce_difficulties_are_allocated_across_the_domain(clients, db):
    bank(db, domains=["advanced_math", "problem_solving_data_analysis", "geometry_trigonometry"])
    names = OFFICIAL_SKILLS["algebra"]
    for n, diff in enumerate(["easy"] * 6 + ["medium"] * 2):  # Algebra: 6 easy + 2 medium, no hard
        db.add(Item(origin="official", source_ref=f"ALG{n}", skill_id=skill_id("algebra", names[n % len(names)]),
                    family_id=f"alg-{n}", difficulty=diff, format="mc", status="verified",
                    content=json.dumps({"stem": "q", "choices": CHOICES}), key='["B"]'))
    db.commit()
    _, student = clients
    m = start(student)
    alg = [it for it in m["items"] if it["skill_id"].startswith("algebra.")]
    assert len(alg) == 8 and len(m["items"]) == 22  # greedy filling would have stopped at 6 or 7
    # the hard cell (2) takes medium items, so the medium cell (3) takes easy ones: 6 easy + 2 medium
    assert Counter(it["difficulty"] for it in alg) == {"easy": 6, "medium": 2}
    assert json.loads(db.get(Session, m["id"]).plan)["timed"]["full"] is True


def test_allocate_unit():
    # Codex's example: 8 slots (3 easy, 3 medium, 2 hard) from 6 easy + 2 medium
    got = timed._allocate({"easy": 3, "medium": 3, "hard": 2}, [{"easy": 6, "medium": 2}])
    assert sum(got.values()) == 8 and got[(0, "hard", "medium")] == 2 and got[(0, "medium", "easy")] == 3
    exact = timed._allocate({"easy": 2, "medium": 2}, [{"easy": 5, "medium": 5, "hard": 5}])
    assert exact == {(0, "easy", "easy"): 2, (0, "medium", "medium"): 2}  # exact matches first
    assert timed._allocate({"hard": 3}, [{"easy": 9}]) == {}  # easy is never adjacent to hard
    # across tiers (round 3): one unseen medium + two seen hard fill easy/medium/hard with only two repeats
    tiers = timed._allocate({"easy": 1, "medium": 1, "hard": 1}, [{"medium": 1}, {"hard": 2}])
    assert tiers == {(0, "easy", "medium"): 1, (1, "medium", "hard"): 1, (1, "hard", "hard"): 1}
    # with enough unseen supply no repeat is used at all, even at the price of adjacent swaps
    assert all(t == 0 for t, _, _ in timed._allocate({"easy": 2, "hard": 1}, [{"medium": 3}, {"easy": 2, "hard": 1}]))


def test_withdrawn_item_drops_full_module_credit(clients, db):
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    m = start(student)
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": answers(m, right)})
    row = db.get(Item, m["items"][0]["id"])
    row.status = "pulled"
    db.commit()
    assert submit(student, m)["total"] == 21
    assert json.loads(db.get(Session, m["id"]).plan)["timed"]["full"] is False
    assert 4 not in timed._groups(db, uid, "math")


def test_mixed_unlabeled_only_for_a_genuinely_mixed_set(clients, db):
    bank(db, per_cell=4, domains=["algebra"])
    _, student = clients
    one = start(student, kind="micro", size=10)  # the bank has algebra only: a one-domain set
    flags = [json.loads(db.get(Attempt, r["attempt_id"]).flags) for r in submit(student, one, "submit-one")["items"]]
    assert flags and all(f["mixed_unlabeled"] is False for f in flags)
    bank(db, per_cell=4, domains=["advanced_math"])
    two = start(student, kind="micro", size=10)
    flags = [json.loads(db.get(Attempt, r["attempt_id"]).flags) for r in submit(student, two, "submit-two")["items"]]
    assert all(f["mixed_unlabeled"] is True for f in flags)


def test_ordinary_practice_never_serves_a_running_module_question(clients, db):
    from peak import session_plan
    bank(db, per_cell=1, domains=MATH)  # 57 questions
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    m = start(student)
    reserved = {it["id"] for it in m["items"]}
    assert timed.reserved_item_ids(db, uid) == reserved and len(reserved) == 22
    served = set()
    for _ in range(60):  # bounded: a failed attempt would otherwise serve the same question forever
        r = student.get("/api/items/next")
        if r.status_code != 200:
            break
        served.add(r.json()["id"])
        posted = student.post("/api/attempts", json={"item_id": r.json()["id"],
                                                     "idempotency_key": f"next-{len(served):05d}",
                                                     "answer": wrong(r.json())})
        assert posted.status_code == 200, posted.text
    assert not served & reserved and len(served) == 57 - 22
    seen = student.get("/api/items/next?allow_seen=true").json()
    assert seen["seen_before"] is True and seen["id"] not in reserved
    assert session_plan.pick(db, uid) is None  # everything left unseen is in the module
    submit(student, m, "submit-paced")
    assert timed.reserved_item_ids(db, uid) == set()


def test_assembly_pools_hold_metadata_only(clients, db):
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    import random
    asm = timed._Assembler(db, uid, "math", "module", random.Random(1))
    pooled = [it for pool in asm.unseen.values() for it in pool]
    assert pooled and not any(isinstance(it, Item) for it in pooled)
    assert not hasattr(pooled[0], "content") and not hasattr(pooled[0], "key")
    picks = timed.assemble(db, uid, "math", "module", seed=1)
    assert len(picks) == 22 and all(isinstance(p["item"], Item) for p in picks)


def test_last_quarter_pace_averages_only_measured_items(clients, db):
    bank(db)
    _, student = clients
    m = start(student)
    tail = m["items"][-6:]  # ceil(22 / 4)
    resp = {it["id"]: {"answer": right(it), "elapsed_ms": 30_000} for it in m["items"][:-6]}
    resp[tail[0]["id"]] = {"answer": right(tail[0]), "elapsed_ms": 90_000}
    resp[tail[1]["id"]] = {"answer": right(tail[1]), "elapsed_ms": 60_000}  # the other four were never timed
    student.put(f"/api/timed/modules/{m['id']}/responses", json={"seq": 1, "responses": resp})
    assert submit(student, m)["pacing"]["last_quarter_s_per_item"] == 75.0
    other = start(student, kind="micro")
    assert submit(student, other, "submit-untimed")["pacing"]["last_quarter_s_per_item"] == 0.0


# ---- third review round ------------------------------------------------------------------------------
def timed_miss(db, student):
    bank(db)
    m = start(student)
    item = m["items"][0]
    row = next(r for r in submit(student, m)["items"] if r["item_id"] == item["id"])  # blank: a timed miss
    return item, row


def test_an_answer_inside_another_timed_session_is_not_a_cold_retry(clients, db):
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    item, row = timed_miss(db, student)
    old_style = student.post("/api/sessions", json={"purpose": "timed", "mode": "timed"}).json()["id"]
    r = student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "in-timed-01",
                                            "answer": right(item), "session_id": old_style})
    assert r.status_code == 200 and r.json()["revealed"] is False
    assert timed.awaiting_cold_retry(db, uid, item["id"])
    assert student.get(f"/api/attempts/{row['attempt_id']}/review").json()["revealed"] is False
    # a running module's session can't carry an attempt at all
    running = start(student, kind="micro")
    other = db.scalars(select(Item).where(Item.id.not_in([it["id"] for it in running["items"]]))).first()
    r = student.post("/api/attempts", json={"item_id": other.id, "idempotency_key": "in-module-1", "answer": "B",
                                            "session_id": running["id"]})
    assert r.status_code == 409


def test_a_nonqualifying_retry_never_tells_right_from_wrong(clients, db):
    _, student = clients
    item, _ = timed_miss(db, student)
    shapes = []
    for key, answer in (("aided-right", right(item)), ("aided-wrong", wrong(item))):
        r = student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": f"{key}-0001",
                                                "answer": answer, "flags": {"aided": True}}).json()
        shapes.append({k: v for k, v in r.items() if k != "attempt_id"})
    assert shapes[0] == shapes[1] == {"created": True, "correct": None, "revealed": False, "needs_cold_retry": True}


def test_unseen_items_are_planned_with_the_seen_pool(clients, db):
    bank(db, domains=["algebra", "advanced_math", "geometry_trigonometry"])
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    names = OFFICIAL_SKILLS["problem_solving_data_analysis"]
    psda = []
    for n, diff in enumerate(["medium", "hard", "hard"]):  # PSDA needs easy 1, medium 1, hard 1
        it = Item(origin="official", source_ref=f"PS{n}", skill_id=skill_id("problem_solving_data_analysis", names[n]),
                  family_id=f"ps-{n}", difficulty=diff, format="mc", status="verified",
                  content=json.dumps({"stem": "q", "choices": CHOICES}), key='["B"]')
        db.add(it)
        db.flush()
        psda.append(it)
    for i, it in enumerate(psda[1:]):  # both hard ones were seen before
        db.add(Attempt(user_id=uid, item_id=it.id, answer="A", correct=False, idempotency_key=f"psda-seen-{i}",
                       created=(datetime.now(timezone.utc) - timedelta(days=10)).isoformat()))
    db.commit()
    m = start(student)
    got = [it for it in m["items"] if it["skill_id"].startswith("problem_solving")]
    assert len(got) == 3 and len(m["items"]) == 22  # the unseen medium takes the easy slot, repeats cover the rest
    assert sum(it["seen_before"] for it in got) == 2


def test_an_expired_module_is_released_when_practice_starts(clients, db, monkeypatch):
    bank(db, per_cell=1, domains=MATH)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    m = start(student)
    travel(monkeypatch, 35 * 60 + 31)
    assert student.get("/api/items/next").status_code == 200
    assert json.loads(db.get(Session, m["id"]).plan)["timed"]["submit"]["auto"] is True
    assert timed.reserved_item_ids(db, uid) == set()


def test_guided_warmup_defers_a_reattempt_sitting_in_the_running_module(clients, db):
    from datetime import date

    from peak import session_plan
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    m = start(student, kind="micro")
    origin = db.get(Item, m["items"][0]["id"])
    a = Attempt(user_id=uid, item_id=origin.id, answer="A", correct=False, idempotency_key="warm-origin-1",
                created=(datetime.now(timezone.utc) - timedelta(days=3)).isoformat())
    db.add(a)
    db.flush()
    t = Ticket(user_id=uid, skill_id=origin.skill_id, origin_attempt_id=a.id, cause="execution",
               micro_skill="sign_slips", state="RETRY_DUE", repaired_at=(date.today() - timedelta(days=3)).isoformat(),
               next_due=date.today().isoformat())
    db.add(t)
    db.commit()
    plan = session_plan.build(db, uid, 45, date.today(), seed=1, section="math")
    assert origin.id not in {s.get("item_id") for s in plan["steps"]}
    assert not set(m_id["id"] for m_id in m["items"]) & {s.get("item_id") for s in plan["steps"]}
    assert not any(s.get("ticket_id") == t.id for s in plan["steps"])  # its fresh proof waits too


def test_attempt_history_settles_an_expired_module_before_listing(clients, db, monkeypatch):
    bank(db)
    _, student = clients
    m = start(student)
    travel(monkeypatch, 35 * 60 + 31)
    listed = student.get("/api/attempts?limit=200").json()
    assert sum(1 for a in listed if a["item_id"] in {it["id"] for it in m["items"]}) == 22
    assert all(a["hidden"] is True and a["correct"] is False for a in listed)  # all blank misses, awaiting retries


# ---- fourth review round -----------------------------------------------------------------------------
def two_module_attempts(db, uid, item, *, later_correct):
    """An original timed miss on `item`, then a later module's answer on it before any cold retry."""
    done = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()  # both modules are over
    first, later = (Session(user_id=uid, purpose="timed", mode="timed", ended=done) for _ in range(2))
    db.add_all([first, later])
    db.flush()
    now = datetime.now(timezone.utc)
    miss = Attempt(user_id=uid, session_id=first.id, item_id=item.id, answer="A", correct=False,
                   idempotency_key=timed.attempt_key(first.id, item.id), created=(now - timedelta(days=2)).isoformat())
    again = Attempt(user_id=uid, session_id=later.id, item_id=item.id, answer="B" if later_correct else "C",
                    correct=later_correct, first_exposure=False, idempotency_key=timed.attempt_key(later.id, item.id),
                    created=(now - timedelta(days=1)).isoformat())
    db.add_all([miss, again])
    db.commit()
    return miss, again


def test_a_later_answer_on_a_pending_item_looks_the_same_right_or_wrong(clients, db):
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    x, y = db.scalars(select(Item).order_by(Item.id).limit(2)).all()
    miss_x, right_x = two_module_attempts(db, uid, x, later_correct=True)
    _, wrong_y = two_module_attempts(db, uid, y, later_correct=False)
    a, b = (student.get(f"/api/attempts/{at.id}/review").json() for at in (right_x, wrong_y))
    assert {k: v for k, v in a.items() if k != "attempt_id"} == {k: v for k, v in b.items() if k != "attempt_id"}
    assert a == {"attempt_id": right_x.id, "correct": None, "revealed": False, "needs_cold_retry": True}
    assert student.get(f"/api/attempts/{miss_x.id}/review").json()["correct"] is False  # only the original says wrong
    assert timed.grade_hidden(db, right_x) and timed.grade_hidden(db, wrong_y) and not timed.grade_hidden(db, miss_x)


def test_a_borrowed_key_prefix_is_not_a_timed_attempt(clients, db):
    _, student = clients
    item, _ = timed_miss(db, student)
    shapes = []
    for key, answer in (("timed-module:fake-1", right(item)), ("timed-module:fake-2", wrong(item))):
        r = student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": key, "answer": answer,
                                                "flags": {"aided": True}}).json()
        shapes.append({k: v for k, v in r.items() if k != "attempt_id"})
    assert shapes[0] == shapes[1] and shapes[0]["correct"] is None


def test_hidden_grades_stay_hidden_from_diagnosis_and_session_summary(clients, db):
    _, student = clients
    item, row = timed_miss(db, student)
    aided = student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "aided-diag-1",
                                                "answer": right(item), "flags": {"aided": True}}).json()
    r = student.post(f"/api/attempts/{aided['attempt_id']}/diagnose", json={"cold_retry_correct": None})
    assert r.status_code == 409
    assert student.post(f"/api/attempts/{row['attempt_id']}/diagnose", json={}).status_code == 200  # the miss itself
    module_id = db.get(Attempt, row["attempt_id"]).session_id
    assert student.get(f"/api/sessions/{module_id}/summary").status_code == 404


def test_no_timed_session_ever_carries_a_cold_retry(clients, db):
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    item, row = timed_miss(db, student)
    module_id = db.get(Attempt, row["attempt_id"]).session_id
    r = student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "under-module",
                                            "answer": right(item), "session_id": module_id})
    assert r.status_code == 409 and "without session_id" in r.json()["detail"]
    ended = student.post("/api/sessions", json={"purpose": "timed", "mode": "timed"}).json()["id"]
    student.post(f"/api/sessions/{ended}/end", json={})
    student.post("/api/attempts", json={"item_id": item["id"], "idempotency_key": "under-ended",
                                        "answer": right(item), "session_id": ended})
    assert timed.awaiting_cold_retry(db, uid, item["id"])


def test_guided_build_grades_an_expired_module_before_reading_due_tickets(clients, db, monkeypatch):
    from datetime import date

    from peak import session_plan
    bank(db)
    _, student = clients
    uid = student.get("/api/me").json()["id"]
    m = start(student)
    target = m["items"][0]
    origin = db.scalars(select(Item).where(Item.skill_id == target["skill_id"],
                                           Item.id.not_in([it["id"] for it in m["items"]]))).first()
    a = Attempt(user_id=uid, item_id=origin.id, answer="A", correct=False, idempotency_key="origin-due-1",
                created=(datetime.now(timezone.utc) - timedelta(days=12)).isoformat())
    db.add(a)
    db.flush()
    t = Ticket(user_id=uid, skill_id=target["skill_id"], origin_attempt_id=a.id, cause="content_gap",
               state="TRANSFER_DUE", repaired_at=(date.today() - timedelta(days=9)).isoformat(),
               next_due=date.today().isoformat())
    db.add(t)
    db.commit()
    travel(monkeypatch, 35 * 60 + 31)  # she walked away; the blank module reopens the ticket once it is graded
    plan = session_plan.build(db, uid, 45, date.today(), seed=2, section="math")
    db.expire_all()
    assert db.get(Ticket, t.id).state == "REOPENED"
    assert not any(s.get("ticket_id") == t.id for s in plan["steps"])  # no proof for a ticket no longer due


@pytest.mark.real_templates
def test_real_templates_fill_short_weak_cells_with_verified_fresh_items(clients, db):
    """W3 wired in: with no official Advanced Math left, those cells fill from verified template instances."""
    bank(db, per_cell=1, domains=["algebra", "problem_solving_data_analysis", "geometry_trigonometry"])
    seed_skills(db)
    _, student = clients
    m = start(student)
    rows = [db.get(Item, it["id"]) for it in m["items"]]
    tpl = [i for i in rows if i.origin == "template"]
    assert tpl, "a short cell should be filled from templates"
    assert all(i.status == "verified" and i.family_id.startswith("tpl:") for i in tpl)
    assert {i.skill_id.split(".")[0] for i in tpl} == {"advanced_math"}
    assert '"key"' not in json.dumps(m["items"])  # student-safe: no keys before submit
    assert len({i.id for i in rows}) == len(rows)
