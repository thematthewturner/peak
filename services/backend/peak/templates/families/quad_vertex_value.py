"""Minimum or maximum VALUE of a quadratic (Advanced Math, Nonlinear functions). Multiple choice.

Spec: Gemini 4 Carbon (standard form, three costumes); a factored-form costume is added at hard because a changed
layout is one of her documented traps ("same math, new costume").
Traps: requested_quantity (the x where it happens), sign_slip (x = b/2a), constant_as_extreme (c, the y-intercept;
x = -b/a lands on the same value by symmetry, so it isn't a separate choice).
"""
from __future__ import annotations

import random

import sympy as sp

from .. import base as b
from .skills import NONLINEAR_FUNCTIONS

X = sp.Symbol("x")


class QuadVertexValue(b.Family):
    name = "quad_vertex_value"
    skill_id = NONLINEAR_FUNCTIONS
    trap = "requested_quantity"
    desmos_ok = True
    format = "mc"
    cosmetic = ("costume",)

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            if difficulty == "easy":
                a, h = rng.choice([2, 3]), rng.randint(1, 3)
                c = rng.randint(1, 50)
                costume = "function"
            elif difficulty == "medium":
                a, h = rng.choice([-3, -2, 2, 3, 4]), rng.choice([v for v in range(-6, 7) if v])
                c = rng.choice([v for v in range(-30, 51) if v])
                costume = rng.choice(["function", "parabola"])
            else:
                costume = rng.choice(["function", "parabola", "elevation", "factored"])
                if costume == "factored":  # built from its roots h - r, h + r: a(x - h)^2 - a r^2
                    a, h, r = rng.choice([-5, -4, -3, -2, 2, 3, 4, 5]), rng.choice([v for v in range(-6, 7) if v]), rng.randint(1, 5)
                    c = a * (h * h - r * r)
                    if c == 0:
                        raise b.Reject
                else:
                    a, h = rng.choice([-16, -5, -4, 4, 5]), rng.choice([-6, -5, -4, -3, 3, 4, 5, 6])
                    c = rng.choice([v for v in range(-30, 51) if v])
            k = c - a * h * h  # f(h) = a h^2 - 2a h^2 + c
            if difficulty == "easy" and k <= 0:
                raise b.Reject
            if difficulty == "medium" and not (a < 0 or h < 0 or k < 0):
                raise b.Reject
            if difficulty == "hard" and costume != "factored" and not (c < 0 or h < 0):
                raise b.Reject
            vals = [k, h, c + 3 * a * h * h, c]  # key, requested_quantity, sign_slip, constant_as_extreme
            if len(set(vals)) != 4:
                raise b.Reject
            return {"a": a, "h": h, "c": c, "costume": costume, "_level": difficulty, "_shuffle": rng.randrange(10**6)}
        return b.draw(rng, one, tries=4000)

    def _expr(self, P) -> str:
        a, h, c = P["a"], P["h"], P["c"]
        if P["costume"] == "factored":
            k = c - a * h * h
            r = int(sp.sqrt(sp.Rational(-k, a)))
            r1, r2 = h - r, h + r

            def factor(root):
                return b.paren(b.mi("x"), b.mo(b.MINUS if root > 0 else "+"), b.mn(abs(root))) if root else b.mi("x")
            lead = (b.mo(b.MINUS) if a < 0 else "") + (b.mn(abs(a)) if abs(a) != 1 else "")
            return lead + factor(r1) + factor(r2)
        return b.poly([(a, b.x_pow("x", 2)), (-2 * a * h, b.x_pow("x", 1)), (c, "")])

    def render(self, P: dict) -> dict:
        a, h, c = P["a"], P["h"], P["c"]
        k = c - a * h * h
        bb = -2 * a * h
        fx = self._expr(P)
        word = "minimum" if a > 0 else "maximum"
        f_of_x = b.math(b.mi("f"), b.paren(b.mi("x")))
        if P["costume"] == "parabola":
            stem = b.p(b.t("In the xy-plane, the graph of ") + b.math(b.mi("y"), b.mo("="), fx)
                       + b.t(f" is a parabola with a {word} y-value of ") + b.math(b.mi("k"))
                       + b.t(". What is the value of ") + b.math(b.mi("k")) + b.t("?"))
        elif P["costume"] == "elevation":
            # "for every real x" closes the gap Sol found: a finite survey line might not reach the vertex.
            stem = b.p(b.t("A survey line runs in both directions from a reference marker. Let ") + b.math(b.mi("x"))
                       + b.t(" be the signed position, in meters, of a point on the line (negative on one side of the marker, "
                             "positive on the other). The elevation ") + b.math(b.mi("E"), b.paren(b.mi("x")))
                       + b.t(", in meters relative to sea level, at position ") + b.math(b.mi("x")) + b.t(" is modeled by ")
                       + b.math(b.mi("E"), b.paren(b.mi("x")), b.mo("="), fx)
                       + b.t(" for every real number ") + b.math(b.mi("x"))
                       + b.t(f". What is the {word} elevation, in meters relative to sea level, given by this model?"))
        else:
            stem = (b.p(b.t("The function ") + b.math(b.mi("f")) + b.t(" is defined by ")
                        + b.math(b.mi("f"), b.paren(b.mi("x")), b.mo("="), fx) + b.t("."))
                    + b.p(b.t(f"What is the {word} value of ") + f_of_x + b.t("?")))
        wrong = [(b.math(b.num(h)), h, "requested_quantity"),
                 (b.math(b.num(c + 3 * a * h * h)), c + 3 * a * h * h, "sign_slip"),
                 (b.math(b.num(c)), c, "constant_as_extreme")]
        choices, letter, traps = b.assemble(random.Random(P["_shuffle"]), (b.math(b.num(k)), k), wrong)
        if P["costume"] == "factored":
            r = int(sp.sqrt(sp.Rational(-k, a)))
            first = (b.t(f"The roots are {b.sgn(h - r)} and {b.sgn(h + r)}, and the vertex sits halfway between them: ")
                     + b.math(b.mi("x"), b.mo("="), b.num(h)) + b.t("."))
        else:
            first = (b.t("The vertex is at ") + b.math(b.mi("x"), b.mo("="), b.mfrac(b.mrow(b.mo(b.MINUS), b.mi("b")), b.mrow(b.mn(2), b.mi("a"))),
                                                         b.mo("="), b.mfrac(b.num(-bb), b.num(2 * a)), b.mo("="), b.num(h))
                     + b.t(". Watch every negative sign."))
        algebra = [
            b.t(f"{'Opens up' if a > 0 else 'Opens down'} (a = {b.sgn(a)}), so the vertex is a {word}. Don't grab the y-intercept {b.sgn(c)}."),
            first,
            b.t(f"That x is where the {word} happens, not the {word}. Plug it back in: the value is ") + b.math(b.num(k)) + b.t("."),
        ]
        desmos = [
            b.t("Type ") + b.math(b.mi("y"), b.mo("="), fx) + b.t(" into Desmos."),
            b.t("Zoom out if you need to, then tap the gray dot at the vertex (not the y-intercept at x = 0)."),
            b.t("Read the second number of ") + b.math(b.paren(b.num(h), b.mo(","), b.num(k)))
            + b.t(f": the y-value {b.sgn(k)} is the {word}."),
        ]
        rationale = b.p(b.t(f"Ignore {b.sgn(c)}, that's just the y-intercept photobombing the choices. The turning point is at "
                            f"x = {b.sgn(h)}, and careful: that's where the {word} happens, not the {word} itself. Plug {b.sgn(h)} "
                            f"back in to get {b.sgn(k)}. Or graph it in Desmos and tap the vertex dot."))
        return {"stem": stem, "choices": choices, "format": "mc", "key": [letter], "distractor_traps": traps,
                "solutions": b.solutions(algebra, desmos, "desmos"), "rationale": rationale, "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        """Read the function from the stem, find its extreme value with calculus, and check every choice."""
        eq = b.first_equation(R["stem"])
        f = b.read(eq.partition("=")[2], {"x": X})
        poly = sp.Poly(sp.expand(f), X)
        if poly.degree() != 2:
            return [f"stem function is not quadratic: {f}"]
        crit = sp.solve(sp.diff(f, X), X)
        value = sp.nsimplify(f.subs(X, crit[0]))
        want = "minimum" if poly.LC() > 0 else "maximum"
        if want not in b.plain_text(R["stem"]):
            return [f"stem should ask for the {want} (leading coefficient {poly.LC()})"]
        return b.check_mc(R, b.choice_values(R), lambda v: b.same(v, value))
