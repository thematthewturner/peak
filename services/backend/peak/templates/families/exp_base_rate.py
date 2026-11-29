"""Growth or decay rate from f(t) = a(b)^(kt) (Advanced Math, Nonlinear functions). Multiple choice.

Two costumes (spec: Gemini 4 Carbon; statement costume from the authoring bake-off):
  percent:   "By what percent does it {increase|decrease} every {month}?"  traps exponent_scaling, percent_from_base,
             requested_quantity (the multiplier itself)
  statement: "Which statement about f is true?" with a near 1  traps exponent_scaling, sign_slip, base_vs_coefficient
"""
from __future__ import annotations

import random
import re
from fractions import Fraction

import sympy as sp

from .. import base as b
from .skills import NONLINEAR_FUNCTIONS

T = sp.Symbol("t")
# (t unit, asked interval, intervals per t unit)
UNITS = [("years", "year", 1), ("years", "6 months", 2), ("years", "3 months", 4), ("years", "month", 12),
         ("days", "day", 1), ("days", "hour", 24)]
ROOT_BASES = ["0.64", "0.81", "1.21", "1.44", "1.69"]  # exponent 1/2
SQUARE_BASES = ["0.75", "0.8", "0.85", "0.9", "0.95", "1.05", "1.1", "1.15", "1.2", "1.25", "1.3", "1.4", "1.5"]
CUBE_BASES = ["0.8", "0.9", "1.1", "1.2"]
CONTEXTS = [
    ("the concentration, in milligrams per liter, of a compound in a solution", "the concentration"),
    ("the value, in dollars, of a collectible", "the value"),
    ("the area, in square meters, of an algae colony", "the area"),
    ("the number of bacteria in a sample", "the number of bacteria"),
    ("the mass, in kilograms, of a plankton culture", "the mass"),
]
# A coefficient near 1 (statement costume) only makes sense for a continuous quantity: never "1.25 bacteria".
CONTINUOUS = [0, 2, 4]


def pct(v: Fraction) -> str:
    return b.fmt_decimal(v) + "%"


