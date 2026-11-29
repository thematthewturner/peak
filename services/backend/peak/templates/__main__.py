"""CLI: `python -m peak.templates audit --n 200` and `python -m peak.templates show <family> [--seed N]`."""
from __future__ import annotations

import argparse
import json
import sys

from . import REGISTRY
from .audit import audit, table
from .base import plain_text
from .materialize import build


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m peak.templates")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit", help="materialize n instances per family in a temp DB and verify every one")
    a.add_argument("--n", type=int, default=200)
    a.add_argument("--family", action="append", choices=sorted(REGISTRY))
    sub.add_parser("refresh", help="bring stored template rows up to the current family code (after an upgrade)")
    s = sub.add_parser("show", help="render one instance as text (stem, choices, key, solutions)")
    s.add_argument("family", choices=sorted(REGISTRY))
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.cmd == "refresh":
        from ..db import SessionLocal
        from .materialize import refresh_all

        with SessionLocal() as db:
            out = refresh_all(db)
            db.commit()
        print(json.dumps(out))
        return 0
    if args.cmd == "audit":
        rows = audit(args.n, args.family)
        print(table(rows))
        clean = all(r.clean for r in rows)
        print("\nAUDIT CLEAN: zero key errors, zero duplicate choices" if clean else "\nAUDIT FAILED")
        return 0 if clean else 1

    inst = build(args.family, args.seed)
    r = inst.rendered
    if args.json:
        print(json.dumps({"params": inst.params, "rendered": r, "problems": inst.problems}, indent=2))
        return 0
    print(f"{inst.source_ref} [{r['difficulty']}, {r['format']}]")
    print(plain_text(r["stem"]))
    for letter, html in (r.get("choices") or {}).items():
        print(f"  {letter}) {plain_text(html)}")
    print(f"KEY: {r['key']}   traps: {r['distractor_traps']}")
    for sol in r["solutions"]:
        print(f"-- {sol['path']}{' (faster here)' if sol['faster'] else ''}")
        for step in sol["steps"]:
            print(f"   {plain_text(step)}")
    print("WHY:", plain_text(r["rationale"]))
    print("PROBLEMS:", inst.problems or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
