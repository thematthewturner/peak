"""The constant that makes a linear system have no solution, or infinitely many (Algebra, Systems of two linear
equations). Numeric entry.

Spec: Gemini 4 Carbon (no-solution variant, three costumes); the infinitely-many variant is added for the brief.
Algebra (scale the coefficients) is the faster path: parallel lines have no point to tap in Desmos.
Traps: inverted_ratio, copy_coefficient, sign_slip.
"""
from __future__ import annotations

import random

import sympy as sp

from .. import base as b
from .skills import LINEAR_SYSTEMS

X, Y = sp.Symbol("x"), sp.Symbol("y")
PARAMS = {"k": sp.Symbol("k"), "c": sp.Symbol("c")}


def eq_html(terms: list, rhs) -> str:
    return b.math(b.poly(terms), b.mo("="), b.num(rhs) if not isinstance(rhs, str) else rhs)


class LinearSystemConstant(b.Family):
    name = "linear_system_constant"
    skill_id = LINEAR_SYSTEMS
    trap = "desmos_vs_algebra"
    desmos_ok = True
    format = "numeric"
    cosmetic = ("costume",)

    def fingerprint(self, params: dict) -> str:
        """Only what the question shows: the infinitely-many variant writes c in place of c2, so c2 can't make
        two identical systems count as different (fresh) questions."""
        if params.get("mode") == "many":
            params = {k: v for k, v in params.items() if k != "c2"}
        return super().fingerprint(params)

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        def one(rng):
            a1, b1, c1 = rng.randint(2, 9), rng.randint(2, 9), rng.randint(2, 15)
            a2, c2 = rng.choice([v for v in range(-15, 16) if abs(v) >= 2]), rng.randint(2, 25)
            if abs(a2) == a1 or a1 * c2 == a2 * c1:
                raise b.Reject
            mode = "none"
            if difficulty == "easy":
                if not (a2 > 0 and a2 % a1 == 0):
                    raise b.Reject
                costume = "stacked"
            elif difficulty == "medium":
                if not ((a2 < 0 and a2 % a1 == 0) or (a2 > 0 and a1 % a2 == 0)):
                    raise b.Reject
                costume, mode = rng.choice(["stacked", "inline"]), rng.choice(["none", "many"])
            else:
                if a2 % a1 == 0 or a1 % abs(a2) == 0:
                    raise b.Reject
                costume, mode = rng.choice(["inline", "lines"]), rng.choice(["none", "none", "many"])
            if mode == "many" and (b1 * a2) % a1:
                raise b.Reject  # the second equation's y-coefficient must be a whole number
            P = {"a1": a1, "b1": b1, "c1": c1, "a2": a2, "c2": c2, "mode": mode, "costume": costume, "_level": difficulty}
            if not b.fits_entry(self._key(P)) or len(self._traps(P)) < 3:
                raise b.Reject
            return P
        return b.draw(rng, one, tries=6000)

    @staticmethod
    def _ratio(P) -> sp.Rational:
        return sp.Rational(P["a2"], P["a1"])

    def _key(self, P) -> sp.Rational:
        r = self._ratio(P)
        return -P["b1"] * r if P["mode"] == "none" else P["c1"] * r

    def _traps(self, P) -> dict[str, str]:
        r = self._ratio(P)
        base = -P["b1"] if P["mode"] == "none" else P["c1"]
        cands = [("inverted_ratio", base / r), ("copy_coefficient", sp.Integer(base)), ("sign_slip", -base * r)]
        out, seen = {}, {self._key(P)}
        for trap, v in cands:
            v = sp.Rational(v)
            if v in seen or not b.fits_entry(v):
                continue
            seen.add(v)
            out[b.entry_forms(v)[0]] = trap
        return out

    def render(self, P: dict) -> dict:
        a1, b1, c1, a2, c2, mode = P["a1"], P["b1"], P["c1"], P["a2"], P["c2"], P["mode"]
        r, key = self._ratio(P), self._key(P)
        name = "k" if mode == "none" else "c"
        x, y = b.mi("x"), b.mi("y")
        eq1 = eq_html([(a1, x), (-b1, y)], c1)
        if mode == "none":
            eq2 = eq_html([(a2, x), (1, b.mi("k") + y)], c2)
        else:
            eq2 = eq_html([(a2, x), (-b1 * r, y)], b.mi("c"))
        outcome = "no solution" if mode == "none" else "infinitely many solutions"
        if P["costume"] == "stacked":
            stem = (b.p(eq1) + b.p(eq2)
                    + b.p(b.t("In the given system of equations, ") + b.math(b.mi(name))
                          + b.t(f" is a constant. If the system has {outcome}, what is the value of ") + b.math(b.mi(name)) + b.t("?")))
        elif P["costume"] == "inline":
            stem = b.p(b.t("For what value of the constant ") + b.math(b.mi(name)) + b.t(" does the system of linear equations ")
                       + eq2 + b.t(" and ") + eq1 + b.t(f" have {outcome}?"))
        else:  # unaligned: terms out of order and the equation flipped
            l1 = b.math(b.poly([(-b1, y), (a1, x)]), b.mo("="), b.num(c1))
            if mode == "none":
                l2 = b.math(b.num(c2), b.mo("="), b.poly([(a2, x), (1, b.mi("k") + y)]))
            else:
                l2 = b.math(b.mi("c"), b.mo("="), b.poly([(a2, x), (-b1 * r, y)]))
            stem = b.p(b.t("In the xy-plane, the lines ") + l1 + b.t(" and ") + l2 + b.t(", where ") + b.math(b.mi(name))
                       + b.t(f" is a constant, represent a system of equations that has {outcome}. What is the value of ")
                       + b.math(b.mi(name)) + b.t("?"))
        if mode == "none":
            algebra = [
                b.t("No solution means parallel lines: the left sides are multiples of each other, the right sides aren't."),
                b.t(f"To turn {a1}x into {b.sgn(a2)}x, multiply by ") + b.math(b.num(r)) + b.t("."),
                b.t(f"Do the same to {b.MINUS}{b1}y: ") + b.math(b.mi("k"), b.mo("="), b.paren(b.num(-b1)), b.paren(b.num(r)), b.mo("="), b.num(key))
                + b.t("."),
                b.t(f"Check the constants: {c1} · {b.sgn(r)} = {b.sgn(c1 * r)} ≠ {c2}, so the lines never touch."),
            ]
        else:
            algebra = [
                b.t("Infinitely many solutions means it's the same line twice: everything is the same multiple."),
                b.t(f"To turn {a1}x into {b.sgn(a2)}x, multiply by ") + b.math(b.num(r)) + b.t("; the y-terms match that too."),
                b.t("So the constant scales the same way: ") + b.math(b.mi("c"), b.mo("="), b.paren(b.num(c1)), b.paren(b.num(r)), b.mo("="), b.num(key))
                + b.t("."),
            ]
        desmos = [
            b.t(f"Type both equations, with {name} as a slider."),
            b.t("Drag until the lines " + ("are parallel (they never meet)." if mode == "none" else "land on top of each other.")),
            b.t(f"A slider rarely stops exactly on {b.sgn(key)}, so you'd still check it by scaling the coefficients."),
        ]
        if mode == "none":
            why = (f"No solution means parallel lines: same slope, different intercepts, zero drama. To turn {a1}x into {b.sgn(a2)}x, "
                   f"multiply by {b.sgn(r)}. Multiply {b.MINUS}{b1}y by that same {b.sgn(r)} (guard every minus sign with your life, "
                   f"and don't flip the ratio) to get k = {b.sgn(key)}. Since {c1}({b.sgn(r)}) ≠ {c2}, they never touch.")
        else:
            why = (f"Infinitely many solutions means the same line wearing a disguise. To turn {a1}x into {b.sgn(a2)}x, multiply by "
                   f"{b.sgn(r)}, and the constant has to scale the same way: c = {c1}({b.sgn(r)}) = {b.sgn(key)}. Don't flip the ratio, "
                   f"and don't just copy the {c1}.")
        algebra.append(b.t(f"So {name} = {b.sgn(key)}."))  # each path concludes with the answer it reached
        desmos.append(b.t(f"Scaling the coefficients confirms {name} = {b.sgn(key)}."))
        return {"stem": stem, "choices": None, "format": "numeric", "key": b.entry_forms(key),
                "distractor_traps": self._traps(P), "solutions": b.solutions(algebra, desmos, "algebra"),
                "rationale": b.p(b.t(why)), "difficulty": P["_level"]}

    def verify(self, P: dict, R: dict) -> list[str]:
        """Parse both equations, then find every parameter value giving the stated outcome (must be exactly one)."""
        text = b.plain_text(R["stem"])
        name = "k" if " k is a constant" in text or "constant k " in text else "c"
        p = PARAMS[name]
        sym = {"x": X, "y": Y, name: p}
        eqs = []
        for m in b.math_texts(R["stem"]):
            if "=" in m and ("x" in m or "y" in m):
                lhs, rhs = b.read_equation(m, sym)
                eqs.append(sp.expand(lhs - rhs))
        if len(eqs) != 2:
            return [f"expected two equations, read {len(eqs)}"]
        A = sp.Matrix([[e.coeff(X), e.coeff(Y)] for e in eqs])
        rhs = sp.Matrix([-(e - e.coeff(X) * X - e.coeff(Y) * Y) for e in eqs])
        det = sp.simplify(A.det())

        def outcome(val):
            sols = sp.linsolve([e.subs(p, val) for e in eqs], X, Y)
            if sols == sp.S.EmptySet:
                return "none"
            sol = next(iter(sols))
            return "many" if any(s.free_symbols for s in sol) else "one"
        if det == 0:  # the parameter is only in a constant: the lines are parallel for every value
            minor = sp.Matrix.hstack(A[:, 0], rhs).det()
            cands = [v for v in sp.solve(minor, p)] if minor.has(p) else []
        else:
            cands = sp.solve(det, p)
        want = "none" if "no solution" in text else "many" if "infinitely many" in text else None
        if want is None:
            return ["stem states neither no solution nor infinitely many"]
        hits = [v for v in cands if outcome(v) == want]
        if det == 0 and want == "none":
            return ["every parameter value but one gives no solution: not a single answer"]
        if len(hits) != 1:
            return [f"{len(hits)} values give {want}: {hits}"]
        return b.check_numeric(R, hits[0])