class ExpBaseRate(b.Family):
    name = "exp_base_rate"
    skill_id = NONLINEAR_FUNCTIONS
    trap = "growth_vs_decay"
    desmos_ok = True
    format = "mc"
    cosmetic = ("context",)

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            if difficulty == "easy":
                t_unit, q_unit, u = UNITS[0] if rng.random() < 0.5 else UNITS[4]
                k, base = 2 * u, rng.choice(["1.1", "1.2", "1.3", "1.4", "1.5"])
                costume = "percent"
            elif difficulty == "medium":
                t_unit, q_unit, u = rng.choice(UNITS)
                k, base = 2 * u, rng.choice(SQUARE_BASES)
                if u == 1 and Fraction(base) > 1:
                    raise b.Reject  # that's the easy cell
                costume = rng.choice(["percent", "statement"])
            else:
                t_unit, q_unit, u = rng.choice([x for x in UNITS if x[2] > 1])
                if rng.random() < 0.6 and u % 2 == 0:
                    k, base = u // 2, rng.choice(ROOT_BASES)
                else:
                    k, base = 3 * u, rng.choice(CUBE_BASES)
                costume = rng.choice(["percent", "statement"])
            if k < 2:
                raise b.Reject  # never render "1t"
            P = {"base": base, "k": k, "t_unit": t_unit, "q_unit": q_unit, "u": u, "costume": costume,
                 "context": rng.choice(CONTINUOUS) if costume == "statement" else rng.randrange(len(CONTEXTS)),
                 "_level": difficulty, "_shuffle": rng.randrange(10**6)}
            if costume == "percent":
                P["a"] = rng.choice(range(250, 951, 50))
            else:  # a near 1, on the other side of 1 from the base, so the coefficient tells the wrong story
                lo_hi = ["1.15", "1.25", "1.35", "1.45"] if Fraction(base) < 1 else ["0.55", "0.65", "0.75", "0.85"]
                P["a"] = rng.choice(lo_hi)
            if len({c for c in self._choices(P)}) != 4:
                raise b.Reject
            return P
        return b.draw(rng, one)

    @staticmethod
    def _mult(P) -> Fraction:
        """The multiplier for one asked interval: base^(k/u), exact (the bases are chosen so roots are exact)."""
        r = sp.Rational(P["k"], P["u"])
        m = sp.Rational(P["base"]) ** r
        if not m.is_Rational:
            raise b.Reject
        return Fraction(int(m.p), int(m.q))

    def _choices(self, P) -> list[str]:
        m = self._mult(P)
        base = Fraction(P["base"])
        right = abs(m - 1) * 100
        if P["costume"] == "percent":
            return [pct(right), pct(abs(base - 1) * 100), pct(m * 100), pct(m)]
        a = Fraction(P["a"])
        grow = m > 1
        return [self._statement(P, grow, right), self._statement(P, grow, abs(base - 1) * 100),
                self._statement(P, not grow, right), self._statement(P, a > 1, abs(a - 1) * 100)]

    @staticmethod
    def _statement(P, grow: bool, amount: Fraction) -> str:
        return f"Every {P['q_unit']}, the value of f(t) {'increases' if grow else 'decreases'} by {pct(amount)}."

    def render(self, P: dict) -> dict:
        m = self._mult(P)
        grow = m > 1
        k, u, q = P["k"], P["u"], P["q_unit"]
        a_html = b.dec(P["a"])
        fx = b.math(b.mi("f"), b.paren(b.mi("t")), b.mo("="), a_html,
                    b.msup(b.paren(b.dec(P["base"])), b.mrow(b.mn(k), b.mi("t"))))
        long, short = CONTEXTS[P["context"]]
        unit_t = P["t_unit"]
        if P["costume"] == "percent":
            word = "increase" if grow else "decrease"
            stem = b.p(b.t("The function ") + fx + b.t(f" models {long} ") + b.math(b.mi("t"))
                       + b.t(f" {unit_t} after monitoring begins. By what percent does {short} {word} every {q}?"))
            texts = self._choices(P)
            traps = ["exponent_scaling", "percent_from_base", "requested_quantity"]
        else:
            stem = b.p(b.t("The function ") + fx + b.t(f" models {long} ") + b.math(b.mi("t"))
                       + b.t(f" {unit_t} after monitoring begins. Which statement about ") + b.math(b.mi("f"))
                       + b.t(" is true?"))
            texts = self._choices(P)
            traps = ["exponent_scaling", "sign_slip", "base_vs_coefficient"]
        # Percents go in ascending order, as on the SAT; statements are shuffled.
        val = (lambda s: Fraction(s[:-1])) if P["costume"] == "percent" else (lambda s: None)
        choices, letter, trap_map = b.assemble(random.Random(P["_shuffle"]), (b.t(texts[0]), val(texts[0])),
                                               [(b.t(texts[i + 1]), val(texts[i + 1]), traps[i]) for i in range(3)])
        frac = b.mfrac(b.mn(1), b.mn(u)) if u > 1 else b.mn(1)
        expo = sp.Rational(k, u)
        expo_html = b.num(expo)
        change = abs(m - 1) * 100
        algebra = [
            b.t(f"Ignore the {b.fmt_decimal(Fraction(P['a']))} out front; it's the starting amount, not the rate."),
            b.t(f"{'One ' + q if q[0].isalpha() else q.capitalize()} is ") + b.math(b.mi("t"), b.mo("="), frac)
            + b.t(f" {unit_t[:-1]}, so the exponent becomes ")
            + b.math(b.mn(k), b.mo("·"), frac, b.mo("="), expo_html) + b.t("."),
            b.t("Multiplier per " + q + ": ") + b.math(b.msup(b.paren(b.dec(P["base"])), expo_html), b.mo("="),
                                                         b.dec(m)) + b.t("."),
            b.t(f"{b.fmt_decimal(m)} is {'above' if grow else 'below'} 1 by {b.fmt_decimal(abs(m - 1))}, so it "
                f"{'increases' if grow else 'decreases'} by {pct(change)} every {q}."),
        ]
        desmos = [
            b.t("Type f(t) = the model on line 1 (Desmos uses x, so write it with x)."),
            b.t("On line 2 type f(1/" + str(u) + ")/f(0)" if u > 1 else "On line 2 type f(1)/f(0)")
            + b.t(f" to get the multiplier for one {q}: {b.fmt_decimal(m)}."),
            b.t(f"Above 1 is growth, below 1 is decay: {pct(change)} {'increase' if grow else 'decrease'}."),
        ]
        a_text = b.fmt_decimal(Fraction(P["a"]))
        why_coef = (f" The {a_text} out front is just the starting amount being dramatic; it can't tell you growth or decay."
                    if P["costume"] == "statement" else f" Ghost the {a_text}; it's just the starting amount.")
        span = f"One {q}" if q[0].isalpha() else q.capitalize()
        rationale = b.p(b.t(f"{span} is t = 1/{u} {unit_t[:-1]}," if u > 1 else f"{span} is t = 1,")
                        + b.t(f" so plug it into {k}t to get the multiplier {P['base']}^({b.sgn(expo)}) = {b.fmt_decimal(m)}. "
                              f"Keeping {b.fmt_decimal(m * 100)}% means {'gaining' if grow else 'losing'} {pct(change)}, "
                              f"so don't stop at the multiplier or read it straight as a percent.{why_coef}"))
        if P["costume"] == "statement":  # each path concludes with the statement it proved
            algebra.append(b.t("So: ") + choices[letter])
            desmos.append(b.t("So: ") + choices[letter])
        return {"stem": stem, "choices": choices, "format": "mc", "key": [letter], "distractor_traps": trap_map,
                "solutions": b.solutions(algebra, desmos, "algebra"), "rationale": rationale,
                "difficulty": P["_level"]}

    # ---- verify ---------------------------------------------------------------------------------
    INTERVALS = {("years", "year"): 1, ("years", "6 months"): sp.Rational(1, 2), ("years", "3 months"): sp.Rational(1, 4),
                 ("years", "month"): sp.Rational(1, 12), ("days", "day"): 1, ("days", "hour"): sp.Rational(1, 24)}

    def verify(self, P: dict, R: dict) -> list[str]:
        f = b.read(b.first_equation(R["stem"]).partition("=")[2], {"t": T})
        text = b.plain_text(R["stem"])
        t_unit = re.search(r"\bt (years|days) after", text).group(1)
        q_unit = None
        for (tu, qu) in self.INTERVALS:
            if tu == t_unit and re.search(rf"every {qu}\b", text):
                q_unit = qu
        if q_unit is None:  # statement costume: the interval is in the choices
            q_unit = re.search(r"Every ([a-z0-9 ]+?),", b.plain_text(next(iter(R["choices"].values())))).group(1)
        dt = self.INTERVALS[(t_unit, q_unit)]
        ratio = sp.nsimplify(sp.simplify(f.subs(T, T + dt) / f))
        if ratio.free_symbols or ratio == 1:
            return [f"not exponential in t: ratio {ratio}"]
        change = (ratio - 1) * 100  # signed percent per interval
        asked = re.search(r"by what percent does .+? (increase|decrease) every", text, re.I)
        if asked:
            if (asked.group(1) == "increase") != (change > 0):
                return [f"stem asks for an {asked.group(1)} but the model changes by {change}%"]

            def right(choice):
                return sp.Rational(re.fullmatch(r"(\d+(?:\.\d+)?)%", choice).group(1)) == abs(change)
        else:
            def right(choice):
                mm = re.fullmatch(rf"Every {re.escape(q_unit)}, the value of f\(t\) (increases|decreases) by (\d+(?:\.\d+)?)%\.",
                                  choice)
                return mm is not None and (1 if mm.group(1) == "increases" else -1) * sp.Rational(mm.group(2)) == change
        return b.check_mc(R, {L: b.plain_text(h) for L, h in R["choices"].items()}, right)
