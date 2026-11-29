"""Math templates (PRD F12) and dual solutions (F13): every family verifies, determinism by seed, the verification gate,
fresh supply, the planner fallback, the ticket rule, the reveal, and W1's assembler hook."""
import json
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from peak import items as item_svc
from peak import session_plan, ticket_service, tickets
from peak.entry import validate_entry
from peak.items import student_safe
from peak.models import Attempt, Item, Skill
from peak.seed import seed_skills
from peak.taxonomy import OFFICIAL_SKILLS, skill_id
from peak.templates import REGISTRY, families_for, get, materialize, template_supply, trap_for
from peak.templates import base as tb
from peak.templates.__main__ import main as cli
from peak.templates.materialize import build
from peak.db import study_day

FAMILIES = sorted(REGISTRY)
OFFICIAL_IDS = {skill_id(d, n) for d, names in OFFICIAL_SKILLS.items() for n in names}
SEEDS = range(24)


def user_id(clients):
    return clients[1].get("/api/me").json()["id"]


# ---- every family -----------------------------------------------------------------------------
def test_ten_families_in_her_weak_cells_with_mixed_formats():
    assert len(FAMILIES) == 10
    assert all(REGISTRY[f].skill_id in OFFICIAL_IDS for f in FAMILIES)
    numeric = [f for f in FAMILIES if REGISTRY[f].format == "numeric"]
    assert len(numeric) >= 3 and all(REGISTRY[f].format in ("mc", "numeric") for f in FAMILIES)
    domains = {REGISTRY[f].skill_id.split(".")[0] for f in FAMILIES}
    assert {"advanced_math", "problem_solving_data_analysis", "geometry_trigonometry"} <= domains


@pytest.mark.parametrize("name", FAMILIES)
def test_sampled_seeds_verify_with_distinct_choices_and_valid_entries(name):
    fam = get(name)
    levels = set()
    for seed in SEEDS:
        inst = build(fam, seed)
        assert inst.ok, (seed, inst.problems)
        r = inst.rendered
        levels.add(r["difficulty"])
        assert r["difficulty"] == fam.difficulty_for(seed)
        if r["format"] == "mc":
            texts = [tb.plain_text(h) for h in r["choices"].values()]
            assert list(r["choices"]) == ["A", "B", "C", "D"] and len(set(texts)) == 4
            assert len(r["key"]) == 1 and set(r["distractor_traps"]) == set("ABCD") - set(r["key"])
        else:
            assert r["choices"] is None and r["key"]
            assert all(validate_entry(k).ok for k in r["key"])  # never 0.2916666
            assert all(validate_entry(w).value != validate_entry(r["key"][0]).value for w in r["distractor_traps"])
        paths = {s["path"]: s for s in r["solutions"]}
        assert set(paths) == {"algebra", "desmos"} and sum(s["faster"] for s in r["solutions"]) == 1
        assert all(paths[p]["steps"] for p in paths) and r["rationale"]
    assert levels == set(fam.levels)


@pytest.mark.parametrize("name", FAMILIES)
def test_verifier_is_independent_and_rejects_a_wrong_key(name):
    """Swap the key for a wrong answer in the rendered item: the SymPy verifier must catch it."""
    fam = get(name)
    for seed in range(6):
        inst = build(fam, seed)
        bad = dict(inst.rendered)
        if bad["format"] == "mc":
            bad["key"] = [next(L for L in "ABCD" if L not in inst.rendered["key"])]
        else:
            v = validate_entry(inst.rendered["key"][0]).value
            bad["key"] = tb.entry_forms(tb.sp.Rational(v.numerator, v.denominator) + 1)
        assert fam.verify(inst.params, bad), (name, seed)


def test_entry_forms_follow_the_official_rules():
    R = tb.sp.Rational
    assert tb.entry_forms(R(7, 3)) == ["7/3", "2.333"]
    assert tb.entry_forms(R(-2, 3)) == ["-2/3", "-0.667", "-0.666", "-.6667", "-.6666"]
    assert tb.entry_forms(R(31, 3)) == ["31/3", "10.33"]
    assert tb.entry_forms(R(1, 4)) == ["1/4", "0.25"] and tb.entry_forms(R(66, 5), prefer_decimal=True)[0] == "13.2"
    assert not tb.fits_entry(R(125, 12)) and tb.fits_entry(R(-11, 4))


