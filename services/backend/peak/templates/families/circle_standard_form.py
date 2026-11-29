"""Complete the square to get a circle's radius, diameter or center (Geometry and Trigonometry, Circles). Multiple choice.

Spec authored by Claude Opus 5.5 in the Carbon spec shape (the Antigravity quota ran out before this family's call).
x^2 + y^2 + Dx + Ey + F = 0 with D = -2h, E = -2k, F = h^2 + k^2 - r^2; hard items scale the whole equation.
Traps: radius_vs_diameter, forgot_sqrt (r^2), constant_slip (forgets to add the completed-square constants: r^2 = -F),
sign_slip (center (-h, -k)), half_slip (center from D and E without halving).
"""
from __future__ import annotations

import math
import random

import sympy as sp

from .. import base as b
from .skills import CIRCLES

X, Y = sp.Symbol("x"), sp.Symbol("y")


def root_html(n: int, coef: int = 1) -> str:
    """coef * sqrt(n) in simplest radical form (sqrt(20) -> 2 sqrt(5)), or an integer for a perfect square."""
    out, inside = coef, n
    for f in range(math.isqrt(n), 1, -1):
        if inside % (f * f) == 0:
            out, inside = coef * f, inside // (f * f)
            break
    if inside == 1:
        return b.mn(out)
    return (b.mn(out) if out != 1 else "") + b.msqrt(b.mn(inside))


def point_html(h, k) -> str:
    return b.math(b.paren(b.num(h), b.mo(","), b.num(k)))


