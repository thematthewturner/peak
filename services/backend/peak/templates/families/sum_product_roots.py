"""Sum or product of the solutions of ax^2 + bx + c = dx + e (Advanced Math, Nonlinear equations). Numeric entry.

Spec: Gemini 4 Carbon. Roots are real and irrational, so the -B/A, C/A shortcut is the point (after moving
everything to one side). Traps: sign_slip, forgot_divide_by_a, sum_product_swap, rearrange_slip.
"""
from __future__ import annotations

import math
import random

import sympy as sp

from .. import base as b
from .skills import NONLINEAR_EQUATIONS

X = sp.Symbol("x")


def _square(n: int) -> bool:
    return n >= 0 and math.isqrt(n) ** 2 == n


class SumProductRoots(b.Family):
    name = "sum_product_roots"
    skill_id = NONLINEAR_EQUATIONS
    trap = "requested_quantity"
    desmos_ok = True
    format = "numeric"
    cosmetic = ("costume",)

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            if difficulty == "easy":
                a, ask, costume = rng.choice([2, 3, 4, 5]), "sum", "direct"
            elif difficulty == "medium":
                a, ask, costume = rng.choice([2, 3, 4, 5, 6]), rng.choice(["sum", "product"]), rng.choice(["direct", "named"])
            else:
                a, ask, costume = rng.choice([7, 8, 9, 11, 12]), rng.choice(["sum", "product"]), "graphs"
            bb, d = rng.randint(-12, 12), rng.choice([v for v in range(-12, 13) if v])
            c, e = rng.randint(-15, 15), rng.choice([v for v in range(-15, 16) if v])
            B, C = bb - d, c - e
            disc = B * B - 4 * a * C
            if B == 0 or C == 0 or disc <= 0 or _square(disc) or abs(B) == abs(C) or a * -B == C or a * C == -B:
                raise b.Reject
            key = sp.Rational(-B, a) if ask == "sum" else sp.Rational(C, a)
            if difficulty == "easy" and not (key.q == 1 and key > 0):
                raise b.Reject
            if difficulty == "medium" and (key.q == 1 or not (B > 0 or ask == "product")):
                raise b.Reject
            if difficulty == "hard" and math.gcd(abs((-B if ask == "sum" else C)), a) != 1:
                raise b.Reject
            if not b.fits_entry(key):
                raise b.Reject
            P = {"a": a, "b": bb, "c": c, "d": d, "e": e, "ask": ask, "costume": costume, "_level": difficulty}
            if len(self._traps(P)) < 3:
                raise b.Reject
            return P
        return b.draw(rng, one, tries=3000)

    @staticmethod
    def _net(P) -> tuple[int, int, int]:
        return P["a"], P["b"] - P["d"], P["c"] - P["e"]

    def _key(self, P) -> sp.Rational:
        A, B, C = self._net(P)
        return sp.Rational(-B, A) if P["ask"] == "sum" else sp.Rational(C, A)

    def _traps(self, P) -> dict[str, str]:
        A, B, C = self._net(P)
        if P["ask"] == "sum":
            cands = [("sign_slip", sp.Rational(B, A)), ("forgot_divide_by_a", -B), ("sum_product_swap", sp.Rational(C, A)),
                     ("rearrange_slip", sp.Rational(-P["b"], A))]
        else:
            cands = [("sign_slip", sp.Rational(-C, A)), ("forgot_divide_by_a", C), ("sum_product_swap", sp.Rational(-B, A)),
                     ("rearrange_slip", sp.Rational(P["c"], A))]
        out: dict[str, str] = {}
        seen = {self._key(P)}
        for trap, v in cands:
            if v in seen or not b.fits_entry(v):
                continue
            seen.add(v)
            out[b.entry_forms(v)[0]] = trap
        return out

    def render(self, P: dict) -> dict:
        a, bb, c, d, e, ask = P["a"], P["b"], P["c"], P["d"], P["e"], P["ask"]
        A, B, C = self._net(P)
        key = self._key(P)
        quad = b.poly([(a, b.x_pow("x", 2)), (bb, b.x_pow("x", 1)), (c, "")])
        line = b.poly([(d, b.x_pow("x", 1)), (e, "")])
        if P["costume"] == "direct":
            stem = b.p(b.math(quad, b.mo("="), line)) + b.p(b.t(f"What is the {ask} of the solutions to the given equation?"))
        elif P["costume"] == "named":
            asked = b.math(b.mi("r"), b.mo("+"), b.mi("s")) if ask == "sum" else b.math(b.mi("r"), b.mi("s"))
            stem = (b.p(b.math(quad, b.mo("="), line))
                    + b.p(b.t("If ") + b.math(b.mi("r")) + b.t(" and ") + b.math(b.mi("s"))
                          + b.t(" are the two solutions to the given equation, what is the value of ") + asked + b.t("?")))
        else:
            stem = b.p(b.t("In the xy-plane, the graphs of ") + b.math(b.mi("y"), b.mo("="), quad) + b.t(" and ")
                       + b.math(b.mi("y"), b.mo("="), line)
                       + b.t(f" intersect at two points. What is the {ask} of the x-coordinates of these two points?"))
        std = b.math(b.poly([(A, b.x_pow("x", 2)), (B, b.x_pow("x", 1)), (C, "")]), b.mo("="), b.mn(0))
        formula = (b.mfrac(b.mrow(b.mo(b.MINUS), b.mi("b")), b.mi("a")) if ask == "sum" else b.mfrac(b.mi("c"), b.mi("a")))
        algebra = [
            b.t("Move everything to one side: ") + std + b.t("."),
            b.t(f"Read off a = {A}, b = {b.sgn(B)}, c = {b.sgn(C)}."),
            b.t(f"The {ask} of the solutions is ") + b.math(formula, b.mo("="), b.num(key)) + b.t(". No solving needed."),
        ]
        two = "graph both sides" if P["costume"] != "graphs" else "graph both equations"
        desmos = [
            b.t(f"Type the equation in as given ({two}) and tap the two intersection points."),
            b.t(f"Their x-values are messy decimals; {'add' if ask == 'sum' else 'multiply'} them on a new line."),
            b.t(f"You get about {float(key):.5g}, then you still have to turn it into the exact {b.sgn(key)}."),
        ]
        std_text = f"{b.sgn(A)}x² {'+' if B > 0 else b.MINUS} {abs(B)}x {'+' if C > 0 else b.MINUS} {abs(C)} = 0"
        rule = "−b/a" if ask == "sum" else "c/a"
        rationale = b.p(b.t(f"Step away from the quadratic formula; those square roots are pure chaos. Shove everything left first so it becomes "
                            f"{std_text}. The {ask} of the solutions is just {rule} = {b.sgn(key)}. "
                            f"Watch the sign, and don't forget to divide by {A}!"))
        return {"stem": stem, "choices": None, "format": "numeric", "key": b.entry_forms(key),
                "distractor_traps": self._traps(P), "solutions": b.solutions(algebra, desmos, "algebra"),
                "rationale": rationale, "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        roots = sp.solve(b.stem_equation(R["stem"], {"x": X}), X)
        if len(roots) != 2 or not all(r.is_real for r in roots):
            return [f"equation should have two distinct real solutions, got {roots}"]
        text = b.plain_text(R["stem"])
        if " sum " in text or "r+s" in text:
            truth = sp.nsimplify(sp.simplify(roots[0] + roots[1]))
        elif " product " in text or "value of rs" in text:
            truth = sp.nsimplify(sp.simplify(roots[0] * roots[1]))
        else:
            return ["stem asks neither the sum nor the product"]
        return b.check_numeric(R, truth)