def test_the_read_back_catches_a_grouping_bug():
    """msup takes exactly two children: an ungrouped '(' base renders as '750(^(1.1)' and must not verify."""
    broken = tb.math(tb.mn(750), "<msup>" + tb.mo("(") + tb.mn("1.1") + tb.mo(")") + tb.mn(2) + "</msup>")
    with pytest.raises(Exception):
        tb.read(tb.math_texts(broken)[0])
    assert str(tb.read(tb.math_texts(tb.math(tb.mn(750), tb.msup(tb.paren(tb.mn("1.1")), tb.mn(2))))[0])) == "1815/2"


# ---- determinism and the verification gate -----------------------------------------------------
def test_same_seed_same_item_and_materialize_is_idempotent(db):
    seed_skills(db)
    for name in FAMILIES:
        a, b2 = build(name, 7), build(name, 7)
        assert a.params == b2.params and a.rendered == b2.rendered
        first = materialize(db, name, 7)
        again = materialize(db, name, 7)
        assert first is not None and again.id == first.id
        assert (first.origin, first.family_id, first.source_ref, first.status) == ("template", f"tpl:{name}", f"{name}:7", "verified")
        content = json.loads(first.content)
        assert content["stem"] == a.rendered["stem"] and json.loads(first.key) == a.rendered["key"]
        # Shaped like an official item, plus solutions; the student-safe view leaks none of the template internals.
        assert {"stem", "passage", "choices", "format", "needs_figure", "solutions"} <= set(content)
        safe = student_safe(first)
        assert not {"solutions", "key", "rationale", "template", "distractor_traps"} & set(safe)
    assert db.scalar(select(func.count()).select_from(Item)) == len(FAMILIES)


def test_failed_verification_is_never_stored_or_served(db, monkeypatch, clients):
    seed_skills(db)
    fam = get("circle_standard_form")
    monkeypatch.setattr(type(fam), "verify", lambda self, p, r: ["independent check disagrees"])
    assert materialize(db, fam.name, 3) is None
    assert template_supply(db, user_id(clients), skill_id=fam.skill_id, difficulty="medium", n=3) == []
    servable = select(func.count()).select_from(Item).where(Item.origin == "template", Item.status == "verified")
    assert db.scalar(servable) == 0  # at most a non-servable search cursor is left


def test_a_verifier_that_crashes_fails_closed(monkeypatch):
    fam = get("hidden_powers")

    def boom(self, p, r):
        raise ZeroDivisionError("x")
    monkeypatch.setattr(type(fam), "verify", boom)
    inst = build(fam, 0)
    assert not inst.ok and "verifier raised" in inst.problems[-1]


# ---- supply ------------------------------------------------------------------------------------
def test_supply_gives_fresh_distinct_items_and_skips_attempted_excluded_and_avoided(clients, db):
    seed_skills(db)
    uid = user_id(clients)
    sid = get("quad_vertex_value").skill_id  # nonlinear functions: two families
    got = template_supply(db, uid, skill_id=sid, difficulty="medium", n=6)
    assert len(got) == 6 and len({i.id for i in got}) == 6
    assert {i.family_id for i in got} == {f"tpl:{f.name}" for f in families_for(sid)}  # interleaved families
    fps = {json.loads(i.content)["template"]["fingerprint"] for i in got}
    assert len(fps) == 6 and all(i.status == "verified" and i.difficulty == "medium" for i in got)
    # Unattempted ones come back (no runaway growth); an attempted one never does; exclude and avoid are honored.
    item_svc.record_attempt(db, user_id=uid, item=got[0], idempotency_key="t-attempt-1", answer="A")
    again = template_supply(db, uid, skill_id=sid, difficulty="medium", n=6, exclude={got[1].id})
    assert got[0].id not in {i.id for i in again} and got[1].id not in {i.id for i in again}
    assert {i.id for i in got[2:]} <= {i.id for i in again}
    only = template_supply(db, uid, skill_id=sid, difficulty="medium", n=4, avoid_families={"tpl:quad_vertex_value"})
    assert only and all(i.family_id == "tpl:exp_base_rate" for i in only)
    assert template_supply(db, uid, skill_id="algebra.linear-functions", difficulty="medium", n=3) == []


