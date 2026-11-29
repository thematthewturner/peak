"""The template-family contract (docs/V2.md "W3 contract") and the helpers every family shares.

A family samples parameters from a seeded RNG, renders an item shaped exactly like an imported official one (sanitized
HTML with MathML, A-D choices or numeric entry), and verifies it independently: the verifier reads the rendered
HTML back (MathML -> text -> SymPy) and solves the problem itself, so a bug in `render` can't vouch for itself.
"""
from __future__ import annotations

import random
import re
from fractions import Fraction
from html import escape
from typing import ClassVar

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    rationalize,
    standard_transformations,
)

from .. import mathtext
from ..entry import validate_entry
from ..sanitize import sanitize_html

LEVELS = ("easy", "medium", "hard")
LETTERS = ("A", "B", "C", "D")
MINUS = "−"


# ---- the contract ----------------------------------------------------------------------------
class Family:
    """One parameterized item family. Subclasses set the class attributes and implement sample/render/verify.

    render(params) returns {stem, choices, format, key, distractor_traps, solutions, rationale, difficulty}:
      key: ["B"] for multiple choice, or every accepted numeric entry (canonical first), e.g. ["7/3", "2.333"]
      distractor_traps: {"A": "sign_slip", ...} for MC, or {"<wrong entry>": "<trap>"} for numeric entry
      solutions: [{"path": "algebra"|"desmos", "steps": [html, ...], "faster": bool}, ...]
    verify(params, rendered) returns the problems it found; an empty list means the key is proven.
    """

    name: ClassVar[str]
    skill_id: ClassVar[str]
    trap: ClassVar[str]  # the main trap this family trains (a taxonomy micro-skill or trap name)
    desmos_ok: ClassVar[bool]
    format: ClassVar[str]  # "mc" | "numeric"
    levels: ClassVar[tuple[str, ...]] = LEVELS
    cosmetic: ClassVar[tuple[str, ...]] = ()  # params that only change the wording, not the math

    def difficulty_for(self, seed: int) -> str:
        """Difficulty is a function of the seed, so a supplier can go straight to the seeds it needs."""
        return self.levels[seed % len(self.levels)]

    def seeds_for(self, difficulty: str, start: int = 0):
        """Seeds >= start whose instances have this difficulty, in order."""
        if difficulty not in self.levels:
            return
        step = len(self.levels)
        s = start + (self.levels.index(difficulty) - start) % step
        while True:
            yield s
            s += step

    def sample(self, rng: random.Random, difficulty: str) -> dict:
        raise NotImplementedError

    def render(self, params: dict) -> dict:
        raise NotImplementedError

    def verify(self, params: dict, rendered: dict) -> list[str]:
        raise NotImplementedError

    def fingerprint(self, params: dict) -> str:
        """Instances with the same fingerprint are the same question; a supplier never serves both."""
        return repr(sorted((k, v) for k, v in params.items() if not k.startswith("_") and k not in self.cosmetic))


class Reject(Exception):
    """sample() raises this to redraw (rejection sampling keeps constraints readable)."""


def draw(rng: random.Random, fn, tries: int = 400):
    """Call fn(rng) until it doesn't raise Reject."""
    for _ in range(tries):
        try:
            return fn(rng)
        except Reject:
            continue
    raise RuntimeError("could not satisfy the family constraints")


# ---- MathML builders (the allowlisted subset the sanitizer keeps) -----------------------------
def mi(s: str) -> str:
    return f"<mi>{escape(s)}</mi>"


def mo(s: str) -> str:
    return f"<mo>{escape(s)}</mo>"


def mn(v) -> str:
    return f"<mn>{escape(str(v))}</mn>"


def mrow(*parts: str) -> str:
    return "<mrow>" + "".join(parts) + "</mrow>"


def msup(base: str, exp: str) -> str:
    return f"<msup>{base}{exp}</msup>"


def mfrac(num: str, den: str) -> str:
    return f"<mfrac>{num}{den}</mfrac>"


