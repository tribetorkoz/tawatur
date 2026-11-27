"""Static contrast pairing.

The hard part of contrast checking is not the ratio -- it is knowing which
colour sits on which field.  Without layout we resolve that from the
stylesheet: a rule that sets ``color`` pairs with its own ``background``, or
with the nearest ancestor-ish rule that sets one, or with the document
canvas.

Every pair carries the *source* of its background, because a pair resolved by
inheritance is a weaker claim than a pair declared together, and the report
should say so.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from ..findings import Finding, FindingSet
from ..types import Stakes
from .contrast import contrast_ratio, level_for, parse_color
from .css import Declaration, Element, Rule, Stylesheet, inline_declarations

__all__ = ["ContrastPair", "ContrastAnalysis", "analyse_contrast", "DEFAULT_CANVAS"]

DEFAULT_CANVAS = "#ffffff"

_COLOR_PROPS = ("color", "background", "background-color")
_FONT_SIZE_RE = re.compile(r"([\d.]+)\s*(px|rem|em|pt|%)?", re.IGNORECASE)
_DEFAULT_FONT_PX = 16.0

#: Selectors whose background is the document canvas.
_ROOT_SELECTORS = (":root", "html", "body", "*")

#: Elements whose ``color`` feeds a stroke/fill, not readable text.  Their
#: contrast is a non-text (3:1) question, so they must not fail the 4.5:1 text
#: invariant merely because a designer used ``currentColor`` for a mark.
_GRAPHIC_TAGS = frozenset(
    "svg path circle ellipse line polyline polygon rect g defs symbol use canvas".split()
)
_COMBINATOR_RE = re.compile(r"[\s>+~]")
_SIMPLE_TAG_RE = re.compile(r"^([a-zA-Z][\w:-]*)")


@dataclass(frozen=True, slots=True)
class ContrastPair:
    selector: str
    foreground: str
    background: str
    background_source: str
    ratio: float
    level: str
    is_large: bool
    text_sample: str = ""

    @property
    def passes_aa(self) -> bool:
        return self.ratio >= (3.0 if self.is_large else 4.5)

    @property
    def passes_aaa(self) -> bool:
        return self.ratio >= (4.5 if self.is_large else 7.0)


@dataclass(frozen=True, slots=True)
class ContrastAnalysis:
    pairs: tuple[ContrastPair, ...]
    findings: FindingSet
    worst_ratio: float
    evaluated: int


def _font_px(value: str | None, parent_px: float = _DEFAULT_FONT_PX) -> float:
    if not value:
        return parent_px
    match = _FONT_SIZE_RE.match(value.strip())
    if not match:
        return parent_px
    number = float(match.group(1))
    unit = (match.group(2) or "px").lower()
    if unit == "px":
        return number
    if unit in ("rem", "em"):
        return number * parent_px
    if unit == "pt":
        return number * 1.333
    if unit == "%":
        return number / 100.0 * parent_px
    return parent_px


def _is_large(font_px: float, weight: int) -> bool:
    return font_px >= 24.0 or (font_px >= 18.66 and weight >= 700)


def _rule_background(rule: Rule, sheet: Stylesheet) -> tuple[str, str] | None:
    for prop in ("background-color", "background"):
        value = rule.get(prop)
        if value and parse_color(value.split()[0] if " " in value.strip() else value):
            return value, f"rule {rule.selector!r}"
    return None


def _canvas_background(sheet: Stylesheet) -> tuple[str, str]:
    for rule in sheet.rules:
        if rule.selector.strip().lower() in _ROOT_SELECTORS:
            found = _rule_background(rule, sheet)
            if found:
                return found
    return DEFAULT_CANVAS, "default canvas"


def _font_weight(rule: Rule) -> int:
    raw = rule.get("font-weight")
    if not raw:
        return 400
    raw = raw.strip().lower()
    if raw in ("bold", "bolder"):
        return 700
    if raw == "lighter":
        return 300
    try:
        return int(float(raw))
    except ValueError:
        return 400


def _compound_matches(compound: str, el: Element) -> bool:
    """The narrow selector matching needed to tell text from a graphic mark."""
    tag = _SIMPLE_TAG_RE.match(compound)
    if tag and tag.group(1).lower() != el.tag:
        return False
    for cls in re.findall(r"\.([A-Za-z_][\w-]*)", compound):
        if cls not in el.classes:
            return False
    ident = re.search(r"#([A-Za-z_][\w-]*)", compound)
    if ident and el.attrs.get("id") != ident.group(1):
        return False
    return True


def _rule_targets_only_graphics(rule: Rule, elements: Sequence[Element]) -> bool:
    """True when a rule's ``color`` can only paint SVG/canvas geometry."""
    compound = _COMBINATOR_RE.split(rule.selector.strip())[-1]
    if not compound or compound in _ROOT_SELECTORS or compound == "*":
        return False
    matched = [el for el in elements if _compound_matches(compound, el)]
    return bool(matched) and all(el.tag in _GRAPHIC_TAGS for el in matched)