def test_attempt_records_template_params(clients, db):
    seed_skills(db)
    uid = user_id(clients)
    item = materialize(db, "sum_product_roots", 4)
    a, _ = item_svc.record_attempt(db, user_id=uid, item=item, idempotency_key="t-params-1", answer="1")
    assert json.loads(a.params) == json.loads(item.content)["template"]["params"]


# ---- planner fallback --------------------------------------------------------------------------
def official(db, sid, n=2, diff="medium"):
    for i in range(n):
        db.add(Item(origin="official", source_ref=f"O-{sid}-{diff}-{i}", skill_id=sid, family_id=f"qb:{sid}:{i}", difficulty=diff,
                    format="mc", status="verified", content=json.dumps({"stem": "<p>Q</p>", "choices": {"A": "1", "B": "2", "C": "3", "D": "4"}}),
                    key='["B"]'))
    db.commit()


def test_pick_prefers_official_then_falls_back_to_a_fresh_template(clients, db):
    seed_skills(db)
    uid = user_id(clients)
    sid = get("circle_standard_form").skill_id
    official(db, sid)
    first = session_plan.pick(db, uid, skill_id=sid, difficulty="medium")
    assert first.origin == "official"
    for it in db.scalars(select(Item).where(Item.origin == "official")).all():
        item_svc.record_attempt(db, user_id=uid, item=it, idempotency_key=f"t-off-{it.id}", answer="B")
    fresh = session_plan.pick(db, uid, skill_id=sid, difficulty="medium")
    assert fresh.origin == "template" and fresh.family_id == "tpl:circle_standard_form" and fresh.status == "verified"
    # A family never proves its own ticket: avoiding the only family for this skill leaves nothing to pick.
    assert session_plan.pick(db, uid, skill_id=sid, difficulty="medium", avoid_families={"tpl:circle_standard_form"}) is None
    # And an unseen template instance is not picked ahead of a new official item.
    official(db, sid, n=1, diff="hard")
    assert session_plan.pick(db, uid, skill_id=sid, difficulty="medium").origin == "official"


def test_a_guided_session_fills_math_cells_with_templates_when_the_bank_is_empty(clients, db):
    seed_skills(db)
    _, student = clients
    plan = student.post("/api/sessions/start", json={"minutes": 25, "section": "math"}).json()
    ids = [s["item_id"] for s in plan["steps"] if s.get("item_id")]
    assert ids, plan
    served = [db.get(Item, i) for i in ids]
    assert all(i.origin == "template" and i.status == "verified" for i in served)
    assert len(set(ids)) == len(ids)
    item = student.get(f"/api/items/{ids[0]}").json()
    assert item["stem"] and "solutions" not in item and "key" not in item


# ---- tickets: a template family never closes its own ticket -------------------------------------
def test_same_template_family_cannot_count_but_another_family_can(db):
    seed_skills(db)
    sid = get("radical_extraneous").skill_id
    miss_item, same_family, other_family = materialize(db, "radical_extraneous", 1), materialize(db, "radical_extraneous", 4), \
        materialize(db, "discriminant_k", 1)
    assert miss_item.skill_id == other_family.skill_id == sid
    t = tickets.Ticket(id="t", origin_family_id=ticket_service.family_of(miss_item), state=tickets.State.RETRY_DUE,
                       repaired_on=study_day() - timedelta(days=3))

    def ev(item, n):
        return tickets.Evidence(attempt_id=f"a{n}", correct=True, on=study_day(), family_id=ticket_service.family_of(item))
    assert tickets.classify(t, ev(same_family, 1)) == (False, "same item family as the original miss")
    assert tickets.classify(t, ev(other_family, 2))[0] is True