def msqrt(*inner: str) -> str:
    return "<msqrt>" + "".join(inner) + "</msqrt>"


def mroot(inner: str, index: str) -> str:
    return f"<mroot>{inner}{index}</mroot>"


def math(*parts: str) -> str:
    return "<math>" + "".join(parts) + "</math>"


def paren(*inner: str) -> str:
    """A parenthesized group as ONE node, so it can be a msup base (msup takes exactly two children)."""
    return mrow(mo("("), *inner, mo(")"))


def num(v, *, signed: bool = True) -> str:
    """A rational number: integer, or a built-up fraction; negative gets a leading minus operator."""
    q = sp.Rational(v)
    neg = q < 0
    q = abs(q)
    body = mn(q.p) if q.q == 1 else mfrac(mn(q.p), mn(q.q))
    # A negative is ONE node, so it can sit inside mfrac/msup (which take exactly two children).
    return mrow(mo(MINUS), body) if neg and signed else body


def dec(v) -> str:
    """A terminating decimal as written (1.07, 0.9, 25)."""
    return mn(fmt_decimal(v))


def fmt_decimal(v) -> str:
    q = Fraction(str(v)) if not isinstance(v, Fraction) else v
    if q.denominator == 1:
        return str(q.numerator)
    s = f"{float(q):.10f}".rstrip("0").rstrip(".")
    if Fraction(s) != q:
        raise ValueError(f"{v} is not a short terminating decimal")
    return s


def poly(terms: list[tuple[object, str]], *, lead_sign: bool = True) -> str:
    """Terms [(coef, var_mathml)] -> 'ax^2 - bx + c' with proper signs; var '' means a constant.
    Zero terms are dropped; coefficient 1/-1 is hidden before a variable."""
    out: list[str] = []
    for coef, var in terms:
        c = sp.Rational(coef)
        if c == 0:
            continue
        neg = c < 0
        a = abs(c)
        mag = "" if (a == 1 and var) else (mn(a.p) if a.q == 1 else mfrac(mn(a.p), mn(a.q)))
        if not out:
            sign = mo(MINUS) if neg and lead_sign else ""
        else:
            sign = mo(MINUS if neg else "+")
        out.append(sign + mag + var)
    return "".join(out) or mn(0)


def sgn(v) -> str:
    """A rational as prose text with a true minus sign: -7/3 -> '−7/3'."""
    q = sp.Rational(v)
    s = str(abs(q.p)) if q.q == 1 else f"{abs(q.p)}/{q.q}"
    return (MINUS if q < 0 else "") + s


def x_pow(var: str, n: int) -> str:
    return "" if n == 0 else (mi(var) if n == 1 else msup(mi(var), mn(n)))


def p(text: str) -> str:
    return f"<p>{text}</p>"


def t(text: str) -> str:
    """Escape plain prose (the sanitizer escapes quotes too, so stored HTML round-trips)."""
    return escape(text)


