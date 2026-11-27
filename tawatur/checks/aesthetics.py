"""Computational aesthetics: order, richness, balance, and hierarchy.

This is a deterministic anti-sterility gate, not a theory of taste.  It keeps
Birkhoff's ``M = O / C`` visible, but refuses to let a very high ratio excuse a
page with almost no visual complexity.  Browser measurements can refine type
evidence; they are never required for a verdict.
"""

from __future__ import annotations

import colorsys
import html
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from ..findings import Finding, FindingSet
from .css import Element, Stylesheet, extract_elements, parse_stylesheet, strip_comments

__all__ = [
    "AestheticsAnalysis",
    "analyse_aesthetics",
    "M_MIN",
    "M_MAX",
    "C_MIN",
    "HIERARCHY_MIN",
    "WHITESPACE_MIN",
    "WHITESPACE_MAX",
]

M_MIN = 0.8
M_MAX = 3.0
C_MIN = 0.35
HIERARCHY_MIN = 2.0
WHITESPACE_MIN = 0.08
WHITESPACE_MAX = 0.55

_SPACING_LADDER_REM = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0)
_SPACING_PROPS = frozenset(
    ("padding", "margin", "gap", "row-gap", "column-gap")
)
_SEMANTIC_TAGS = frozenset(
    "header main section article aside nav footer ul ol svg canvas".split()
)
_MODULAR_BASES = (1.25, 1.333, 1.5, 1.618, 2.0)

_HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
_NUMBER_RE = re.compile(r"(?<![\w.-])(\d*\.?\d+)\s*(px|rem|em)?", re.IGNORECASE)
_HEX_RE = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b")
_TEXT_BLOCK_RE = re.compile(
    r"<(p|li|h[1-6]|dd|dt)\b[^>]*>(.*?)</\1>", re.IGNORECASE | re.DOTALL
)
_ACTIVE_MOTION_RE = re.compile(
    r"\b(?:gsap|anime|scrolltrigger|lenis|three|motion)\s*\.", re.IGNORECASE
)
_EXTERNAL_SCRIPT_RE = re.compile(
    r"<script\b[^>]*\bsrc\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)[^>]*>\s*</script\s*>",
    re.IGNORECASE | re.DOTALL,
)
_VAR_RE = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^)]*))?\)", re.IGNORECASE)
_CALC_WRAPPER_RE = re.compile(r"^calc\((.*)\)$", re.IGNORECASE | re.DOTALL)
_CALC_TOKEN_RE = re.compile(
    r"\s*(?:(?P<number>\d*\.?\d+)\s*(?P<unit>px|rem|em|vw|vh|%)?|(?P<punct>[()+\-*/]))",
    re.IGNORECASE,
)
_LENGTH_UNIT_PX = {"px": 1.0, "rem": 16.0, "em": 16.0}


@dataclass(frozen=True, slots=True)
class AestheticsAnalysis:
    """The measurable composition of a document."""

    order: float
    complexity: float
    m: float
    whitespace_ratio: float
    hierarchy_ratio: float
    font_pair_count: int
    checks: Mapping[str, bool]
    findings: FindingSet

    @property
    def passed(self) -> bool:
        return all(self.checks.values())

    def summary(self) -> str:
        state = "PASS" if self.passed else "FAIL"
        failed = ", ".join(k for k, passed in self.checks.items() if not passed) or "none"
        return (
            f"aesthetics : {state} (M={self.m:.2f}, O={self.order:.2f}, "
            f"C={self.complexity:.2f}, failed: {failed})"
        )


# ---------------------------------------------------------------------------
# Small parsing helpers
# ---------------------------------------------------------------------------


def _active_source(html_code: str) -> str:
    source = _HTML_COMMENT_RE.sub("", html_code)
    # A script URL is a library reference, not a motion call.  Removing those
    # tags keeps `_ACTIVE_MOTION_RE` from crediting a CDN <script> as kinetic.
    source = _EXTERNAL_SCRIPT_RE.sub(" ", source)
    return strip_comments(source)