class CircleStandardForm(b.Family):
    name = "circle_standard_form"
    skill_id = CIRCLES
    trap = "requested_quantity"
    desmos_ok = True
    format = "mc"

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            h, k = rng.choice([v for v in range(-9, 10) if v]), rng.choice([v for v in range(-9, 10) if v])
            if difficulty == "easy":
                r2, s, ask = rng.randint(2, 9) ** 2, 1, "radius"
            elif difficulty == "medium":
                r2, s, ask = rng.randint(2, 12) ** 2, 1, rng.choice(["radius", "diameter", "center"])
            else:
                s = rng.choice([1, 2, 3])
                r2 = rng.choice([n for n in range(5, 150) if math.isqrt(n) ** 2 != n and all(n % (p * p) for p in (2, 3, 5, 7))]
                                if rng.random() < 0.5 else [v * v for v in range(2, 13)])
                ask = rng.choice(["radius", "diameter", "center"])
                if s == 1 and math.isqrt(r2) ** 2 == r2:
                    raise b.Reject  # hard needs a twist: a scaled equation or a radical radius
            F = h * h + k * k - r2
            if F <= -r2 or -F <= 0 or F == 0:
                raise b.Reject  # -F > 0 keeps the constant_slip choice real; F != 0 keeps it in the equation
            if ask == "center" and abs(h) == abs(k):
                raise b.Reject
            P = {"h": h, "k": k, "r2": r2, "s": s, "ask": ask, "_level": difficulty, "_shuffle": rng.randrange(10**6)}
            if len({self._value_key(c) for c in self._options(P)}) != 4:
                raise b.Reject
            return P
        return b.draw(rng, one, tries=6000)

    def _options(self, P) -> list[tuple[str, object, str | None]]:
        """(html, sort value, trap) with the key first."""
        h, k, r2, ask = P["h"], P["k"], P["r2"], P["ask"]
        r = sp.sqrt(r2)
        slip = -(h * h + k * k - r2)  # r^2 = -F
        if ask == "center":
            return [(point_html(h, k), None, None), (point_html(-h, -k), None, "sign_slip"),
                    (point_html(2 * h, 2 * k), None, "half_slip"), (point_html(-2 * h, -2 * k), None, "half_slip")]
        if ask == "radius":
            return [(b.math(root_html(r2)), r, None), (b.math(root_html(r2, 2)), 2 * r, "radius_vs_diameter"),
                    (b.math(b.mn(r2)), sp.Integer(r2), "forgot_sqrt"), (b.math(root_html(slip)), sp.sqrt(slip), "constant_slip")]
        return [(b.math(root_html(r2, 2)), 2 * r, None), (b.math(root_html(r2)), r, "radius_vs_diameter"),
                (b.math(b.mn(2 * r2)), sp.Integer(2 * r2), "forgot_sqrt"),
                (b.math(root_html(slip, 2)), 2 * sp.sqrt(slip), "constant_slip")]

    @staticmethod
    def _value_key(opt) -> str:
        return b.plain_text(opt[0])

    def render(self, P: dict) -> dict:
        h, k, r2, s, ask = P["h"], P["k"], P["r2"], P["s"], P["ask"]
        D, E, F = -2 * h, -2 * k, h * h + k * k - r2
        lhs = b.poly([(s, b.x_pow("x", 2)), (s, b.x_pow("y", 2)), (s * D, b.mi("x")), (s * E, b.mi("y")), (s * F, "")])
        ask_text = {"radius": "What is the radius of the circle?", "diameter": "What is the diameter of the circle?",
                    "center": "What are the coordinates of the center of the circle?"}[ask]
        stem = (b.p(b.t("The equation of a circle in the xy-plane is shown.")) + b.p(b.math(lhs, b.mo("="), b.mn(0)))
                + b.p(b.t(ask_text)))
        opts = self._options(P)
        numeric = ask != "center"
        choices, letter, traps = b.assemble(random.Random(P["_shuffle"]), (opts[0][0], opts[0][1] if numeric else None),
                                            [(o[0], o[1] if numeric else None, o[2]) for o in opts[1:]])
        sq_x = b.msup(b.paren(b.mi("x"), b.mo(b.MINUS if h > 0 else "+"), b.mn(abs(h))), b.mn(2))
        sq_y = b.msup(b.paren(b.mi("y"), b.mo(b.MINUS if k > 0 else "+"), b.mn(abs(k))), b.mn(2))
        std = b.math(sq_x, b.mo("+"), sq_y, b.mo("="), b.mn(r2))
        r_text = b.plain_text(b.math(root_html(r2))).replace("sqrt(", "√").replace(")", "")
        algebra = []
        if s != 1:
            algebra.append(b.t(f"Divide everything by {s} first so x² and y² have coefficient 1."))
        algebra += [
            b.t(f"Complete the square: half of {b.sgn(D)} is {b.sgn(-h)}, half of {b.sgn(E)} is {b.sgn(-k)}; add "
                f"{h * h} and {k * k} to both sides."),
            b.t("That gives ") + std + b.t("."),
            b.t({"radius": f"r² = {r2}, so the radius is {r_text}, not {r2}.",
                 "diameter": f"r² = {r2}, so r = {r_text} and the diameter is twice that.",
                 "center": f"Read the center with the signs flipped back: ({b.sgn(h)}, {b.sgn(k)})."}[ask]),
        ]
        desmos = [
            b.t("Type the equation exactly as given; Desmos draws the circle."),
            b.t("Tap the leftmost and rightmost points of the circle (Desmos marks them)."),
            b.t({"radius": "Their x-values differ by the diameter; halve it for the radius.",
                 "diameter": "Their x-values differ by the diameter.",
                 "center": "The center's x is halfway between them; do the same with the top and bottom points for y."}[ask]),
        ]
        added = f"add {h * h} and {k * k} to the right side too"
        rationale = b.p(b.t(
            ("First divide by " + str(s) + ". " if s != 1 else "")
            + f"Completing the square turns it into (x {'−' if h > 0 else '+'} {abs(h)})² + (y {'−' if k > 0 else '+'} {abs(k)})² = {r2}. "
            + {"radius": f"That {r2} is r², not r, so the radius is {r_text}. And don't forget to {added}; skipping that is how you'd get {b.sgn(-F)}.",
               "diameter": f"That {r2} is r², so r = {r_text}, and the question wants the whole width: double it.",
               "center": f"The signs flip: x {'−' if h > 0 else '+'} {abs(h)} means the center's x is {b.sgn(h)}. Halve first, then flip."}[ask]))
        answer = choices[letter]  # each path concludes with the answer it reached
        algebra.append(b.t(f"So the {ask} is ") + answer + b.t("."))
        desmos.append(b.t({"radius": "Half that width is the radius: ", "diameter": "That width is the diameter: ",
                           "center": "Together the two midpoints give the center: "}[ask]) + answer + b.t("."))
        return {"stem": stem, "choices": choices, "format": "mc", "key": [letter], "distractor_traps": traps,
                "solutions": b.solutions(algebra, desmos, "algebra"), "rationale": rationale, "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        """Read the equation, find center and radius by calculus (the center is where both partials vanish)."""
        G = sp.expand(b.stem_equation(R["stem"], {"x": X, "y": Y}))
        poly = sp.Poly(G, X, Y)
        a = poly.coeff_monomial(X**2)
        if a == 0 or poly.coeff_monomial(Y**2) != a or poly.coeff_monomial(X * Y) != 0:
            return [f"not a circle: {G}"]
        G = G / a
        sol = sp.solve([sp.diff(G, X), sp.diff(G, Y)], [X, Y], dict=True)[0]
        h, k = sol[X], sol[Y]
        r2 = -G.subs({X: h, Y: k})
        if not r2 > 0:
            return [f"radius squared {r2} is not positive"]
        text = b.plain_text(R["stem"])
        vals = b.choice_values(R)
        if "center" in text:
            return b.check_mc(R, vals, lambda v: isinstance(v, (tuple, sp.Tuple)) and len(v) == 2 and v[0] == h and v[1] == k)
        truth = sp.sqrt(r2) * (2 if "diameter" in text else 1)
        return b.check_mc(R, vals, lambda v: not isinstance(v, (tuple, sp.Tuple)) and b.same(v, truth))