# ---- numeric entry (College Board rules, entry.py) -------------------------------------------
def entry_forms(value, *, prefer_decimal: bool = False) -> list[str]:
    """Every accepted entry for an exact value, canonical first: integer, lowest-terms fraction, terminating decimal,
    and for a repeating decimal the rounded and truncated forms that fill the 5/6 characters (official rule)."""
    r = sp.Rational(value)
    q = Fraction(int(r.p), int(r.q))
    sign, a = ("-", -q) if q < 0 else ("", q)
    limit = 6 if sign else 5
    forms: list[str] = []
    if q.denominator == 1:
        forms.append(str(q.numerator))
    else:
        forms.append(f"{q.numerator}/{q.denominator}")
        d = q.denominator
        while d % 2 == 0:
            d //= 2
        while d % 5 == 0:
            d //= 5
        exact = sign + fmt_decimal(a) if d == 1 else None
        if exact and validate_entry(exact).ok:  # terminating and it fits: same value, listed so the reveal shows both
            forms.append(exact)
        else:  # repeating, or terminating but too long (11.375): as many digits as fit, rounded or truncated
            for lead in ([str(int(a))] if a >= 1 else ["0", ""]):
                places = limit - len(sign) - len(lead) - 1
                if places < 1:
                    continue
                scale = 10 ** places
                for n in (int((a * scale + Fraction(1, 2)) // 1), int(a * scale // 1)):  # half up, then truncated
                    whole, frac = divmod(n, scale)
                    if (str(whole) if whole else lead) != lead:
                        continue  # rounding carried into the whole part
                    forms.append(f"{sign}{lead}.{frac:0{places}d}")
    if prefer_decimal and len(forms) == 2 and "/" in forms[0] and "/" not in forms[1]:
        forms.reverse()  # a terminating decimal reads better first for percents and dollars (same value)
    out = []
    for s in forms:
        if validate_entry(s).ok and s not in out:
            out.append(s)
    return out


def fits_entry(value) -> bool:
    """The exact value (integer, fraction or terminating decimal) can be entered as is: a valid, exact key."""
    r = sp.Rational(value)
    return any(validate_entry(s).value == Fraction(int(r.p), int(r.q)) for s in entry_forms(value))


def entry_value(s: str) -> Fraction | None:
    r = validate_entry(s)
    return r.value if r.ok else None


# ---- choices --------------------------------------------------------------------------------
def assemble(rng: random.Random, key: tuple[str, object], wrong: list[tuple[str, object, str]], *,
             sort_numeric: bool = True) -> tuple[dict[str, str], str, dict[str, str]]:
    """key = (html, sort value or None); wrong = [(html, sort value or None, trap)] x3.
    Numbers go in ascending order (as on the SAT); anything else is shuffled by the seeded RNG."""
    rows = [(key[0], key[1], None)] + list(wrong)
    if sort_numeric and all(v is not None for _, v, _ in rows):
        rows.sort(key=lambda r: r[1])
    else:
        rng.shuffle(rows)
    choices, traps, letter = {}, {}, ""
    for L, (html, _, trap) in zip(LETTERS, rows):
        choices[L] = html
        if trap is None:
            letter = L
        else:
            traps[L] = trap
    return choices, letter, traps


def solutions(algebra: list[str], desmos: list[str], faster: str) -> list[dict]:
    return [
        {"path": "algebra", "steps": algebra, "faster": faster == "algebra"},
        {"path": "desmos", "steps": desmos, "faster": faster == "desmos"},
    ]


# ---- reading rendered HTML back (verification) -----------------------------------------------
def _walk(node, tag):
    if isinstance(node, str):
        return
    if node.tag == tag:
        yield node
        return
    for k in node.kids:
        yield from _walk(k, tag)


def math_texts(html: str) -> list[str]:
    """Each <math> element linearized the way the blind solver sees it (mathtext.math)."""
    return [mathtext.math(n) for n in _walk(mathtext.build(html), "math")]


def plain_text(html: str) -> str:
    """The whole fragment as text with math linearized inline."""
    return re.sub(r"\s+", " ", mathtext.render(mathtext.build(html), [])).strip()


_ROOT = re.compile(r"root\[([^\]]+)\]\(")
TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor, rationalize)


def _root(n, x):
    return x ** sp.Rational(1, int(n))


def read(expr: str, symbols: dict[str, sp.Symbol] | None = None) -> sp.Expr:
    """Linearized math text -> SymPy, with no evaluation shortcuts that could hide a rendering bug."""
    s = expr.replace(MINUS, "-").replace("·", "*").replace("×", "*").replace("°", "")
    s = s.replace("{", "(").replace("}", ")").strip()
    s = _ROOT.sub(lambda m: f"Root_({m.group(1)},", s)
    local = {"Root_": _root, "sqrt": sp.sqrt, "sin": sp.sin, "cos": sp.cos, "tan": sp.tan}
    local.update(symbols or {})
    return parse_expr(s, local_dict=local, transformations=TRANSFORMS, evaluate=True)


def read_equation(expr: str, symbols: dict[str, sp.Symbol] | None = None) -> tuple[sp.Expr, sp.Expr]:
    lhs, _, rhs = expr.partition("=")
    if not rhs:
        raise ValueError(f"not an equation: {expr!r}")
    return read(lhs, symbols), read(rhs, symbols)


def same(a, b, *, points: tuple = (), var: sp.Symbol | None = None, digits: int = 40) -> bool:
    """Exact equality where SymPy can decide it; for expressions in `var`, equality at every sample point."""
    if var is None:
        d = sp.nsimplify(sp.simplify(sp.sympify(a) - sp.sympify(b)))
        if d == 0:
            return True
        return abs(sp.N(d, digits)) < sp.Float(10) ** (-(digits - 5))
    for pt in points:
        d = sp.N((sp.sympify(a) - sp.sympify(b)).subs(var, pt), digits)
        if not d.is_number or abs(d) > sp.Float(10) ** (-(digits - 8)):
            return False
    return True


def first_equation(html: str, contains: str = "=") -> str:
    return next(m for m in math_texts(html) if contains in m)


def stem_equation(html: str, symbols: dict[str, sp.Symbol]) -> sp.Expr:
    """The equation a stem poses, as one expression equal to 0. Handles 'lhs = rhs', and two definitions with the
    same left side ('y = ...' and 'y = ...', or 'f(x) = ...' and 'f(x) = d'), which pose rhs1 = rhs2."""
    eqs = [m.partition("=") for m in math_texts(html) if "=" in m]
    by_lhs: dict[str, list[str]] = {}
    for lhs, _, rhs in eqs:
        by_lhs.setdefault(lhs.strip(), []).append(rhs)
    for lhs, rhss in by_lhs.items():
        if len(rhss) >= 2:
            return read(rhss[0], symbols) - read(rhss[1], symbols)
    lhs, _, rhs = eqs[0]
    return read(lhs, symbols) - read(rhs, symbols)


def choice_values(rendered: dict, symbols: dict[str, sp.Symbol] | None = None) -> dict[str, sp.Expr]:
    """Each choice's math, read back (a choice with several <math> parts is read as their concatenation)."""
    return {L: read("".join(math_texts(h)), symbols) for L, h in (rendered.get("choices") or {}).items()}


def check_mc(rendered: dict, values: dict[str, object], is_right) -> list[str]:
    """The key choice must satisfy is_right and no other choice may (no second defensible answer)."""
    key = rendered["key"][0]
    probs = []
    for L, v in values.items():
        ok = bool(is_right(v))
        if L == key and not ok:
            probs.append(f"key {L} ({v}) is not correct by the independent check")
        if L != key and ok:
            probs.append(f"choice {L} ({v}) is also correct")
    return probs


def check_numeric(rendered: dict, truth) -> list[str]:
    """Every accepted entry equals the independently computed value (repeating decimals: to the grid's precision)."""
    q = sp.Rational(truth)
    exact = Fraction(int(q.p), int(q.q))
    keys = rendered.get("key") or []
    if not keys or entry_value(keys[0]) != exact:
        return [f"key {keys[:1]} != independent value {sgn(q)}"]
    bad = [k for k in keys[1:] if not _permitted(k, exact)]
    probs = [f"accepted entry {k} is not the value {sgn(q)}" for k in bad]
    for wrong in rendered.get("distractor_traps") or {}:
        if entry_value(wrong) == exact:
            probs.append(f"trap value {wrong} equals the key")
    return probs


# ---- generic checks every instance must pass -------------------------------------------------
ARITY = {"msup": 2, "msub": 2, "mfrac": 2, "mroot": 2, "msubsup": 3}


def mathml_arity_problems(html: str) -> list[str]:
    """msup/mfrac/mroot take exactly two children; an extra sibling renders (and reads back) wrong, e.g. an
    ungrouped minus inside a fraction showing (-16)/4 as '-164'."""
    out: list[str] = []

    def walk(node):
        if isinstance(node, str):
            return
        want = ARITY.get(node.tag)
        if want is not None:
            kids = [k for k in node.kids if not (isinstance(k, str) and not k.strip())]
            if len(kids) != want:
                out.append(f"<{node.tag}> has {len(kids)} children, needs {want}")
        for k in node.kids:
            walk(k)
    walk(mathtext.build(html))
    return out


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text.replace(MINUS, "-"))