def _element_names(element: Element) -> set[str]:
    """Tag, class, and id names a selector may match on one element."""
    names = {element.tag, *element.classes}
    if element_id := element.attrs.get("id", "").strip():
        names.add(element_id)
    return names


def _spacing_values(sheet: Stylesheet, elements: Sequence[Element]) -> tuple[float, ...]:
    """One conservative spacing declaration per used selector and property.

    A base rule and its responsive override are alternatives, not two bands
    of whitespace stacked on top of each other.  Count the smaller active
    alternative and ignore selectors with no matching element.  A property
    declared only inside a media query has an implicit zero base alternative:
    it cannot inflate whitespace at viewports where the query is inactive.
    """

    def selector_is_used(selector: str) -> bool:
        return any(_matches_selector(selector, _element_names(element)) for element in elements)

    candidates: dict[tuple[str, str], list[tuple[float, tuple[float, ...]]]] = {}
    base_keys: set[tuple[str, str]] = set()
    for rule in sheet.rules:
        if not selector_is_used(rule.selector):
            continue
        for decl in rule.declarations:
            base = decl.prop.split("-")[0]
            if base not in _SPACING_PROPS:
                continue
            key = (rule.selector, decl.prop)
            parsed: list[float] = []
            for raw, unit in _NUMBER_RE.findall(decl.value):
                number = float(raw)
                if number == 0.0:
                    continue
                unit = unit.lower()
                px = number * 16.0 if unit in ("rem", "em") else number
                if 0 < px <= 96.0:
                    parsed.append(round(px, 4))

            if rule.is_media_query:
                if parsed:
                    candidates.setdefault(key, []).append((sum(parsed), tuple(parsed)))
                continue

            base_keys.add(key)
            values = tuple(parsed)
            candidates.setdefault(key, []).append((sum(values), values))

    # Zero/invalid declarations contribute no positive spacing to the rhythm,
    # but they still suppress a media-only override as the base alternative.
    zero_option: tuple[float, tuple[float, ...]] = (0.0, ())
    for key, options in candidates.items():
        if key not in base_keys:
            options.append(zero_option)

    values: list[float] = []
    for options in candidates.values():
        values.extend(min(options, key=lambda option: option[0])[1])
    return tuple(values)


def _ladder_hit_rate(values_px: Sequence[float]) -> float:
    if not values_px:
        return 0.0
    hits = 0
    for px in values_px:
        rem = px / 16.0
        if any(abs(rem - step) <= 0.06 for step in _SPACING_LADDER_REM):
            hits += 1
    return hits / len(values_px)


def _resolve_css_vars(text: str, variables: Mapping[str, str] | None, depth: int = 0) -> str:
    """Resolve ``var()`` references from the stylesheet's custom properties."""
    if depth > 8 or "var(" not in text.lower():
        return text

    def repl(match: re.Match[str]) -> str:
        resolved = (variables or {}).get(match.group(1))
        if resolved is None:
            fallback = match.group(2)
            return fallback.strip() if fallback else ""
        return _resolve_css_vars(resolved, variables, depth + 1)

    return _VAR_RE.sub(repl, text)


def _split_css_args(text: str) -> list[str]:
    args: list[str] = []
    depth = 0
    start = 0
    for index, char in enumerate(text):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "," and depth == 0:
            args.append(text[start:index])
            start = index + 1
    args.append(text[start:])
    return args


