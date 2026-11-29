"""The constant k that gives exactly one real solution, or no real solution (Advanced Math, Nonlinear equations).
Numeric entry.

Spec: Gemini 4 Carbon (ax^2 + bx + k = d in three costumes); the "no real solutions, least integer k" variant is added
for the brief's no-solution case. Algebra (b^2 - 4ac = 0) is the faster path: Desmos needs a slider.
Traps: forgot_4, b_not_squared, sign_slip (the d moved without its sign), boundary_inclusion, wrong_inequality.
"""
from __future__ import annotations

import math
import random

import sympy as sp

from .. import base as b
from .skills import NONLINEAR_EQUATIONS

X, K = sp.Symbol("x"), sp.Symbol("k")


class DiscriminantK(b.Family):
    name = "discriminant_k"
    skill_id = NONLINEAR_EQUATIONS
    trap = "desmos_vs_algebra"
    desmos_ok = True
    format = "numeric"
    cosmetic = ("costume",)

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            mode = "one"
            if difficulty == "easy":
                a, d = rng.choice([2, 4]), rng.randint(1, 9)
                costume = rng.choice(["equation", "function"])
            elif difficulty == "medium":
                a, d = rng.choice([2, 4]), rng.choice([v for v in range(-9, 10) if v])
                costume = rng.choice(["equation", "function", "graph"])
            else:
                mode = rng.choice(["one", "none"])
                a, d = rng.choice([3, 5] if mode == "one" else [1, 2, 3, 4]), rng.choice([v for v in range(-9, 10) if v])
                costume = rng.choice(["equation", "graph"])
            bb = rng.choice([v for v in range(-12, 13) if v])
            if abs(bb * bb + 4 * a * d) >= 100 * a or abs(bb * bb - 4 * a * d) >= 100 * a:
                raise b.Reject
            boundary = sp.Rational(bb * bb + 4 * a * d, 4 * a)  # discriminant = 0 here
            if mode == "one":
                key = boundary
                if difficulty == "easy" and not (key.q == 1 and key > 0):
                    raise b.Reject
                if difficulty == "medium" and not ((d < 0 and key.q == 1) or (d > 0 and key.q in (2, 4, 8))):
                    raise b.Reject
                if difficulty == "hard" and key.q == 1:
                    raise b.Reject
            else:
                if boundary.q != 1:
                    raise b.Reject  # an integer boundary makes the boundary trap exact
                key = boundary + 1  # a > 0: no real solutions when k > boundary
            if not b.fits_entry(key) or key == 0:
                raise b.Reject
            P = {"a": a, "b": bb, "d": d, "mode": mode, "costume": costume, "_level": difficulty}
            if len(self._traps(P)) < 3:
                raise b.Reject
            return P
        return b.draw(rng, one, tries=3000)

    @staticmethod
    def _boundary(P) -> sp.Rational:
        return sp.Rational(P["b"] ** 2 + 4 * P["a"] * P["d"], 4 * P["a"])

    def _key(self, P) -> sp.Rational:
        return self._boundary(P) + (1 if P["mode"] == "none" else 0)

    def _traps(self, P) -> dict[str, str]:
        a, bb, d = P["a"], P["b"], P["d"]
        if P["mode"] == "one":
            cands = [("forgot_4", sp.Rational(bb * bb + a * d, a)), ("sign_slip", sp.Rational(bb * bb - 4 * a * d, 4 * a)),
                     ("b_not_squared", sp.Rational(bb + 4 * a * d, 4 * a))]
        else:
            bd = self._boundary(P)
            cands = [("boundary_inclusion", bd), ("wrong_inequality", bd - 1),
                     ("forgot_4", math.floor(sp.Rational(bb * bb + a * d, a)) + 1),
                     ("sign_slip", math.floor(sp.Rational(bb * bb - 4 * a * d, 4 * a)) + 1)]
        out: dict[str, str] = {}
        seen = {self._key(P)}
        for trap, v in cands:
            v = sp.Rational(v)
            if v in seen or not b.fits_entry(v):
                continue
            seen.add(v)
            out[b.entry_forms(v)[0]] = trap
        return out

    def render(self, P: dict) -> dict:
        a, bb, d, mode = P["a"], P["b"], P["d"], P["mode"]
        key = self._key(P)
        quad = b.poly([(a, b.x_pow("x", 2)), (bb, b.x_pow("x", 1)), (1, b.mi("k"))])
        k_const = b.t(", where ") + b.math(b.mi("k")) + b.t(" is a constant,")
        outcome = "exactly one real solution" if mode == "one" else "no real solutions"
        ask = "What is the value of " if mode == "one" else "What is the least integer value of "
        if P["costume"] == "equation":
            stem = (b.p(b.math(quad, b.mo("="), b.num(d)))
                    + b.p(b.t("In the given equation, ") + b.math(b.mi("k")) + b.t(f" is a constant. The equation has {outcome}. ")
                          + b.t(ask) + b.math(b.mi("k")) + b.t("?")))
        elif P["costume"] == "function":
            stem = b.p(b.t("For the function ") + b.math(b.mi("f"), b.paren(b.mi("x")), b.mo("="), quad) + k_const
                       + b.t(" the equation ") + b.math(b.mi("f"), b.paren(b.mi("x")), b.mo("="), b.num(d))
                       + b.t(f" has {outcome}. ") + b.t(ask) + b.math(b.mi("k")) + b.t("?"))
        else:
            meets = "intersects the line" if mode == "one" else "does not intersect the line"
            tail = " at exactly one point" if mode == "one" else ""
            stem = b.p(b.t("In the xy-plane, the graph of ") + b.math(b.mi("y"), b.mo("="), quad) + k_const
                       + b.t(f" {meets} ") + b.math(b.mi("y"), b.mo("="), b.num(d)) + b.t(f"{tail}. ") + b.t(ask)
                       + b.math(b.mi("k")) + b.t("?"))
        c_html = b.mrow(b.mi("k"), b.mo(b.MINUS if d > 0 else "+"), b.mn(abs(d)))
        bd = self._boundary(P)
        algebra = [
            b.t("Get one side to 0 first: ") + b.math(b.poly([(a, b.x_pow("x", 2)), (bb, b.x_pow("x", 1))]), b.mo("+"),
                                                       b.paren(c_html), b.mo("="), b.mn(0))
            + b.t(f", so c = k {'−' if d > 0 else '+'} {abs(d)}, not k."),
            b.t("One real solution means the discriminant is 0: ")
            + b.math(b.msup(b.paren(b.num(bb)), b.mn(2)), b.mo(b.MINUS), b.mn(4), b.paren(b.mn(a)), b.paren(c_html), b.mo("="), b.mn(0))
            + b.t(", so ") + b.math(b.mi("k"), b.mo("="), b.num(bd)) + b.t("."),
        ]
        if mode == "none":
            algebra.append(b.t(f"No real solutions means the discriminant is negative, which happens when k > {b.sgn(bd)}. "
                               f"The least integer bigger than {b.sgn(bd)} is {b.sgn(key)} ({b.sgn(bd)} itself gives one solution)."))
        desmos = [
            b.t("Type the left side as y = ... with k, and add a slider for k; also type y = " + b.sgn(d) + "."),
            b.t("Drag k until the parabola " + ("just touches the line." if mode == "one" else "just stops touching the line.")),
            b.t("A slider rarely lands exactly on " + b.sgn(bd) + ", so you'd still check it with b² − 4ac."),
        ]
        why_end = (f"k = {b.sgn(key)}." if mode == "one"
                   else f"that's {b.sgn(bd)}, where it touches once, so the least integer with no solutions is {b.sgn(key)}.")
        rationale = b.p(b.t(f"Never touch b² − 4ac until one side is zero: that {b.sgn(d)} is pure sign-trap bait. "
                            f"Move it over first so c = k {'−' if d > 0 else '+'} {abs(d)}, not k. Then set "
                            f"b² − 4ac = 0 and solve: {why_end} Beats fighting a Desmos slider."))
        if mode == "one":  # each path concludes with the answer it reached
            desmos.append(b.t(f"The parabola just touches the line at k = {b.sgn(key)}; b² − 4ac = 0 pins it exactly."))
        else:
            desmos.append(b.t(f"It touches once at k = {b.sgn(bd)} and stops touching right after, so the least "
                              f"integer is {b.sgn(key)}."))
        return {"stem": stem, "choices": None, "format": "numeric", "key": b.entry_forms(key),
                "distractor_traps": self._traps(P), "solutions": b.solutions(algebra, desmos, "algebra"),
                "rationale": rationale, "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        """Find every k that satisfies the stem's condition, independently, and require exactly the key."""
        expr = sp.expand(b.stem_equation(R["stem"], {"x": X, "k": K}))
        poly = sp.Poly(expr, X)
        if poly.degree() != 2 or poly.LC().free_symbols:
            return [f"expected a quadratic in x with a constant leading coefficient, got {expr}"]
        disc = sp.discriminant(poly.as_expr(), X)
        text = b.plain_text(R["stem"])
        if "exactly one" in text:
            cands = [s for s in sp.solve(sp.Eq(disc, 0), K) if s.is_real]
            if len(cands) != 1:
                return [f"{len(cands)} values of k give exactly one solution: {cands}"]
            return b.check_numeric(R, cands[0])
        if "no real solutions" in text or "does not intersect" in text:
            region = sp.solve_univariate_inequality(disc < 0, K, relational=False)
            if "least integer" not in text or region.inf == -sp.oo:
                return ["no-solution variant must ask for the least integer and be bounded below"]
            least = sp.floor(region.inf) + 1 if region.inf.is_integer or region.left_open else sp.ceiling(region.inf)
            if least not in region or (least - 1) in region:
                return [f"least integer {least} is wrong for {region}"]
            return b.check_numeric(R, least)
        return ["stem states no solution-count condition"]
