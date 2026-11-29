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


# Distractor tags whose value is a DIFFERENT quantity than the one asked (PRD s5.2 requested quantity: x vs 6x,
# radius vs diameter, one root vs the sum), checked against what each distractor computes:
#   requested_quantity    the x of the vertex for its value; the multiplier 1.21 for the percent change
#   radius_vs_diameter    radius for diameter, or the reverse
#   percent_of_vs_change  96 (percent of) for 4 (percent change), or the reverse; dollars changed for the final price
#   percent_from_base     121% (the multiplier as a percent) for the 21% change
#   sum_product_swap      the product c/a when asked the sum, or the sum when asked the product
# Wrong-operation or wrong-rule tags (sign_slip, forgot_sqrt, wrong_operation, ...) are not quantity errors.
REQUESTED_QUANTITY_TRAPS = frozenset({"requested_quantity", "radius_vs_diameter", "percent_of_vs_change",
                                      "percent_from_base", "sum_product_swap"})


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