def _eval_calc_expression(expr: str) -> tuple[float, bool] | None:
    """Evaluate a whitelisted calc expression as ``(px, is_length)``."""
    tokens: list[tuple[str, float | str, str]] = []
    position = 0
    while position < len(expr):
        match = _CALC_TOKEN_RE.match(expr, position)
        if match is None:
            return None
        position = match.end()
        if match.group("number") is not None:
            tokens.append(
                (
                    "number",
                    float(match.group("number")),
                    (match.group("unit") or "").lower(),
                )
            )
        else:
            tokens.append(("op", match.group("punct"), ""))
    if not tokens:
        return None

    index = 0

    def peek() -> str | None:
        if index < len(tokens) and tokens[index][0] == "op":
            return str(tokens[index][1])
        return None

    def take() -> tuple[str, float | str, str]:
        nonlocal index
        token = tokens[index]
        index += 1
        return token

    def factor() -> tuple[float, bool] | None:
        nonlocal index
        operator = peek()
        if operator in ("+", "-"):
            take()
            inner = factor()
            if inner is None:
                return None
            value, is_length = inner
            return (-value if operator == "-" else value, is_length)
        if operator == "(":
            take()
            inner = expression()
            if inner is None or peek() != ")":
                return None
            take()
            return inner
        if index >= len(tokens) or tokens[index][0] != "number":
            return None
        _, number, unit = take()
        if unit in _LENGTH_UNIT_PX:
            return (float(number) * _LENGTH_UNIT_PX[unit], True)
        if unit:  # viewport units are not deterministic without a browser.
            return None
        return (float(number), False)

    def term() -> tuple[float, bool] | None:
        left = factor()
        while left is not None and peek() in ("*", "/"):
            operator = str(take()[1])
            right = factor()
            if right is None:
                return None
            left_value, left_length = left
            right_value, right_length = right
            if operator == "*":
                if left_length and right_length:
                    return None
                left = (left_value * right_value, left_length or right_length)
            else:
                if right_value == 0 or (right_length and not left_length):
                    return None
                left = (left_value / right_value, left_length)
        return left

    def expression() -> tuple[float, bool] | None:
        left = term()
        while left is not None and peek() in ("+", "-"):
            operator = str(take()[1])
            right = term()
            if right is None or left[1] != right[1]:
                return None
            value = left[0] + right[0] if operator == "+" else left[0] - right[0]
            left = (value, left[1])
        return left

    result = expression()
    if result is None or index != len(tokens):
        return None
    return result


def _font_size_px(value: str, variables: Mapping[str, str] | None = None) -> float:
    """Representative size: clamp uses its largest bounded length."""
    text = _resolve_css_vars(value.strip(), variables)
    wrapper = _CALC_WRAPPER_RE.match(text)
    if wrapper:
        result = _eval_calc_expression(wrapper.group(1))
        return result[0] if result and result[0] > 0 else 0.0
    if text.lower().startswith("clamp(") and text.endswith(")"):
        sizes = [
            px
            for arg in _split_css_args(text[6:-1])
            if (px := _font_size_px(arg, variables)) > 0
        ]
        return max(sizes, default=0.0)
    sizes = [
        float(number) * _LENGTH_UNIT_PX[unit.lower()]
        for number, unit in _NUMBER_RE.findall(text)
        if unit.lower() in _LENGTH_UNIT_PX
    ]
    return max(sizes, default=0.0)


def _selector_names(tag: str, elements: Sequence[Element]) -> set[str]:
    names = {tag}
    for element in elements:
        if element.tag == tag:
            names.update(_element_names(element))
    return names


def _matches_selector(selector: str, names: set[str]) -> bool:
    """Match tag/class/id parts of a compound selector against DOM names."""
    tokens: set[str] = set()
    for part in re.split(r"[\s,:>+~]+", selector):
        for token in re.split(r"(?=[.#])", part):
            token = token.strip().lstrip(".#")
            if token and token != "*":
                tokens.add(token)
    return any(token in names for token in tokens)


def _static_size_for(tag: str, sheet: Stylesheet, elements: Sequence[Element]) -> float:
    names = _selector_names(tag, elements)
    sizes = [
        px
        for rule in sheet.rules
        if (value := rule.get("font-size")) is not None
        and _matches_selector(rule.selector, names)
        if (px := _font_size_px(value, sheet.variables)) > 0
    ]
    return max(sizes, default=0.0)


