"""Math templates (PRD F12) and dual solutions (F13): every family verifies, determinism by seed, the verification gate,
fresh supply, the planner fallback, the ticket rule, the reveal, and W1's assembler hook."""
import json
from datetime import date, timedelta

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
    assert db.scalar(select(func.count()).select_from(Item).where(Item.origin == "template")) == 0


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
                       repaired_on=date.today() - timedelta(days=3))

    def ev(item, n):
        return tickets.Evidence(attempt_id=f"a{n}", correct=True, on=date.today(), family_id=ticket_service.family_of(item))
    assert tickets.classify(t, ev(same_family, 1)) == (False, "same item family as the original miss")
    assert tickets.classify(t, ev(other_family, 2))[0] is True


# ---- reveal: solutions only after an attempt, and only when the key is revealed -------------------
def test_solutions_are_revealed_with_the_key_never_before(clients, db):
    seed_skills(db)
    _, student = clients
    item = materialize(db, "quad_vertex_value", 2)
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