# ---- reveal: solutions only after an attempt, and only when the key is revealed -------------------
def test_solutions_are_revealed_with_the_key_never_before(clients, db):
    seed_skills(db)
    _, student = clients
    item = materialize(db, "quad_vertex_value", 2)
    db.commit()  # materialize joins the caller's transaction; the API reads committed rows
    key = json.loads(item.key)[0]
    wrong = next(L for L in "ABCD" if L != key)
    first = student.post("/api/attempts", json={"item_id": item.id, "idempotency_key": "t-reveal-1", "answer": wrong,
                                                "confidence": "sure"}).json()
    assert first["revealed"] is False and "solutions" not in first
    retry = student.post("/api/attempts", json={"item_id": item.id, "idempotency_key": "t-reveal-2", "answer": key,
                                                "flags": {"cold_retry": True}}).json()
    assert retry["revealed"] is True and [s["path"] for s in retry["solutions"]] == ["algebra", "desmos"]
    assert sum(s["faster"] for s in retry["solutions"]) == 1


def test_the_requested_quantity_trap_names_the_cause(clients, db):
    seed_skills(db)
    _, student = clients
    item = materialize(db, "quad_vertex_value", 1)
    db.commit()
    traps = json.loads(item.content)["distractor_traps"]
    letter = next(L for L, t in traps.items() if t == "requested_quantity")
    assert trap_for(item, letter) == "requested_quantity" and trap_for(item, json.loads(item.key)[0]) is None
    att = student.post("/api/attempts", json={"item_id": item.id, "idempotency_key": "t-rq-0001", "answer": letter,
                                              "confidence": "sure"}).json()
    d = student.post(f"/api/attempts/{att['attempt_id']}/diagnose", json={"cold_retry_correct": True}).json()
    assert d["cause"] == "requested_quantity"
    num = materialize(db, "sum_product_roots", 1)
    wrong_entry = next(iter(json.loads(num.content)["distractor_traps"]))
    assert trap_for(num, wrong_entry) in {"sign_slip", "forgot_divide_by_a", "sum_product_swap", "rearrange_slip"}


# ---- W1's timed assembler, through its template_supply hook ---------------------------------------
def test_timed_assembler_fills_advanced_math_from_templates(clients, db, monkeypatch):
    from peak import timed
    from peak.templates import supply

    seed_skills(db)
    for dom in ("algebra", "problem_solving_data_analysis", "geometry_trigonometry"):
        for name in OFFICIAL_SKILLS[dom]:
            for diff in ("easy", "medium", "hard"):
                official(db, skill_id(dom, name), n=2, diff=diff)
    monkeypatch.setattr(timed, "template_supply", supply.template_supply)  # what the captain wires at merge
    _, student = clients
    module = student.post("/api/timed/modules", json={"section": "math", "kind": "module"}).json()
    served = [db.get(Item, it["id"]) for it in module["items"]]
    domains = {s.id: s.domain for s in db.scalars(select(Skill))}
    adv = [i for i in served if domains[i.skill_id] == "advanced_math"]
    assert len(module["items"]) == 22 and len(adv) == 8
    assert all(i.origin == "template" and i.status == "verified" for i in adv)
    assert all("solutions" not in it and "key" not in it for it in module["items"])


# ---- the audit CLI -----------------------------------------------------------------------------
def test_audit_cli_reports_zero_key_errors(capsys):
    assert cli(["audit", "--n", "12"]) == 0
    out = capsys.readouterr().out
    assert "AUDIT CLEAN" in out and all(name in out for name in FAMILIES)


def test_show_cli_renders_an_instance(capsys):
    assert cli(["show", "radical_extraneous", "--seed", "1"]) == 0
    out = capsys.readouterr().out
    assert "KEY:" in out and "desmos (faster here)" in out and "PROBLEMS: none" in out