def _measured_size_for(tag: str, measurements: Any, elements: Sequence[Element]) -> float:
    names = _selector_names(tag, elements)
    sizes: list[float] = []
    for styles in getattr(measurements, "viewport_styles", ()):
        for pair in getattr(styles, "text_pairs", ()):
            if _matches_selector(pair.selector, names) and pair.font_size_px > 0:
                sizes.append(float(pair.font_size_px))
    return max(sizes, default=0.0)


def _font_families(sheet: Stylesheet, measurements: Any) -> list[str]:
    families: set[str] = set()
    for value in sheet.all_values("font-family"):
        for family in value.split(","):
            name = family.strip().strip("'\"").lower()
            if name and name not in ("sans-serif", "serif", "monospace", "system-ui"):
                families.add(name)
    for styles in getattr(measurements, "viewport_styles", ()):
        for pair in getattr(styles, "text_pairs", ()):
            for family in pair.font_family.split(","):
                name = family.strip().strip("'\"").lower()
                if name and name not in ("sans-serif", "serif", "monospace", "system-ui"):
                    families.add(name)
    return sorted(families)


def _visible_text(html_code: str) -> str:
    visible = re.sub(r"<head\b[^>]*>[\s\S]*?</head>", " ", html_code, flags=re.IGNORECASE)
    visible = re.sub(r"<(script|style)\b[^>]*>[\s\S]*?</\1>", " ", visible, flags=re.IGNORECASE)
    visible = re.sub(r"<[^>]+>", " ", visible)
    return re.sub(r"\s+", " ", html.unescape(visible)).strip()


def _accent_score(sheet: Stylesheet) -> float:
    colours: set[tuple[int, int, int]] = set()
    for match in _HEX_RE.findall(sheet.raw):
        value = match[1:]
        if len(value) == 3:
            value = "".join(ch * 2 for ch in value)
        rgb = tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))
        _, lightness, saturation = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
        if saturation >= 0.15 and 0.15 <= lightness <= 0.9:
            colours.add(rgb)
    if not colours:
        return 0.0
    return 1.0 if len(colours) <= 4 else 0.5


def _kinetic_score(html_code: str, sheet: Stylesheet) -> float:
    active = _active_source(html_code)
    if not re.search(r"prefers-reduced-motion\s*:\s*reduce", active, re.IGNORECASE):
        return 0.0
    has_css_motion = bool(re.search(r"@keyframes\b", sheet.raw, re.IGNORECASE)) or any(
        value.strip()
        and value.strip().lower().split()[0] != "none"
        for value in sheet.all_values("animation") + sheet.all_values("transition")
    )
    has_library_motion = bool(_ACTIVE_MOTION_RE.search(active))
    return 1.0 if has_css_motion or has_library_motion else 0.0


def _near_modular(ratio: float, declared_scale: float | None = None) -> bool:
    if ratio <= 0:
        return False
    bases = list(_MODULAR_BASES)
    if declared_scale and declared_scale > 1:
        bases.insert(0, declared_scale)
    for base in bases:
        for step in range(1, 9):
            target = base**step
            if abs(ratio - target) / target <= 0.10:
                return True
    return False


# ---------------------------------------------------------------------------
# Public analysis
# ---------------------------------------------------------------------------


