"""Math item templates (PRD F12) with dual solution paths (F13). Contract: docs/V2.md "W3 contract".

Each family lives in peak/templates/families/. An instance is stored as
Item(origin="template", family_id="tpl:<family>", source_ref="<family>:<seed>", status="verified") only after its
independent SymPy verifier passes; `python -m peak.templates audit --n 200` checks every family.
"""
from __future__ import annotations

import json

from .base import Family
from .families import ALL

REGISTRY: dict[str, Family] = {f.name: f for f in ALL}


def get(name: str) -> Family:
    try:
        return REGISTRY[name]
    except KeyError:
        raise KeyError(f"unknown template family {name!r}; known: {sorted(REGISTRY)}") from None


def families_for(skill_id: str | None) -> list[Family]:
    return [f for f in ALL if f.skill_id == skill_id]


def skills() -> set[str]:
    return {f.skill_id for f in ALL}


# Distractor tags that mean "answered a different quantity than the one asked" (PRD s5.2 requested quantity:
# x vs 6x, radius vs diameter, one root vs the sum, percent of vs percent change). Other tags in the same families
# (sign_slip, forgot_sqrt, ...) are not quantity errors.
REQUESTED_QUANTITY_TRAPS = frozenset({"requested_quantity", "radius_vs_diameter", "percent_of_vs_change",
                                      "one_root_not_sum"})


def trap_for(item, answer: str | None) -> str | None:
    """The named trap her answer fell into on a template item (MC letter or numeric value), if any."""
    if item is None or item.origin != "template" or not answer:
        return None
    traps = json.loads(item.content or "{}").get("distractor_traps") or {}
    if item.format == "mc":
        return traps.get(answer.strip().upper())
    from ..entry import validate_entry

    mine = validate_entry(answer)
    if not mine.ok:
        return None
    return next((trap for wrong, trap in traps.items() if (w := validate_entry(wrong)).ok and w.value == mine.value), None)


from .materialize import build, materialize  # noqa: E402
from .supply import template_supply  # noqa: E402

__all__ = ["Family", "REGISTRY", "REQUESTED_QUANTITY_TRAPS", "build", "families_for", "get", "materialize", "skills",
           "template_supply", "trap_for"]
