"""Seed -> verified Item. Deterministic: the same (family, seed) always renders the same question and key."""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ..db import now, uid
from ..models import Item
from .base import Family, end_paths_at_answer, generic_problems


@dataclass
class Instance:
    family: Family
    seed: int
    params: dict
    rendered: dict
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def source_ref(self) -> str:
        return f"{self.family.name}:{self.seed}"


def rng_for(family: str, seed: int) -> random.Random:
    # A str seed is hashed with SHA-512 by random.seed (version 2), so this is stable across runs and PYTHONHASHSEED.
    return random.Random(f"peak-template:{family}:{seed}")


def build(family: Family | str, seed: int) -> Instance:
    """Sample, render and verify one instance without touching the database."""
    from . import get

    fam = get(family) if isinstance(family, str) else family
    difficulty = fam.difficulty_for(seed)
    params = fam.sample(rng_for(fam.name, seed), difficulty)
    rendered = end_paths_at_answer(fam.render(params))
    problems = generic_problems(fam, rendered)
    try:
        problems += fam.verify(params, rendered)
    except Exception as error:  # a verifier that can't decide is a failed verification, never a pass
        problems.append(f"verifier raised {type(error).__name__}: {error}")
    return Instance(fam, seed, params, rendered, problems)


def content_of(inst: Instance) -> dict:
    r = inst.rendered
    return {
        # Shaped like an imported official item (qbank.to_item), so the player renders it unchanged.
        "stem": r["stem"], "passage": None, "choices": r.get("choices"), "format": "html", "needs_figure": False,
        "solutions": r["solutions"],
        "distractor_traps": r["distractor_traps"],
        "template": {"family": inst.family.name, "seed": inst.seed, "params": inst.params,
                     "fingerprint": inst.family.fingerprint(inst.params), "trap": inst.family.trap,
                     "desmos_ok": inst.family.desmos_ok},
    }


def to_item(inst: Instance) -> Item:
    if not inst.ok:
        raise ValueError(f"{inst.source_ref} failed verification: {inst.problems}")
    r = inst.rendered
    return Item(
        origin="template", family_id=f"tpl:{inst.family.name}", source_ref=inst.source_ref,
        skill_id=inst.family.skill_id, difficulty=r["difficulty"], format=r["format"], benchmark_locked=False,
        status="verified", rights="original", content=json.dumps(content_of(inst)), key=json.dumps(r["key"]),
        rationale=r["rationale"],
    )


def stored(db, source_ref: str) -> Item | None:
    return db.scalar(select(Item).where(Item.origin == "template", Item.source_ref == source_ref))


def store(db, inst: Instance) -> Item:
    """Insert inside the CALLER's transaction and never commit: a planner preview that rolls back leaves nothing.
    A concurrent insert of the same (origin, source_ref) is absorbed by ON CONFLICT DO NOTHING. (A SAVEPOINT would
    not do on SQLite: pysqlite opens no transaction before the first write, so the savepoint starts one and its
    RELEASE commits it.)"""
    item = to_item(inst)
    values = {c.key: getattr(item, c.key) for c in Item.__table__.columns}
    values.update(id=uid(), created=now(), version=1)
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    db.execute(insert(Item).values(**values).on_conflict_do_nothing(index_elements=["origin", "source_ref"]))
    return stored(db, inst.source_ref)


def materialize(db, family: Family | str, seed: int) -> Item | None:
    """The stored Item for (family, seed), creating it if verification passes. A failed instance is never stored."""
    from . import get

    fam = get(family) if isinstance(family, str) else family
    existing = stored(db, f"{fam.name}:{seed}")
    if existing:
        return existing if existing.status == "verified" else None
    inst = build(fam, seed)
    return store(db, inst) if inst.ok else None
