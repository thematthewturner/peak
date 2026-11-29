"""Hidden powers: rewrite (B^(x+c) * sqrt(b)) / b^n in one base (Advanced Math, Equivalent expressions). Multiple choice.

Spec: Gemini 4 Carbon. One item, every hidden power: B = b^k (her 9 = 3^3 error), sqrt = 1/2, 1/b^n = b^(-n).
Traps: wrong_powers (B = b^w), sqrt_not_half (sqrt b = b^2), negative_exponent_slip (dividing adds n).
"""
from __future__ import annotations

import random

import sympy as sp

from .. import base as b
from .skills import EQUIVALENT_EXPRESSIONS

X = sp.Symbol("x")
# (prime base b, true power k, composite B, her wrong power w)
BASES = [(2, 3, 8, 4), (3, 2, 9, 3), (3, 3, 27, 2), (5, 2, 25, 3), (2, 2, 4, 3), (2, 4, 16, 3)]
CONTEXT = "A lab culture's mass, in milligrams, x hours after an experiment begins is modeled by the expression "


def exp_html(m: int, const: sp.Rational) -> str:
    """mx + const, with the constant as a built-up fraction when it isn't whole."""
    return b.poly([(m, b.mi("x")), (const, "")])


class HiddenPowers(b.Family):
    name = "hidden_powers"
    skill_id = EQUIVALENT_EXPRESSIONS
    trap = "wrong_powers"
    desmos_ok = True
    format = "mc"
    cosmetic = ("costume",)

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            base, k, B, w = rng.choice(BASES)
            c, n = rng.randint(1, 4), rng.randint(2, 6)
            level = ("easy" if k == 2 and k * c >= n else
                     "medium" if (k == 2 and k * c < n) or (k >= 3 and k * c == n) else "hard")
            if level != difficulty:
                raise b.Reject
            consts = [k * c + sp.Rational(1, 2) - n, w * c + sp.Rational(1, 2) - n, k * c + 2 - n,
                      k * c + sp.Rational(1, 2) + n]
            if 0 in consts:
                raise b.Reject  # keep every choice a clean "mx + p"
            costume = rng.choice(["plain", "function", "context"] if difficulty != "easy" else ["plain", "function"])
            return {"b": base, "k": k, "B": B, "w": w, "c": c, "n": n, "costume": costume, "_level": difficulty,
                    "_shuffle": rng.randrange(10**6)}
        return b.draw(rng, one, tries=2000)

    def render(self, P: dict) -> dict:
        base, k, B, w, c, n = P["b"], P["k"], P["B"], P["w"], P["c"], P["n"]
        half = sp.Rational(1, 2)
        expr = b.mfrac(b.mrow(b.msup(b.mn(B), b.mrow(b.mi("x"), b.mo("+"), b.mn(c))), b.msqrt(b.mn(base))),
                       b.msup(b.mn(base), b.mn(n)))
        if P["costume"] == "plain":
            stem = b.p(b.t("Which expression is equivalent to ") + b.math(expr) + b.t("?"))
        elif P["costume"] == "function":
            stem = (b.p(b.t("The function ") + b.math(b.mi("f")) + b.t(" is defined by ")
                        + b.math(b.mi("f"), b.paren(b.mi("x")), b.mo("="), expr) + b.t("."))
                    + b.p(b.t("Which expression also defines ") + b.math(b.mi("f"), b.paren(b.mi("x"))) + b.t("?")))
        else:
            stem = b.p(b.t(CONTEXT) + b.math(expr) + b.t(". Which expression is equivalent to this model?"))

        def choice(m, const):
            return b.math(b.msup(b.mn(base), b.mrow(exp_html(m, const))))
        key_c = k * c + half - n
        wrong = [(choice(w, w * c + half - n), None, "wrong_powers"),
                 (choice(k, k * c + 2 - n), None, "sqrt_not_half"),
                 (choice(k, k * c + half + n), None, "negative_exponent_slip")]
        choices, letter, traps = b.assemble(random.Random(P["_shuffle"]), (choice(k, key_c), None), wrong)
        bm = b.mn(base)
        algebra = [
            b.t("Rewrite everything in base " + str(base) + ": ") + b.math(b.mn(B), b.mo("="), b.msup(bm, b.mn(k)))
            + b.t(", ") + b.math(b.msqrt(bm), b.mo("="), b.msup(bm, b.mfrac(b.mn(1), b.mn(2))))
            + b.t(", and dividing by ") + b.math(b.msup(bm, b.mn(n))) + b.t(f" subtracts {n}."),
            b.t("Power of a power multiplies: ") + b.math(b.msup(b.paren(b.msup(bm, b.mn(k))), b.mrow(b.mi("x"), b.mo("+"), b.mn(c))),
                                                          b.mo("="), b.msup(bm, b.mrow(exp_html(k, k * c)))) + b.t("."),
            b.t("Same base, so add the exponents: ") + b.math(b.poly([(k, b.mi("x")), (k * c, "")]), b.mo("+"),
                                                               b.mfrac(b.mn(1), b.mn(2)), b.mo(b.MINUS), b.mn(n), b.mo("="),
                                                               exp_html(k, key_c)) + b.t("."),
        ]
        desmos = [
            b.t("Line 1: a = 1 (a number in place of x, so Desmos shows values instead of graphs)."),
            b.t("Line 2: type the original expression with a in place of x and note the value."),
            b.t("Lines 3 to 6: type each choice with a; the one that matches line 2 exactly is the answer."),
        ]
        rationale = b.p(b.t(f"Put everything in base {base} first. {B} is {base}^{k}, so don't let autopilot write {base}^{w}! "
                            f"Distribute to get {base}^({k}x + {k * c}). Also, √{base} is {base}^(1/2) in disguise (not {base}^2), "
                            f"and dividing by {base}^{n} subtracts {n}. Stack the powers: {k}x + {k * c} + 1/2 − {n} = "
                            f"{k}x {'+' if key_c > 0 else b.MINUS} {b.sgn(abs(key_c))}."))
        algebra.append(b.t("So the expression is ") + choices[letter] + b.t("."))  # the answer each path reached
        desmos.append(b.t("The only choice that matches line 2 is ") + choices[letter] + b.t("."))
        return {"stem": stem, "choices": choices, "format": "mc", "key": [letter], "distractor_traps": traps,
                "solutions": b.solutions(algebra, desmos, "algebra"), "rationale": rationale, "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        texts = b.math_texts(R["stem"])
        src = next(t for t in texts if "sqrt" in t)
        src = src.partition("=")[2] if "=" in src else src
        target = b.read(src, {"x": X})
        points = (0, 1, sp.Rational(1, 2), -1, sp.Rational(7, 3))
        vals = b.choice_values(R, {"x": X})
        return b.check_mc(R, vals, lambda v: b.same(v, target, points=points, var=X))
