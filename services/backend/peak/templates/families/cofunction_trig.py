"""Cofunctions, sin(theta) = cos(90 deg - theta), and right-triangle ratios (Geometry and Trigonometry, Right triangles
and trigonometry). Multiple choice.

Spec authored by Claude Opus 5.5 in the Carbon spec shape (the Antigravity quota ran out before this family's call).
Traps: same_angle_slip (cos A for cos B), ratio_flip (reciprocal or tangent), complement_equal (sets the angles equal),
supplement_slip (adds to 180), sign_slip.
"""
from __future__ import annotations

import random
import re

import sympy as sp

from .. import base as b
from .skills import RIGHT_TRIANGLE_TRIG

K = sp.Symbol("k")
TRIPLES = [(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (20, 21, 29), (9, 40, 41), (12, 35, 37), (11, 60, 61),
           (28, 45, 53), (33, 56, 65), (16, 63, 65), (48, 55, 73), (13, 84, 85), (36, 77, 85), (39, 80, 89), (65, 72, 97)]
DEG = "°"


def trig(fn: str, angle: str) -> str:
    return b.mi(fn) + b.paren(b.mi(angle))


class CofunctionTrig(b.Family):
    name = "cofunction_trig"
    skill_id = RIGHT_TRIANGLE_TRIG
    trap = "same_angle_slip"
    desmos_ok = False
    format = "mc"

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            if difficulty == "easy":
                kind, (a, bb, c) = rng.choice(["sin_to_cos", "cos_to_sin"]), rng.choice(TRIPLES[:5])
            elif difficulty == "medium":
                kind = rng.choice(["sin_to_cos", "cos_to_sin", "solve"])
                a, bb, c = rng.choice(TRIPLES)
            else:
                kind = rng.choice(["tan_to_cos", "solve"])
                a, bb, c = rng.choice(TRIPLES)
            if rng.random() < 0.5:
                a, bb = bb, a  # either leg can be opposite A
            P = {"kind": kind, "a": a, "b": bb, "c": c, "_level": difficulty, "_shuffle": rng.randrange(10**6)}
            if kind == "solve":
                m, n = rng.sample([2, 3, 4, 5, 6] if difficulty == "hard" else [1, 2, 3, 4], 2)
                p, q = rng.randint(-20, 30), rng.randint(-20, 30)
                if (90 - p - q) % (m + n):
                    raise b.Reject
                k = (90 - p - q) // (m + n)
                if not (0 < m * k + p < 90 and 0 < n * k + q < 90) or m * k + p == 45:
                    raise b.Reject
                P.update({"m": m, "n": n, "p": p, "q": q})
                for key in ("a", "b", "c"):
                    del P[key]
            vals = [v for _, v, _ in self._options(P)]
            if len(set(vals)) != 4 or any(v <= 0 for v in vals):
                raise b.Reject
            return P
        return b.draw(rng, one, tries=6000)

    def _options(self, P) -> list[tuple[str, sp.Rational, str | None]]:
        """(html, value, trap), key first."""
        if P["kind"] == "solve":
            m, n, p, q = P["m"], P["n"], P["p"], P["q"]
            vals = [(sp.Rational(90 - p - q, m + n), None), (sp.Rational(q - p, m - n), "complement_equal"),
                    (sp.Rational(180 - p - q, m + n), "supplement_slip"), (sp.Rational(90 + p + q, m + n), "sign_slip")]
        else:
            a, bb, c = P["a"], P["b"], P["c"]  # a opposite A, b adjacent to A, c hypotenuse
            if P["kind"] == "cos_to_sin":  # given cos(A) = b/c, find sin(B) = b/c
                vals = [(sp.Rational(bb, c), None), (sp.Rational(a, c), "same_angle_slip"),
                        (sp.Rational(c, bb), "ratio_flip"), (sp.Rational(a, bb), "ratio_flip")]
            else:  # sin_to_cos or tan_to_cos: find cos(B) = a/c
                vals = [(sp.Rational(a, c), None), (sp.Rational(bb, c), "same_angle_slip"),
                        (sp.Rational(c, a), "ratio_flip"),
                        (sp.Rational(a, bb), "ratio_flip") if P["kind"] == "sin_to_cos" else (sp.Rational(bb, a), "ratio_flip")]
        return [(b.math(b.num(v)), v, trap) for v, trap in vals]

    def render(self, P: dict) -> dict:
        opts = self._options(P)
        choices, letter, traps = b.assemble(random.Random(P["_shuffle"]), (opts[0][0], opts[0][1]),
                                            [(h, v, t) for h, v, t in opts[1:]])
        key = opts[0][1]
        if P["kind"] == "solve":
            m, n, p, q = P["m"], P["n"], P["p"], P["q"]
            e1 = b.poly([(m, b.mi("k")), (p, "")])
            e2 = b.poly([(n, b.mi("k")), (q, "")])
            stem = (b.p(b.math(b.mi("sin"), b.paren(b.paren(e1), b.mo(DEG)), b.mo("="), b.mi("cos"), b.paren(b.paren(e2), b.mo(DEG))))
                    + b.p(b.t("In the given equation, ") + b.math(e1) + b.t(" and ") + b.math(e2)
                          + b.t(" are the measures, in degrees, of two acute angles. What is the value of ")
                          + b.math(b.mi("k")) + b.t("?")))
            s1 = f"({m if m != 1 else ''}k {'+' if p >= 0 else b.MINUS} {abs(p)})"
            s2 = f"({n if n != 1 else ''}k {'+' if q >= 0 else b.MINUS} {abs(q)})"
            algebra = [
                b.t("Sine of one acute angle equals cosine of the other exactly when the angles are complements: they add to 90, they're not equal."),
                b.t(f"{s1} + {s2} = 90, so {m + n}k {'+' if p + q >= 0 else b.MINUS} {abs(p + q)} = 90."),
                b.t(f"k = {b.sgn(key)}. Check: the angles are {m * key + p}{DEG} and {n * key + q}{DEG}, and they add to 90{DEG}."),
            ]
            desmos = [
                b.t(f"Set Desmos to degrees, then graph y = sin({m}x {'+' if p >= 0 else b.MINUS} {abs(p)}) − "
                    f"cos({n}x {'+' if q >= 0 else b.MINUS} {abs(q)})."),
                b.t("Tap the zeros: there are several, because sine and cosine repeat."),
                b.t("Keep the one that makes both angles acute. Slower than the one-line algebra."),
            ]
            rationale = b.p(b.t(f"sin(x{DEG}) = cos(y{DEG}) means the angles are complements: they add to 90, they don't equal each other. "
                                f"So {s1} + {s2} = 90, which gives k = {b.sgn(key)}. Setting them equal is the trap, and so is using 180 "
                                f"(that's supplements, a different party)."))
        else:
            a, bb, c = P["a"], P["b"], P["c"]
            given_fn, given_v = {"sin_to_cos": ("sin", sp.Rational(a, c)), "cos_to_sin": ("cos", sp.Rational(bb, c)),
                                 "tan_to_cos": ("tan", sp.Rational(a, bb))}[P["kind"]]
            ask_fn = "sin" if P["kind"] == "cos_to_sin" else "cos"
            stem = b.p(b.t("In right triangle ") + b.math(b.mi("ABC")) + b.t(", angle ") + b.math(b.mi("C"))
                       + b.t(" is a right angle and ") + b.math(trig(given_fn, "A"), b.mo("="), b.num(given_v))
                       + b.t(". What is the value of ") + b.math(trig(ask_fn, "B")) + b.t("?"))
            other = {"sin": "cos", "cos": "sin"}
            if P["kind"] == "tan_to_cos":
                algebra = [
                    b.t(f"tan(A) = {a}/{bb} means the side opposite A is {a} and the side next to A is {bb}; the hypotenuse is {c} "
                        f"({a}² + {bb}² = {c}²)."),
                    b.t(f"cos(B) uses the side next to B, which is the side opposite A: cos(B) = {a}/{c}."),
                    b.t("Same thing as sin(A): the cosine of one acute angle is the sine of the other."),
                ]
            else:
                algebra = [
                    b.t(f"A and B are the two acute angles, so they add to 90{DEG}."),
                    b.t(f"{ask_fn}(B) = {other[ask_fn]}(90{DEG} − B) = {given_fn}(A)."),
                    b.t(f"So {ask_fn}(B) = {b.sgn(given_v)}. No sides needed."),
                ]
            desmos = [
                b.t("Set Desmos to degrees."),
                b.t(f"Type {ask_fn}(90 − arc{given_fn}({given_v.p}/{given_v.q})) and read the decimal."),
                b.t("Then match it to a choice by turning each fraction into a decimal. Slower than the identity."),
            ]
            if P["kind"] == "tan_to_cos":
                rationale = b.p(b.t(f"Draw it: tan(A) = {a}/{bb} gives legs {a} and {bb}, hypotenuse {c}. The side next to B is the one "
                                    f"across from A, so cos(B) = {a}/{c}. If you got {bb}/{c}, that's cos(A): right ratio, wrong angle."))
            else:
                rationale = b.p(b.t(f"Sine and cosine are the same ratio wearing different name tags: in a right triangle, the "
                                    f"{given_fn} of one acute angle is the {other[given_fn]} of the other. So {ask_fn}(B) = "
                                    f"{given_fn}(A) = {b.sgn(given_v)}. No sides, no drama. {b.sgn(opts[1][1])} is "
                                    f"{ask_fn}(A): right idea, wrong angle."))
        answer = choices[letter]  # each path concludes with the answer it reached
        if P["kind"] == "solve":
            desmos.append(b.t("The zero where both angles are acute is k = ") + answer + b.t("."))
        else:
            algebra.append(b.t(f"So {'sin' if P['kind'] == 'cos_to_sin' else 'cos'}(B) = ") + answer + b.t("."))
            desmos.append(b.t(f"The decimal is about {float(key):.4f}, which is ") + answer + b.t("."))
        return {"stem": stem, "choices": choices, "format": "mc", "key": [letter], "distractor_traps": traps,
                "solutions": b.solutions(algebra, desmos, "algebra"), "rationale": rationale, "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        """Each choice is tested on its own: for the solve variant, does that k make both angles acute and sin = cos?
        For a triangle, build angle A from the given ratio and evaluate the asked function of B = 90 deg - A."""
        texts = b.math_texts(R["stem"])
        vals = b.choice_values(R)
        for t in texts:
            solve = re.fullmatch(r"sin\(\((.+)\)°\)=cos\(\((.+)\)°\)", t)
            if solve:
                e1, e2 = b.read(solve.group(1), {"k": K}), b.read(solve.group(2), {"k": K})

                def right(v, e1=e1, e2=e2):
                    a1, a2 = e1.subs(K, v), e2.subs(K, v)
                    if not (0 < a1 < 90 and 0 < a2 < 90):
                        return False
                    return abs(sp.N(sp.sin(a1 * sp.pi / 180) - sp.cos(a2 * sp.pi / 180), 50)) < sp.Float(10) ** -40
                return b.check_mc(R, vals, right)
        given = next((m for t in texts if (m := re.fullmatch(r"(sin|cos|tan)\(A\)=(.+)", t))), None)
        asked = next((m for t in texts if (m := re.fullmatch(r"(sin|cos|tan)\(B\)", t))), None)
        if not given or not asked or "right angle" not in b.plain_text(R["stem"]):
            return [f"could not read the trig facts from {texts!r}"]
        A = {"sin": sp.asin, "cos": sp.acos, "tan": sp.atan}[given.group(1)](b.read(given.group(2)))
        B = sp.pi / 2 - A  # the other acute angle of a right triangle
        truth = sp.nsimplify(sp.simplify({"sin": sp.sin, "cos": sp.cos, "tan": sp.tan}[asked.group(1)](B)))
        return b.check_mc(R, vals, lambda x: b.same(x, truth))