def analyse_aesthetics(
    html_code: str, browser_measurements: Any | None = None
) -> AestheticsAnalysis:
    """Measure order, complexity, whitespace balance, and type hierarchy."""
    sheet = parse_stylesheet(html_code)
    elements = extract_elements(html_code)
    measurements = browser_measurements

    spacing = _spacing_values(sheet, elements)
    hit_rate = _ladder_hit_rate(spacing)
    distinct = len(set(spacing))
    rhythm_factor = 1.0 if distinct <= 8 else max(0.3, 8.0 / distinct)
    alignment = hit_rate
    rhythm = hit_rate * rhythm_factor

    body_px = _static_size_for("body", sheet, elements) or 16.0
    # An absent or unresolved h1 must fail the hierarchy check; granting a
    # synthetic 2.0 would let a real sub-threshold ratio pass for the wrong
    # reason (and was how compound selectors defeated the gate).
    h1_px = _static_size_for("h1", sheet, elements)
    h2_px = _static_size_for("h2", sheet, elements)
    if measurements is not None:
        measured_body = _measured_size_for("body", measurements, elements)
        measured_h1 = _measured_size_for("h1", measurements, elements)
        measured_h2 = _measured_size_for("h2", measurements, elements)
        if measured_body > 0:
            body_px = measured_body
        if measured_h1 > 0:
            h1_px = measured_h1
        if measured_h2 > 0:
            h2_px = measured_h2

    hierarchy_ratio = h1_px / body_px
    declared_raw = sheet.variables.get("--type-step")
    declared_scale = float(declared_raw) if declared_raw and re.fullmatch(r"\d*\.?\d+", declared_raw.strip()) else None
    step_ratios = [hierarchy_ratio]
    if h2_px > body_px * 1.15:
        step_ratios.append(h2_px / body_px)
    modular = all(_near_modular(ratio, declared_scale) for ratio in step_ratios)

    families = _font_families(sheet, measurements)

    regions = min(3, sum(1 for element in elements if element.tag in _SEMANTIC_TAGS))
    active = _active_source(html_code)
    has_graphic = bool(re.search(r"<(svg|canvas)\b", active, re.IGNORECASE))
    semantic_score = regions / 3.0
    graphic_score = 1.0 if has_graphic else 0.0
    accent_score = _accent_score(sheet)
    kinetic_score = _kinetic_score(html_code, sheet)
    complexity = (
        0.30 * semantic_score
        + 0.25 * graphic_score
        + 0.20 * accent_score
        + 0.25 * kinetic_score
    )

    order = min(1.0, 0.35 * alignment + 0.35 * (1.0 if modular else 0.0) + 0.30 * rhythm)
    m = order / max(complexity, 0.05)

    text = _visible_text(html_code)
    text_chars = len(text)
    spacing_px = sum(min(px, 96.0) for px in spacing)
    whitespace_ratio = spacing_px / (spacing_px + 2.0 * text_chars) if spacing_px + text_chars else 1.0
    blocks = [
        re.sub(r"<[^>]+>", " ", block)
        for _, block in _TEXT_BLOCK_RE.findall(html_code)
    ]
    largest_block = max((len(re.sub(r"\s+", " ", html.unescape(b)).strip()) for b in blocks), default=text_chars)

    checks = {
        "optimal_m": M_MIN <= m <= M_MAX,
        "sufficient_complexity": complexity >= C_MIN,
        "not_cramped": whitespace_ratio >= WHITESPACE_MIN and largest_block <= 600,
        "not_empty": whitespace_ratio <= WHITESPACE_MAX and text_chars >= 80,
        "strong_hierarchy": hierarchy_ratio >= HIERARCHY_MIN,
        "font_pairing": len(families) >= 2,
        "modular_scale": modular,
    }

    findings: list[Finding] = []
    if not checks["sufficient_complexity"]:
        findings.append(
            Finding(
                check_id="aesthetics-sterile",
                label="visually sterile",
                severity="fail",
                detail="Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)",
                weight=1.0,
                check_class="heuristic",
            )
        )
    for key, passed in checks.items():
        if passed or key == "sufficient_complexity":
            continue
        findings.append(
            Finding(
                check_id=f"aesthetics-{key}",
                label=key.replace("_", " "),
                severity="fail",
                detail=f"aesthetics check failed: {key}",
                weight=0.2,
                check_class="heuristic",
            )
        )

    return AestheticsAnalysis(
        order=round(order, 6),
        complexity=round(complexity, 6),
        m=round(m, 6),
        whitespace_ratio=round(whitespace_ratio, 6),
        hierarchy_ratio=round(hierarchy_ratio, 6),
        font_pair_count=len(families),
        checks=checks,
        findings=FindingSet(tuple(findings)),
    )
