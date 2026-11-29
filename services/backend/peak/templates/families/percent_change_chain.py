"""Successive percent changes; percent OF vs percent CHANGE (Problem-Solving and Data Analysis, Percentages). Numeric entry.

Spec authored by Claude Opus 5.5 in the Carbon spec shape (the Antigravity quota ran out before this family's call).
Traps: add_percents (25 - 20 = 5), percent_of_vs_change (96 vs 4), sign_slip (a negative entry, or the mirror value),
wrong_base (reverse problem: undoes each change on the wrong amount).
"""
from __future__ import annotations

import random
import re
from fractions import Fraction

import sympy as sp

from .. import base as b
from .skills import PERCENTAGES

THINGS = [("price", "a jacket"), ("price", "a pair of headphones"), ("price", "a concert ticket"), ("price", "a bike")]


def F(v) -> Fraction:
    return Fraction(v)


class PercentChangeChain(b.Family):
    name = "percent_change_chain"
    skill_id = PERCENTAGES
    trap = "requested_quantity"
    desmos_ok = True
    format = "numeric"
    cosmetic = ("thing",)

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            if difficulty == "easy":
                p, q = rng.choice(range(10, 60, 10)), rng.choice(range(10, 60, 10))
                ask = rng.choice(["dollars", "of"])
            elif difficulty == "medium":
                p, q = rng.choice(range(5, 55, 5)), rng.choice(range(5, 55, 5))
                ask = rng.choice(["of", "change"])
            else:
                p, q = rng.choice([12, 15, 18, 24, 25, 35, 40, 60]), rng.choice([10, 12, 15, 20, 25, 30, 40])
                ask = rng.choice(["change", "original"])
            order = rng.choice(["up_down", "down_up"]) if difficulty != "easy" else "up_down"
            price = rng.choice(range(20, 201, 20)) if ask in ("dollars", "original") else None
            P = {"p": p, "q": q, "ask": ask, "order": order, "price": price, "thing": rng.randrange(len(THINGS)),
                 "_level": difficulty}
            m = self._mult(P)
            if m == 1 or p == q:
                raise b.Reject
            key = self._key(P)
            if not b.fits_entry(key) or key <= 0 or len(self._traps(P)) < 2:
                raise b.Reject
            if "/" in b.entry_forms(key, prefer_decimal=True)[0]:
                raise b.Reject  # a percent or a price must be enterable as a decimal (never 513/4 for 128.25%)
            return P
        return b.draw(rng, one, tries=4000)

    @staticmethod
    def _mult(P) -> Fraction:
        return (1 + F(P["p"]) / 100) * (1 - F(P["q"]) / 100)

    def _key(self, P) -> Fraction:
        m = self._mult(P)
        if P["ask"] == "of":
            return m * 100
        if P["ask"] == "change":
            return abs(m - 1) * 100
        if P["ask"] == "dollars":
            return P["price"] * m
        return F(P["price"])  # original: the stem gives the final price, she finds this

    def _final(self, P) -> Fraction:
        return P["price"] * self._mult(P)

    def _traps(self, P) -> dict[str, str]:
        m, p, q = self._mult(P), F(P["p"]), F(P["q"])
        added = 1 + (p - q) / 100  # percents added as if they were one change
        if P["ask"] == "of":
            cands = [("add_percents", added * 100), ("percent_of_vs_change", abs(m - 1) * 100), ("sign_slip", 200 - m * 100)]
        elif P["ask"] == "change":
            cands = [("add_percents", abs(p - q)), ("percent_of_vs_change", m * 100), ("sign_slip", -abs(m - 1) * 100)]
        elif P["ask"] == "dollars":
            cands = [("add_percents", P["price"] * added), ("percent_of_vs_change", abs(P["price"] * (m - 1))),
                     ("sign_slip", P["price"] * (1 - p / 100) * (1 + q / 100))]
        else:
            final = self._final(P)
            cands = [("add_percents", final / added), ("wrong_base", final * (1 - p / 100) * (1 + q / 100)),
                     ("wrong_operation", final * m)]
        out, seen = {}, {self._key(P)}
        for trap, v in cands:
            v = sp.Rational(v.numerator, v.denominator) if isinstance(v, Fraction) else sp.Rational(v)
            if v in seen or not b.fits_entry(v):
                continue
            seen.add(v)
            out[b.entry_forms(v, prefer_decimal=True)[0]] = trap
        return out

    def _changes(self, P) -> list[tuple[str, int]]:
        up, down = ("increased", P["p"]), ("decreased", P["q"])
        return [up, down] if P["order"] == "up_down" else [down, up]

    def render(self, P: dict) -> dict:
        p, q, ask = P["p"], P["q"], P["ask"]
        m, key = self._mult(P), self._key(P)
        noun, thing = THINGS[P["thing"]]
        (w1, v1), (w2, v2) = self._changes(P)
        x = b.math(b.mi("x"))
        if ask == "dollars":
            stem = b.p(b.t(f"The original {noun} of {thing} was ${P['price']}. The {noun} was {w1} by {v1}%, and then the new "
                           f"{noun} was {w2} by {v2}%. What was the final {noun}, in dollars?"))
        elif ask == "original":
            fin = self._final(P)
            stem = b.p(b.t(f"The {noun} of {thing} was {w1} by {v1}%, and then the new {noun} was {w2} by {v2}%. "
                           f"The final {noun} was ${b.fmt_decimal(fin)}. What was the original {noun}, in dollars?"))
        elif ask == "of":
            stem = b.p(b.t(f"The {noun} of {thing} was {w1} by {v1}%, and then the new {noun} was {w2} by {v2}%. "
                           f"The final {noun} is what percent of the original {noun}?"))
        else:
            rel = "less" if m < 1 else "greater"
            stem = b.p(b.t(f"The {noun} of {thing} was {w1} by {v1}%, and then the new {noun} was {w2} by {v2}%. The final {noun} was ")
                       + x + b.t(f"% {rel} than the original {noun}. What is the value of ") + x + b.t("?"))
        f1 = 1 + F(v1) / 100 * (1 if w1 == "increased" else -1)
        f2 = 1 + F(v2) / 100 * (1 if w2 == "increased" else -1)
        mult_html = b.math(b.dec(f1), b.mo("×"), b.dec(f2), b.mo("="), b.dec(m))
        algebra = [b.t(f"Each change is a multiplier: {w1} by {v1}% is ×{b.fmt_decimal(f1)}, {w2} by {v2}% is "
                       f"×{b.fmt_decimal(f2)}."),
                   b.t("Stack them by multiplying, never by adding the percents: ") + mult_html + b.t(".")]
        if ask == "of":
            algebra.append(b.t(f"So the final is {b.fmt_decimal(m * 100)}% of the original."))
        elif ask == "change":
            algebra.append(b.t(f"{b.fmt_decimal(m)} is {'below' if m < 1 else 'above'} 1 by {b.fmt_decimal(abs(m - 1))}, so "
                               f"x = {b.fmt_decimal(key)}. It asks for the change, not the {b.fmt_decimal(m * 100)}%."))
        elif ask == "dollars":
            algebra.append(b.t(f"Final price: {P['price']} × {b.fmt_decimal(m)} = {b.fmt_decimal(key)} dollars."))
        else:
            algebra.append(b.t(f"Undo it by dividing: {b.fmt_decimal(self._final(P))} ÷ {b.fmt_decimal(m)} = "
                               f"{b.fmt_decimal(key)} dollars."))
        fin = b.fmt_decimal(self._final(P)) if ask == "original" else ""
        mults = f"{b.fmt_decimal(f1)}*{b.fmt_decimal(f2)}"
        calc = {"of": f"100*{mults}", "change": f"100*({mults} - 1)", "dollars": f"{P['price']}*{mults}",
                "original": f"{fin}/({mults})"}[ask]
        shown = (m - 1) * 100 if ask == "change" else key
        desmos = [b.t("Use Desmos as a calculator, with the multipliers instead of the percents:"),
                  b.t(calc),
                  b.t(f"It shows {b.MINUS if shown < 0 else ''}{b.fmt_decimal(abs(shown))}"
                      + (f"; the question already says {'less' if m < 1 else 'greater'}, so enter {b.fmt_decimal(key)}"
                         " with no minus sign." if ask == "change" else "."))]
        faster = "algebra" if (p % 10 == 0 and q % 10 == 0) else "desmos"
        why_end = {"of": f"so the final is {b.fmt_decimal(m * 100)}% of the original",
                   "change": f"so it's {b.fmt_decimal(key)}% {'less' if m < 1 else 'more'}, not {abs(p - q)}%",
                   "dollars": f"so it ends at ${b.fmt_decimal(key)}",
                   "original": f"so divide ${fin} by {b.fmt_decimal(m)} "
                               f"to get back to ${b.fmt_decimal(key)}"}[ask]
        rationale = b.p(b.t(f"Percents don't add when they stack: the second one takes a bite out of a different-size pie. "
                            f"Turn each into a multiplier and multiply: {b.fmt_decimal(f1)} × {b.fmt_decimal(f2)} = "
                            f"{b.fmt_decimal(m)}, {why_end}."))
        return {"stem": stem, "choices": None, "format": "numeric", "key": b.entry_forms(sp.Rational(key.numerator, key.denominator), prefer_decimal=True),
                "distractor_traps": self._traps(P), "solutions": b.solutions(algebra, desmos, faster), "rationale": rationale,
                "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        """Read the changes and the question from the rendered text and compute the answer from scratch."""
        text = b.plain_text(R["stem"])
        steps = re.findall(r"was (increased|decreased) by (\d+(?:\.\d+)?)%", text)
        if len(steps) != 2:
            return [f"expected two percent changes, read {steps}"]
        m = sp.Integer(1)
        for word, v in steps:
            m *= 1 + sp.Rational(v) / 100 * (1 if word == "increased" else -1)
        if "what percent of the original" in text:
            truth = m * 100
        elif re.search(r"% (less|greater) than the original", text):
            rel = re.search(r"% (less|greater) than the original", text).group(1)
            if (rel == "less") != (m < 1):
                return [f"stem says {rel} but the multiplier is {m}"]
            truth = abs(m - 1) * 100
        elif "What was the final" in text:
            truth = sp.Rational(re.search(r"was \$(\d+(?:\.\d+)?)\.", text).group(1)) * m
        elif "What was the original" in text:
            truth = sp.Rational(re.search(r"final \w+ was \$(\d+(?:\.\d+)?)\.", text).group(1)) / m
        else:
            return ["unrecognized question"]
        return b.check_numeric(R, truth)