def final_step(rendered: dict) -> str:
    """The explicit conclusion every path ends on: the choice letter and its text, or the entry to type."""
    key = rendered.get("key") or []
    if rendered.get("format") == "mc":
        return t(f"Answer: choice {key[0]}, ") + (rendered.get("choices") or {}).get(key[0], "") + t(".")
    others = f" (or {', '.join(key[1:3])})" if len(key) > 1 else ""
    return t(f"Answer: enter {key[0]}{others}.")


def paths_reach_key(rendered: dict) -> list[str]:
    """PRD F13: both paths reach the key. The LAST step of each path must state an accepted answer: for multiple
    choice the keyed letter and its exact choice text, for numeric entry one of the accepted entries as a whole token
    (so a path stopping at the boundary 3 can't pass on the 4 in b^2 - 4ac)."""
    key = rendered.get("key") or []
    probs = []
    for sol in rendered.get("solutions") or []:
        steps = sol.get("steps") or []
        last = plain_text(steps[-1]) if steps else ""
        if rendered.get("format") == "mc":
            choice = plain_text((rendered.get("choices") or {}).get(key[0], "")) if key else ""
            ok = bool(key) and f"choice {key[0]}," in last and bool(choice) and _squash(choice) in _squash(last)
        else:
            ok = any(re.search(rf"(?<![\w./-]){re.escape(k)}(?![\w/]|\.\d)", last) for k in key)
        if not ok:
            probs.append(f"{sol.get('path')} path never reaches the key: its last step is {last[:60]!r}")
    return probs