def test_attempts_table_untouched_by_supply(clients, db):
    seed_skills(db)
    template_supply(db, user_id(clients), skill_id=get("hidden_powers").skill_id, difficulty="hard", n=2)
    assert db.scalar(select(func.count()).select_from(Attempt)) == 0


# ---- regressions from the cross-vendor review (Codex Astra, merge f057dc9) ------------------------
def test_long_terminating_decimal_accepts_its_grid_forms():
    """P1: 91/8 = 11.375 doesn't fit five characters, so 11.38 (rounded) and 11.37 (truncated) must be keys."""
    assert tb.entry_forms(tb.sp.Rational(91, 8)) == ["91/8", "11.38", "11.37"]
    assert tb.entry_forms(tb.sp.Rational(-91, 8)) == ["-91/8", "-11.38", "-11.37"]
    item = Item(format="numeric", key=json.dumps(build("linear_system_constant", 5).rendered["key"]))
    assert all(item_svc.grade(item, e) == (True, None) for e in ("91/8", "11.37", "11.38"))
    assert item_svc.grade(item, "11.4") == (False, None)


def test_an_invalid_alternate_key_fails_verification():
    """An alternate key must be the exact value or a permitted rounding/truncation: ['7/3', '2'] is rejected."""
    R = tb.sp.Rational
    inst = build("sum_product_roots", 1)
    bad = {**inst.rendered, "key": ["7/3", "2"]}
    assert tb.check_numeric(bad, R(7, 3))
    assert any("disagree" in p for p in tb.generic_problems(get("sum_product_roots"), bad))
    assert tb.check_numeric({**inst.rendered, "key": tb.entry_forms(R(7, 3))}, R(7, 3)) == []


@pytest.mark.parametrize("name", FAMILIES)
def test_every_path_ends_on_an_explicit_answer_step(name):
    """Each path's LAST step states the answer (choice letter and text, or the entry). A path that stops at a
    boundary is caught even when the key's digits appear earlier (discriminant_k seed 14: the 4 in b^2 - 4ac)."""
    inst = build(name, 14)
    for sol in inst.rendered["solutions"]:
        assert tb.plain_text(sol["steps"][-1]).startswith("Answer:")
    # Without the display line, the authored method itself still concludes with the key (discriminant_k seed 14
    # used to stop at the boundary 3 with key 4).
    assert tb.authored_path_problems(tb.without_answer_line(inst.rendered)) == []


def test_fingerprint_ignores_c2_in_the_infinitely_many_variant():
    fam = get("linear_system_constant")
    a, b2 = build(fam, 262), build(fam, 337)
    assert a.params["mode"] == b2.params["mode"] == "many" and a.params["c2"] != b2.params["c2"]
    assert a.rendered["stem"] == b2.rendered["stem"] and fam.fingerprint(a.params) == fam.fingerprint(b2.params)


def test_the_worked_example_is_never_the_question_she_is_on(clients, db):
    seed_skills(db)
    uid, (_, student) = user_id(clients), clients
    sid = get("circle_standard_form").skill_id
    active = session_plan.pick(db, uid, skill_id=sid)  # what she's answering (no attempt yet)
    db.commit()
    ex = student.post(f"/api/skills/{sid}/example", json={"idempotency_key": "ex-regress-1", "item_id": active.id}).json()
    assert ex["id"] != active.id and ex["key"] and [s["path"] for s in ex["solutions"]] == ["algebra", "desmos"]
    db.expire_all()
    worked = db.scalar(select(Attempt).where(Attempt.idempotency_key == "ex-regress-1"))
    assert json.loads(worked.params) == json.loads(db.get(Item, ex["id"]).content)["template"]["params"]


def test_supply_resumes_past_duplicate_seeds(clients, db):
    """Easy cofunction_trig used to stall at 19 distinct items: every call re-spent its budget on the same
    duplicate seeds from zero. Seeds up to the last stored one are already examined, so the search resumes."""
    seed_skills(db)
    uid = user_id(clients)
    sid = get("cofunction_trig").skill_id
    served = set()
    for i in range(24):
        got = template_supply(db, uid, skill_id=sid, difficulty="easy", n=1)
        if not got:
            break
        served.add(json.loads(got[0].content)["template"]["fingerprint"])
        item_svc.record_attempt(db, user_id=uid, item=got[0], idempotency_key=f"t-resume-{i:03d}", answer="A")
    assert len(served) > 19


