"""Radical equation with an extraneous root (Advanced Math, Nonlinear equations). Multiple choice.

Spec: Gemini 4 Carbon. sqrt(ax + c) = x - b squares to x^2 - (2b + a)x + (b^2 - c) = 0; the root below b makes
x - b negative, so it fails the plug-back. Her #1 habit is skipping that check.
Traps: skips_plug_back ({both}), kept_extraneous ({the wrong one}), no_solution_panic (empty set).
"""
from __future__ import annotations

import math
import random

import sympy as sp

from .. import base as b
from .skills import NONLINEAR_EQUATIONS

X = sp.Symbol("x")
EMPTY = "∅"


def set_html(vals: list[int]) -> str:
    if not vals:
        return b.math(b.mi(EMPTY))
    inner: list[str] = []
    for i, v in enumerate(vals):
        if i:
            inner.append(b.mo(","))
        inner.append(b.num(v))
    return b.math(b.mo("{"), *inner, b.mo("}"))


def read_set(html: str) -> set:
    text = "".join(b.math_texts(html)).strip()
    if text == EMPTY:
        return set()
    v = b.read(text)
    return set(v) if isinstance(v, (tuple, sp.Tuple)) else {v}


class RadicalExtraneous(b.Family):
    name = "radical_extraneous"
    skill_id = NONLINEAR_EQUATIONS
    trap = "skips_plug_back"
    desmos_ok = True
    format = "mc"
    cosmetic = ("costume",)

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            a, bb = rng.choice([1, 2, 3, 4, 5, 6]), rng.randint(2, 12)
            c = rng.choice([v for v in range(-20, 61) if v])
            disc = a * a + 4 * a * bb + 4 * c
            if disc <= 0:
                raise b.Reject
            s = math.isqrt(disc)
            if s * s != disc or (2 * bb + a + s) % 2 or c == bb * bb:
                raise b.Reject
            r_ext, r_ok = (2 * bb + a - s) // 2, (2 * bb + a + s) // 2
            if not (r_ext < bb < r_ok) or a * r_ext + c <= 0 or r_ext == 0:
                raise b.Reject
            if difficulty == "easy":
                if not (c > bb * bb and bb <= 4):
                    raise b.Reject
                costume = "isolated"
            elif difficulty == "medium":
                if not (c < bb * bb and a in (1, 2, 3) and bb <= 7):
                    raise b.Reject
                costume = rng.choice(["isolated", "shifted"])
            else:
                if not (c < bb * bb and (a in (4, 5, 6) or bb >= 8)):
                    raise b.Reject
                costume = rng.choice(["shifted", "functions"])
            return {"a": a, "b": bb, "c": c, "costume": costume, "_level": difficulty, "_shuffle": rng.randrange(10**6)}
        return b.draw(rng, one, tries=6000)

    @staticmethod
    def _roots(P) -> tuple[int, int]:
        a, bb, c = P["a"], P["b"], P["c"]
        s = math.isqrt(a * a + 4 * a * bb + 4 * c)
        return (2 * bb + a - s) // 2, (2 * bb + a + s) // 2

    def render(self, P: dict) -> dict:
        a, bb, c = P["a"], P["b"], P["c"]
        r_ext, r_ok = self._roots(P)
        rad = b.msqrt(b.poly([(a, b.mi("x")), (c, "")]))
        lin = b.mrow(b.mi("x"), b.mo(b.MINUS), b.mn(bb))
        ask = b.t("What is the solution set of the given equation?")
        if P["costume"] == "isolated":
            stem = b.p(b.math(rad, b.mo("="), lin)) + b.p(ask)
        elif P["costume"] == "shifted":
            stem = b.p(b.math(rad, b.mo("+"), b.mn(bb), b.mo("="), b.mi("x"))) + b.p(ask)
        else:
            stem = b.p(b.t("The functions ") + b.math(b.mi("f")) + b.t(" and ") + b.math(b.mi("g")) + b.t(" are defined by ")
                       + b.math(b.mi("f"), b.paren(b.mi("x")), b.mo("="), rad) + b.t(" and ")
                       + b.math(b.mi("g"), b.paren(b.mi("x")), b.mo("="), lin) + b.t(". What is the solution set of the equation ")
                       + b.math(b.mi("f"), b.paren(b.mi("x")), b.mo("="), b.mi("g"), b.paren(b.mi("x"))) + b.t("?"))
        wrong = [(set_html([r_ext, r_ok]), None, "skips_plug_back"), (set_html([r_ext]), None, "kept_extraneous"),
                 (set_html([]), None, "no_solution_panic")]
        choices, letter, traps = b.assemble(random.Random(P["_shuffle"]), (set_html([r_ok]), None), wrong)
        quad = b.poly([(1, b.x_pow("x", 2)), (-(2 * bb + a), b.x_pow("x", 1)), (bb * bb - c, "")])
        algebra = [
            b.t("Isolate the radical: ") + b.math(rad, b.mo("="), lin) + b.t(f". The right side can't be negative, so x ≥ {bb}."),
            b.t("Square both sides and collect: ") + b.math(quad, b.mo("="), b.mn(0)) + b.t(f", so x = {b.sgn(r_ext)} or x = {r_ok}."),
            b.t(f"Plug back in: x = {b.sgn(r_ext)} gives √{a * r_ext + c} = {b.sgn(r_ext - bb)}, which is impossible. "
                f"x = {r_ok} gives √{a * r_ok + c} = {r_ok - bb}. Keep {{{r_ok}}}."),
        ]
        desmos = [
            b.t("Type ") + b.math(b.mi("y"), b.mo("="), rad) + b.t(" and ") + b.math(b.mi("y"), b.mo("="), lin) + b.t(" on two lines."),
            b.t("Zoom out once if you need to, then tap the single intersection point."),
            b.t(f"Read its x-coordinate ({r_ok}), not y. The square-root graph never dips below the axis, so the fake root never shows up."),
        ]
        inside = f"{a if a != 1 else ''}x {'+' if c > 0 else b.MINUS} {abs(c)}"
        moved = f"Subtract {bb}: √({inside}) = x − {bb}, and squaring" if P["costume"] == "shifted" else "Squaring"
        rationale = b.p(b.t(f"{moved} gives x = {b.sgn(r_ext)} or {r_ok}. Hands off {{{b.sgn(r_ext)}, {r_ok}}}! Plugging in "
                            f"{b.sgn(r_ext)} gives √{a * r_ext + c} = {b.sgn(r_ext - bb)}, and square roots don't spit out negatives, "
                            f"so {b.sgn(r_ext)} is an imposter. Keep {{{r_ok}}}, or graph both sides in Desmos for the one real meeting point."))
        desmos.append(b.t("So the solution set is ") + choices[letter] + b.t("."))  # the answer the graph reached
        return {"stem": stem, "choices": choices, "format": "mc", "key": [letter], "distractor_traps": traps,
                "solutions": b.solutions(algebra, desmos, "desmos"), "rationale": rationale, "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        sym = {"x": X}
        defs = {}
        for m in b.math_texts(R["stem"]):
            lhs, eq, rhs = m.partition("=")
            if eq and lhs.strip() in ("f(x)", "g(x)") and rhs.strip() not in ("g(x)", "f(x)"):
                defs[lhs.strip()] = b.read(rhs, sym)
        expr = defs["f(x)"] - defs["g(x)"] if len(defs) == 2 else b.stem_equation(R["stem"], sym)
        truth = sp.solveset(sp.Eq(expr, 0), X, domain=sp.S.Reals)
        if not isinstance(truth, sp.FiniteSet):
            return [f"solution set is not finite: {truth}"]
        truth = set(truth)
        return b.check_mc(R, {L: read_set(h) for L, h in R["choices"].items()}, lambda s: s == truth)