def states_answer(rendered: dict, step_html: str) -> bool:
    """The step concludes with the key: for multiple choice the keyed choice's own text (its math, e.g. {12} or
    (4)/(5), or the whole statement); for numeric entry an accepted entry or the exact value in built-up form."""
    key = rendered.get("key") or []
    if not key:
        return False

    def norm(text: str) -> str:  # one spelling for a fraction and a minus: (7)/(25) -> 7/25, U+2212 -> "-"
        return re.sub(r"\((-?\d+)\)/\((\d+)\)", r"\1/\2", _squash(text))
    last = norm(plain_text(step_html))
    if rendered.get("format") == "mc":
        choice = norm(plain_text((rendered.get("choices") or {}).get(key[0], "")))
        return bool(choice) and choice in last
    def spaced(text: str) -> str:  # same, but words stay apart so a token boundary still means something
        return re.sub(r"\((-?\d+)\)/\((\d+)\)", r"\1/\2", text.replace(MINUS, "-"))
    v = entry_value(key[0])
    forms = set(key) | ({norm(plain_text(math(num(sp.Rational(v.numerator, v.denominator)))))} if v is not None else set())
    said = spaced(plain_text(step_html))
    return any(re.search(rf"(?<![\w./-]){re.escape(f)}(?![\w/]|\.\d)", said) for f in forms)


def authored_path_problems(rendered: dict) -> list[str]:
    """Each AUTHORED path (before the display-only "Answer:" line is added) must itself conclude with the key, so
    a method that stops at a boundary (k = 3 when the key is 4) fails instead of being papered over."""
    probs = []
    for sol in rendered.get("solutions") or []:
        steps = sol.get("steps") or []
        if not steps or not states_answer(rendered, steps[-1]):
            last = plain_text(steps[-1]) if steps else ""
            probs.append(f"{sol.get('path')} path never reaches the key on its own: its last step is {last[:70]!r}")
    return probs


def without_answer_line(rendered: dict) -> dict:
    """The authored paths of a stored item (its last step is the display-only "Answer:" line)."""
    sols = [{**s, "steps": s["steps"][:-1] if s.get("steps") and plain_text(s["steps"][-1]).startswith("Answer:")
             else s.get("steps", [])} for s in rendered.get("solutions") or []]
    return {**rendered, "solutions": sols}


