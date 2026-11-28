"""Fresh template items for a skill x difficulty cell (the planner's and the timed assembler's fallback).

Fresh means never attempted by this user and not a repeat of a question she has seen: two seeds that land on the
same parameters share a fingerprint, and only one of them is ever stored. Families are interleaved so a set gets
variety, and a family listed in `avoid_families` (the family of the miss a ticket is about) is never used.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Iterator

from sqlalchemy import select

from ..models import Attempt, Item
from . import families_for
from .base import Family
from .materialize import build, store

MAX_NEW_SEEDS = 60  # per family per call: a family that keeps failing verification stops, it doesn't spin


def _fingerprint(item: Item) -> str | None:
    return json.loads(item.content or "{}").get("template", {}).get("fingerprint")


def _candidates(db, fam: Family, difficulty: str, attempted: set[str], skip: set[str]) -> Iterator[Item]:
    rows = db.scalars(select(Item).where(Item.origin == "template", Item.family_id == f"tpl:{fam.name}")).all()
    by_seed: dict[int, Item] = {}
    for it in rows:
        try:
            by_seed[int((it.source_ref or "").rsplit(":", 1)[1])] = it
        except (IndexError, ValueError):
            continue
    used = {_fingerprint(it) for it in rows if it.id in attempted}
    present = {_fingerprint(it) for it in rows}
    # 1. Already materialized and still unseen (an earlier plan made it but she never got to it).
    for seed in sorted(by_seed):
        it = by_seed[seed]
        if (it.difficulty == difficulty and it.status == "verified" and not it.benchmark_locked
                and it.id not in skip and _fingerprint(it) not in used):
            yield it
    # 2. New seeds of this difficulty.
    tries = 0
    for seed in fam.seeds_for(difficulty):
        if seed in by_seed:
            continue
        tries += 1
        if tries > MAX_NEW_SEEDS:
            return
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
                    avoid_families: Iterable[str] = ()) -> list[Item]:
    """Up to `n` persisted, verified template Items for this skill and difficulty that this user has never
    attempted, none of them in `exclude` (item ids), drawn round-robin across the skill's families."""
    avoid = set(avoid_families)
    fams = [f for f in families_for(skill_id) if f"tpl:{f.name}" not in avoid and difficulty in f.levels]
    if n <= 0 or not fams:
        return []
    attempted = set(db.scalars(select(Attempt.item_id).where(Attempt.user_id == user_id)))
    skip = attempted | set(exclude)
    streams = [_candidates(db, f, difficulty, attempted, skip) for f in fams]
    out: list[Item] = []
    while streams and len(out) < n:
        for s in list(streams):
            it = next(s, None)
            if it is None:
                streams.remove(s)
                continue
            if it.id in skip:
                continue
            skip.add(it.id)
            out.append(it)
            if len(out) >= n:
                break
    return out