def test_one_at_a_time_picks_rotate_families(clients, db):
    seed_skills(db)
    uid = user_id(clients)
    sid = get("quad_vertex_value").skill_id
    first = session_plan.pick(db, uid, skill_id=sid, difficulty="medium")
    second = session_plan.pick(db, uid, skill_id=sid, difficulty="medium", exclude={first.id})
    assert {first.family_id, second.family_id} == {"tpl:quad_vertex_value", "tpl:exp_base_rate"}


def test_timed_template_fill_keeps_the_numeric_quota_and_reveals_paths(clients, db):
    from peak import timed

    seed_skills(db)
    for dom in ("algebra", "problem_solving_data_analysis", "geometry_trigonometry"):
        for name in OFFICIAL_SKILLS[dom]:
            for diff in ("easy", "medium", "hard"):
                official(db, skill_id(dom, name), n=2, diff=diff)
    _, student = clients
    module = student.post("/api/timed/modules", json={"section": "math", "kind": "module"}).json()
    db.expire_all()
    adv = [i for i in (db.get(Item, it["id"]) for it in module["items"]) if i.origin == "template"]
    quota = sum(numeric for d, _, _, numeric in timed.blueprint("math", "module", 22) if d == "advanced_math")
    assert len(adv) == 8 and quota > 0 and sum(i.format == "numeric" for i in adv) == quota
    answers = {it["id"]: {"answer": json.loads(db.get(Item, it["id"]).key)[0], "flagged": False, "eliminated": [],
                          "elapsed_ms": 30_000, "changes": 0} for it in module["items"]}
    assert student.put(f"/api/timed/modules/{module['id']}/responses",
                       json={"seq": 1, "responses": answers}).status_code == 200
    review = student.post(f"/api/timed/modules/{module['id']}/submit", json={"idempotency_key": "t-sub-0001"}).json()
    rows = {r["item_id"]: r for r in review["items"]}
    assert all(rows[i.id]["revealed"] and rows[i.id]["solutions"] for i in adv)
    db.expire_all()
    for i in adv:
        a = db.scalar(select(Attempt).where(Attempt.item_id == i.id))
        assert json.loads(a.params) == json.loads(i.content)["template"]["params"]


def test_a_session_preview_saves_no_template_items(clients, db):
    seed_skills(db)
    _, student = clients
    r = student.get("/api/sessions/preview", params={"minutes": 25, "section": "math"})
    assert r.status_code == 200 and r.json()["questions"] > 0
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Item).where(Item.origin == "template")) == 0


def test_radius_for_diameter_is_a_requested_quantity_miss(clients, db):
    from peak.templates import REQUESTED_QUANTITY_TRAPS

    seed_skills(db)
    _, student = clients
    seed = next(s for s in range(1, 300, 3) if build("circle_standard_form", s).params["ask"] == "diameter")
    item = materialize(db, "circle_standard_form", seed)
    db.commit()
    letter = next(L for L, t in json.loads(item.content)["distractor_traps"].items() if t == "radius_vs_diameter")
    att = student.post("/api/attempts", json={"item_id": item.id, "idempotency_key": "t-rvd-0001", "answer": letter,
                                              "confidence": "sure"}).json()
    d = student.post(f"/api/attempts/{att['attempt_id']}/diagnose", json={"cold_retry_correct": True}).json()
    assert d["cause"] == "requested_quantity"
    assert "forgot_sqrt" not in REQUESTED_QUANTITY_TRAPS and "sign_slip" not in REQUESTED_QUANTITY_TRAPS