def analyse_contrast(
    sheet: Stylesheet,
    elements: Sequence[Element],
    *,
    stakes: Stakes,
    limit: int = 200,
) -> ContrastAnalysis:
    canvas_hex, canvas_source = _canvas_background(sheet)
    pairs: list[ContrastPair] = []
    seen: set[tuple[str, str, str]] = set()

    def add(
        selector: str,
        fg_value: str,
        bg_value: str,
        bg_source: str,
        font_px: float,
        weight: int,
        text: str = "",
    ) -> None:
        fg = parse_color(fg_value)
        bg = parse_color(bg_value)
        if fg is None or bg is None:
            return
        fg_hex = "#{:02x}{:02x}{:02x}".format(*fg)
        bg_hex = "#{:02x}{:02x}{:02x}".format(*bg)
        key = (selector, fg_hex, bg_hex)
        if key in seen:
            return
        seen.add(key)
        ratio = contrast_ratio(fg_hex, bg_hex)
        large = _is_large(font_px, weight)
        pairs.append(
            ContrastPair(
                selector=selector,
                foreground=fg_hex,
                background=bg_hex,
                background_source=bg_source,
                ratio=ratio,
                level=level_for(ratio, large_text=large),
                is_large=large,
                text_sample=text[:60],
            )
        )

    # -- from stylesheet rules -------------------------------------------
    for rule in sheet.rules:
        if len(pairs) >= limit:
            break
        color_value = rule.get("color")
        if not color_value or _rule_targets_only_graphics(rule, elements):
            continue
        own_bg = _rule_background(rule, sheet)
        if own_bg:
            bg_value, bg_source = own_bg
        else:
            bg_value, bg_source = canvas_hex, canvas_source
        add(
            rule.selector,
            color_value,
            bg_value,
            bg_source,
            _font_px(rule.get("font-size")),
            _font_weight(rule),
        )

    # -- from inline styles ----------------------------------------------
    for el in elements:
        if len(pairs) >= limit:
            break
        if el.tag in _GRAPHIC_TAGS:
            continue
        style = el.inline_style
        if not style:
            continue
        decls = {d.prop: d.value for d in inline_declarations(style)}
        color_value = decls.get("color")
        if not color_value:
            continue
        bg_value = decls.get("background-color") or decls.get("background") or canvas_hex
        bg_source = "inline element" if ("background" in decls or "background-color" in decls) else canvas_source
        add(
            f"{el.tag}.inline[{el.index}]",
            color_value,
            bg_value.split()[0] if " " in bg_value.strip() else bg_value,
            bg_source,
            _font_px(decls.get("font-size")),
            700 if decls.get("font-weight", "").lower() in ("bold", "700") else 400,
            el.text,
        )

    if not pairs:
        return ContrastAnalysis(pairs=(), findings=FindingSet(), worst_ratio=21.0, evaluated=0)

    # -- grade ------------------------------------------------------------
    floor = 4.5
    if stakes >= Stakes.HIGH:
        floor = 7.0

    findings: list[Finding] = []
    body_failures = [p for p in pairs if not p.is_large and p.ratio < floor]
    large_failures = [p for p in pairs if p.is_large and p.ratio < max(3.0, floor - 1.0)]
    severe = [p for p in pairs if p.ratio < 3.0]

    if severe:
        worst = min(severe, key=lambda p: p.ratio)
        findings.append(
            Finding(
                check_id="contrast-unreadable",
                label="text below 3:1",
                severity="catastrophe",
                detail=(
                    f"{len(severe)} text pair(s) fall below 3:1 -- unreadable for many users. "
                    f"Worst: {worst.foreground} on {worst.background} = {worst.ratio:.2f}:1 "
                    f"at {worst.selector}"
                ),
                evidence=f"{worst.selector}: {worst.foreground} on {worst.background} ({worst.background_source})",
                weight=1.0,
            )
        )

    if body_failures:
        worst = min(body_failures, key=lambda p: p.ratio)
        findings.append(
            Finding(
                check_id="contrast-body-text",
                label=f"body text below {floor:.1f}:1",
                severity="fail",
                detail=(
                    f"{len(body_failures)} body-size pair(s) below the {floor:.1f}:1 floor for "
                    f"{stakes.label} stakes. Worst: {worst.ratio:.2f}:1 at {worst.selector}"
                ),
                evidence=f"{worst.foreground} on {worst.background} ({worst.background_source})",
                weight=0.9,
            )
        )

    if large_failures:
        worst = min(large_failures, key=lambda p: p.ratio)
        findings.append(
            Finding(
                check_id="contrast-large-text",
                label="large text below 3:1",
                severity="fail",
                detail=f"{len(large_failures)} large-text pair(s) below 3:1. Worst {worst.ratio:.2f}:1 at {worst.selector}",
                weight=0.6,
            )
        )

    # A pair resolved by inheritance is a weaker claim; say so at info level.
    inherited = [p for p in pairs if p.background_source == canvas_source and canvas_source != "default canvas"]
    if inherited and len(pairs) > 4:
        findings.append(
            Finding(
                check_id="contrast-inherited-background",
                label="background resolved by inheritance",
                severity="info",
                detail=(
                    f"{len(inherited)} pair(s) assume the canvas background {canvas_hex}; "
                    "measured contrast requires the browser backend"
                ),
                weight=0.0,
            )
        )

    return ContrastAnalysis(
        pairs=tuple(pairs),
        findings=FindingSet(tuple(findings)),
        worst_ratio=min(p.ratio for p in pairs),
        evaluated=len(pairs),
    )