def end_paths_at_answer(rendered: dict) -> dict:
    """Every path ends on an explicit final step stating the answer (choice letter and text, or the entry to type),
    whatever the steps before it say; paths_reach_key then checks that last step."""
    key = rendered.get("key") or []
    sols = rendered.get("solutions") or []
    if not key or not sols:
        return rendered
    final = final_step(rendered)
    return {**rendered, "solutions": [{**sol, "steps": [*sol.get("steps", []), final]} for sol in sols]}


def generic_problems(family: Family, rendered: dict) -> list[str]:
    probs: list[str] = []
    fmt = rendered.get("format")
    if fmt != family.format:
        probs.append(f"format {fmt} != family format {family.format}")
    if rendered.get("difficulty") not in family.levels:
        probs.append(f"difficulty {rendered.get('difficulty')!r} not in {family.levels}")
    html_parts = [rendered.get("stem") or "", rendered.get("rationale") or ""]
    html_parts += list((rendered.get("choices") or {}).values())
    for sol in rendered.get("solutions") or []:
        html_parts += sol.get("steps") or []
    for h in html_parts:
        if sanitize_html(h) != h:
            probs.append(f"markup is not sanitizer-stable: {h[:80]!r}")
        probs += [f"markup: {m}" for m in mathml_arity_problems(h)]
    if not rendered.get("stem"):
        probs.append("empty stem")
    if not rendered.get("rationale"):
        probs.append("no rationale")
    sols = rendered.get("solutions") or []
    if sorted(s.get("path") for s in sols) != ["algebra", "desmos"]:
        probs.append("solutions must have one algebra and one desmos path")
    elif sum(bool(s.get("faster")) for s in sols) != 1 or any(not s.get("steps") for s in sols):
        probs.append("exactly one path is faster and both have steps")
    else:
        probs += paths_reach_key(rendered)
    key = rendered.get("key") or []
    traps = rendered.get("distractor_traps") or {}
    if fmt == "mc":
        ch = rendered.get("choices") or {}
        if tuple(ch) != LETTERS:
            probs.append(f"choices must be A-D, got {list(ch)}")
        if len(key) != 1 or key[0] not in ch:
            probs.append(f"key {key} is not one of the choices")
        texts = [plain_text(v) for v in ch.values()]
        if len(set(texts)) != len(texts):
            probs.append(f"duplicate choices: {texts}")
        if set(traps) != set(ch) - set(key):
            probs.append("every wrong choice needs a named trap")
    elif fmt == "numeric":
        if rendered.get("choices"):
            probs.append("numeric entry has no choices")
        vals = [entry_value(k) for k in key]
        if not key or any(v is None for v in vals):
            probs.append(f"key {key} has an invalid entry")
        elif len({v for v in vals}) != 1 and not _approx_family(key):
            probs.append(f"key entries disagree: {key}")
        for wrong in traps:
            wv = entry_value(wrong)
            if wv is not None and vals and vals[0] is not None and wv == vals[0]:
                probs.append(f"a trap value equals the key: {wrong}")
    else:
        probs.append(f"unknown format {fmt}")
    return probs


def _permitted(entry: str, exact: Fraction) -> bool:
    """An alternate key is the exact value, or one of the official full-precision roundings/truncations of it.
    (A tolerance test would let ["7/3", "2"] through: an integer has zero decimal places.)"""
    v = entry_value(entry)
    if v is None:
        return False
    return v == exact or entry in entry_forms(sp.Rational(exact.numerator, exact.denominator))


def _approx_family(key: list[str]) -> bool:
    """The key lists the exact value first, then only its permitted grid forms."""
    exact = entry_value(key[0])
    return exact is not None and all(_permitted(k, exact) for k in key)


def key_value(rendered: dict) -> Fraction | None:
    return entry_value(rendered["key"][0]) if rendered.get("format") == "numeric" and rendered.get("key") else None