# ---- regressions from the second Astra review (on dcf016f) ----------------------------------------
def test_supply_cursor_advances_past_a_run_of_duplicates(clients, db):
    """Easy hidden_powers: the 42nd distinct item is at seed 681, after 60+ duplicate seeds. A search that ends in
    duplicates saves its cursor, so the next call continues instead of rescanning the same seeds forever."""
    seed_skills(db)
    uid = user_id(clients)
    sid = get("hidden_powers").skill_id
    served, empties = set(), 0
    for i in range(80):
        got = template_supply(db, uid, skill_id=sid, difficulty="easy", n=1)
        if not got:
            empties += 1
            if empties > 4:
                break
            continue
        served.add(json.loads(got[0].content)["template"]["fingerprint"])
        item_svc.record_attempt(db, user_id=uid, item=got[0], idempotency_key=f"t-cursor-{i:03d}", answer="A")
    assert len(served) >= 42
    cursor = db.scalar(select(Item).where(Item.source_ref == "hidden_powers:cursor:easy"))
    assert cursor is not None and cursor.status == "pulled" and not item_svc.servable(cursor, purpose="drill")


def test_a_row_stored_before_a_fix_gets_the_current_key(clients, db):
    """A legacy linear_system_constant:5 row with only ["91/8"] is refreshed when reused (and by refresh_all)."""
    from peak.templates.materialize import refresh_all

    seed_skills(db)
    item = materialize(db, "linear_system_constant", 5)
    item.key, version = '["91/8"]', item.version
    db.commit()
    again = materialize(db, "linear_system_constant", 5)
    assert again.id == item.id and json.loads(again.key) == ["91/8", "11.38", "11.37"] and again.version == version + 1
    assert item_svc.grade(again, "11.37") == (True, None)
    again.key = '["91/8"]'
    db.commit()
    assert refresh_all(db) == {"checked": 1, "updated": 1, "pulled": 0}


def test_an_authored_path_that_stops_short_fails_before_the_answer_line(monkeypatch):
    """discriminant_k seed 14: the Desmos method must itself reach 4 (the least integer above the boundary 3);
    the display-only "Answer:" line can't stand in for it."""
    fam = get("discriminant_k")
    inst = build(fam, 14)
    assert "least integer is 4" in tb.plain_text(inst.rendered["solutions"][1]["steps"][-2])
    real = type(fam).render

    def short(self, params):
        r = real(self, params)
        return {**r, "solutions": [{**s, "steps": s["steps"][:-1]} if s["path"] == "desmos" else s for s in r["solutions"]]}
    monkeypatch.setattr(type(fam), "render", short)
    assert any("desmos path never reaches the key on its own" in p for p in build(fam, 14).problems)


def test_a_legacy_fingerprint_still_blocks_the_identical_question(clients, db):
    """Seed 262 stored under the old fingerprint (with c2) and attempted: the identical seed-337 question must
    not come back as fresh, because fingerprints are recomputed from the stored params."""
    seed_skills(db)
    uid = user_id(clients)
    fam = get("linear_system_constant")
    old = materialize(db, fam, 262)
    content = json.loads(old.content)
    content["template"]["fingerprint"] = repr(sorted((k, v) for k, v in content["template"]["params"].items()
                                                     if not k.startswith("_") and k != "costume"))
    old.content = json.dumps(content)
    item_svc.record_attempt(db, user_id=uid, item=old, idempotency_key="t-legacy-0001", answer="1")
    got = template_supply(db, uid, skill_id=fam.skill_id, difficulty=old.difficulty, n=40)
    assert got and all(json.loads(i.content)["stem"] != content["stem"] for i in got)
    assert all(i.source_ref != "linear_system_constant:337" for i in got)


def test_quantity_tags_match_what_each_distractor_computes():
    from peak.templates import REQUESTED_QUANTITY_TRAPS as Q

    assert {"percent_from_base", "sum_product_swap", "requested_quantity", "radius_vs_diameter"} <= Q
    traps = build("percent_change_chain", 8).rendered["distractor_traps"]  # reverse problem: final x m, not / m
    assert "wrong_operation" in traps.values() and "percent_of_vs_change" not in traps.values()
    assert "wrong_operation" not in Q and "wrong_base" not in Q
