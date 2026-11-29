"""`python -m peak.templates audit --n 200`: materialize n instances per family in a throwaway database, re-verify
each stored row (what the student is actually served), and print one line per family. Exit status 1 on any key error,
duplicate choice, invalid entry or rejected instance."""
from __future__ import annotations

import json
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session as OrmSession

from ..db import Base
from ..models import Item
from ..seed import seed_skills
from . import REGISTRY, get
from .base import authored_path_problems, generic_problems, without_answer_line
from .materialize import build, materialize


@dataclass
class Row:
    family: str
    skill_id: str
    fmt: str
    n: int = 0
    stored: int = 0
    key_errors: int = 0
    dup_choices: int = 0
    bad_entries: int = 0
    bad_paths: int = 0  # a solution path that never reaches the key (PRD F13)
    other: int = 0
    distinct: int = 0
    levels: Counter = field(default_factory=Counter)
    faster: Counter = field(default_factory=Counter)
    examples: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return (self.stored == self.n and not self.key_errors and not self.dup_choices and not self.bad_entries
                and not self.bad_paths and not self.other)


def _classify(row: Row, problems: list[str]):
    for p in problems:
        if p.startswith("duplicate choices"):
            row.dup_choices += 1
        elif "invalid entry" in p:
            row.bad_entries += 1
        elif "path never reaches the key" in p:
            row.bad_paths += 1
        elif p.startswith(("markup", "solutions", "exactly one path", "no rationale", "empty stem", "difficulty")):
            row.other += 1
        else:
            row.key_errors += 1
        if len(row.examples) < 3:
            row.examples.append(p)


def rendered_from(item: Item) -> dict:
    c = json.loads(item.content)
    return {"stem": c["stem"], "choices": c.get("choices"), "format": item.format, "key": json.loads(item.key),
            "distractor_traps": c.get("distractor_traps") or {}, "solutions": c.get("solutions") or [],
            "rationale": item.rationale, "difficulty": item.difficulty}


def audit(n: int = 200, families: list[str] | None = None) -> list[Row]:
    names = families or sorted(REGISTRY)
    with tempfile.TemporaryDirectory(prefix="peak-audit-") as tmp:
        engine = create_engine(f"sqlite:///{Path(tmp) / 'audit.db'}")
        Base.metadata.create_all(engine)
        rows = []
        with OrmSession(engine) as db:
            seed_skills(db)
            for name in names:
                fam = get(name)
                row = Row(name, fam.skill_id, fam.format)
                fps = set()
                for seed in range(n):
                    row.n += 1
                    inst = build(fam, seed)
                    if not inst.ok:
                        _classify(row, inst.problems)
                        continue
                    item = materialize(db, fam, seed)
                    if item is None:
                        _classify(row, ["not stored"])
                        continue
                    # Re-verify the stored row, independently of the in-memory render.
                    params = json.loads(item.content)["template"]["params"]
                    again = rendered_from(item)
                    problems = (generic_problems(fam, again) + authored_path_problems(without_answer_line(again))
                                + fam.verify(params, again))
                    if problems:
                        _classify(row, problems)
                        continue
                    row.stored += 1
                    fps.add(fam.fingerprint(params))
                    row.levels[item.difficulty] += 1
                    row.faster[next(s["path"] for s in again["solutions"] if s["faster"])] += 1
                row.distinct = len(fps)
                rows.append(row)
            assert db.scalar(select(Item.id).where(Item.origin != "template").limit(1)) is None
        engine.dispose()
    return rows


def table(rows: list[Row]) -> str:
    head = ("family", "skill", "fmt", "n", "stored", "key_err", "dup_ch", "bad_entry", "bad_path", "other", "distinct",
            "e/m/h", "faster alg/des")
    lines = [head]
    for r in rows:
        lines.append((r.family, r.skill_id.split(".")[1][:28], r.fmt, str(r.n), str(r.stored), str(r.key_errors),
                      str(r.dup_choices), str(r.bad_entries), str(r.bad_paths), str(r.other), str(r.distinct),
                      f"{r.levels['easy']}/{r.levels['medium']}/{r.levels['hard']}",
                      f"{r.faster['algebra']}/{r.faster['desmos']}"))
    tot = ("TOTAL", "", "", str(sum(r.n for r in rows)), str(sum(r.stored for r in rows)),
           str(sum(r.key_errors for r in rows)), str(sum(r.dup_choices for r in rows)),
           str(sum(r.bad_entries for r in rows)), str(sum(r.bad_paths for r in rows)), str(sum(r.other for r in rows)),
           str(sum(r.distinct for r in rows)), "", "")
    lines.append(tot)
    widths = [max(len(line[i]) for line in lines) for i in range(len(head))]
    out = [" | ".join(c.ljust(w) for c, w in zip(line, widths)) for line in lines]
    out.insert(1, "-+-".join("-" * w for w in widths))
    out.insert(len(out) - 1, "-+-".join("-" * w for w in widths))
    for r in rows:
        for ex in r.examples:
            out.append(f"  {r.family}: {ex}")
    return "\n".join(out)
