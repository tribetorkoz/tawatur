"""Anti-slop analysis.

Two kinds of check, deliberately mixed:

* **Catalogue patterns** -- regexes from :mod:`tawatur.catalogue`.  Cheap,
  auditable, and explainable to a human in one sentence.
* **Programmatic checks** -- things a regex would get wrong: the hue of a
  gradient stop, whether the whole document has exactly one typeface, whether
  a full-viewport flex centres a single card.

Every hit is a :class:`Finding` with a weight.  The weights accumulate into a
slop score; crossing :data:`SLOP_CATASTROPHE_THRESHOLD` is ``Cat(a)``.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Iterable, Mapping, Sequence

from ..catalogue import (
    BASELINE_ACCIDENTS,
    BANNED_FONTS,
    BANNED_HUE_RANGES,
    SLOP_CATASTROPHE_THRESHOLD,
    essence_exempted_slop_ids,
)
from ..findings import Finding, FindingSet
from ..types import Accidents, Essence
from .contrast import hex_to_rgb, parse_color, rgb_to_hsl
from .css import Element, Rule, Stylesheet, extract_elements, parse_stylesheet, strip_comments

__all__ = [
    "SlopAnalysis",
    "analyse_slop",
    "SLOP_CATASTROPHE_THRESHOLD",
    "CraftAnalysis",
    "analyse_craft",
    "detect_craft_libraries",
    "CRAFT_CHECKS",
]

#: The four non-negotiable craft signals. A safe page can still be generic;
#: ``Grade.Y`` is reserved for pages that satisfy every one of these.
CRAFT_CHECKS: tuple[str, ...] = (
    "custom_graphic",
    "kinetic_motion",
    "typographic_hierarchy",
    "no_generic_repetition",
)

_GRADIENT_RE = re.compile(r"(?:linear|radial|conic)-gradient\s*\(", re.IGNORECASE)
_FONT_FAMILY_RE = re.compile(r"font-family\s*:\s*([^;{}]+)", re.IGNORECASE)
_GOOGLE_FONT_RE = re.compile(r"fonts\.googleapis\.com/css2?\?([^\"'\s>]+)", re.IGNORECASE)
_IMPORT_RE = re.compile(r"@import\s+url\(\s*['\"]?([^'\")]+)", re.IGNORECASE)
_FONT_SIZE_RE = re.compile(r"font-size\s*:\s*([\d.]+)(px|rem|em|pt)", re.IGNORECASE)
_HEX_IN_VALUE_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
_RGB_IN_VALUE_RE = re.compile(r"rgba?\(\s*[\d.]+[\s,]+[\d.]+[\s,]+[\d.]+")
_VH_RE = re.compile(r"^\s*(?:100|9[0-9]|1[0-9]{2})(?:vh|dvh|svh)\s*$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class SlopAnalysis:
    findings: FindingSet
    score: float
    triggered_ids: frozenset[str]
    is_catastrophic: bool
    #: Rule ids the essence explicitly permitted.  Logged as ``info``, never
    #: added to the score and never counted as active triggers.
    exempted_ids: frozenset[str] = frozenset()

    @property
    def clean(self) -> bool:
        return not self.findings.findings

    @property
    def active_findings(self) -> tuple[Finding, ...]:
        return tuple(
            f
            for f in self.findings.findings
            if f.check_id.removeprefix("slop-") not in self.exempted_ids
        )


@dataclass(frozen=True, slots=True)
class CraftAnalysis:
    """A separate judgement from safety: was this artifact deliberately made?"""

    checks: Mapping[str, bool]
    score: float
    passed: bool
    missing: tuple[str, ...]
    libraries: tuple[str, ...]
    findings: FindingSet

    def summary(self) -> str:
        lines = [
            f"craft      : {'PASS' if self.passed else 'FAIL'} "
            f"({self.score:.2f}, {len(self.missing)} missing)",
            "craft signals:",
        ]
        lines.extend(
            f"  - [{'x' if self.checks[name] else ' '}] {name}"
            for name in CRAFT_CHECKS
        )
        if self.libraries:
            lines.append("libraries  : " + ", ".join(self.libraries))
        if self.missing:
            lines.append("missing    : " + ", ".join(self.missing))
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _balanced_calls(text: str, pattern: re.Pattern[str]) -> list[str]:
    """Return the full argument text of each matched call, paren-balanced."""
    out: list[str] = []
    for match in pattern.finditer(text):
        start = match.end()
        depth = 1
        i = start
        while i < len(text) and depth > 0:
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
            i += 1
        out.append(text[start : i - 1])
    return out


_CHAR_REF_RE = re.compile(r"&#(?:[xX]([0-9a-fA-F]+)|(\d+));")


def decode_char_refs(text: str) -> str:
    """Expand numeric HTML character references.

    ``&#128640;`` and ``🚀`` are the same glyph to a reader and the same
    evasion to a model.  A regex that only sees the literal codepoint would
    let an artifact carry emoji icons while grading clean, so the text is
    normalised before any catalogue pattern runs.
    """

    def repl(match: re.Match[str]) -> str:
        try:
            code = int(match.group(1), 16) if match.group(1) else int(match.group(2))
            return chr(code)
        except (ValueError, OverflowError):
            return match.group(0)

    return _CHAR_REF_RE.sub(repl, text)


def _normalise_family(name: str) -> str:
    name = name.strip().strip("'\"")
    name = re.sub(r"\s+", " ", name)
    return name.lower()


def _family_names(declaration_value: str) -> list[str]:
    names: list[str] = []
    depth = 0
    buf: list[str] = []
    for ch in declaration_value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            names.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    if buf:
        names.append("".join(buf))
    return [_normalise_family(n) for n in names if n.strip()]


# ---------------------------------------------------------------------------
# Programmatic checks
# ---------------------------------------------------------------------------


def _check_gradient_hues(css: str, accidents: Accidents) -> list[Finding]:
    """Gradients whose stops sit in the banned hue windows."""
    findings: list[Finding] = []
    ranges = accidents.banned_hue_ranges or BANNED_HUE_RANGES

    for args in _balanced_calls(css, _GRADIENT_RE):
        offenders: list[str] = []
        for token in _HEX_IN_VALUE_RE.findall(args) + _RGB_IN_VALUE_RE.findall(args):
            rgb = parse_color(token)
            if rgb is None:
                continue
            hue, sat, light = rgb_to_hsl(*rgb)
            if sat < 35.0 or not 20.0 <= light <= 80.0:
                continue
            for low, high in ranges:
                if low <= hue <= high:
                    offenders.append(f"{token} (hue {hue:.0f}, sat {sat:.0f}%)")
                    break
        if offenders:
            findings.append(
                Finding(
                    check_id="slop-gradient-hue",
                    label="gradient in the generic SaaS hue window",
                    severity="fail",
                    detail=(
                        f"{len(offenders)} gradient stop(s) in the banned hue window: "
                        + ", ".join(offenders[:3])
                    ),
                    evidence=args[:160],
                    weight=0.30,
                    check_class="heuristic",
                )
            )
    return findings


def _check_centered_card(sheet: Stylesheet) -> list[Finding]:
    """A full-viewport flex container centring a single card."""
    findings: list[Finding] = []
    for rule in sheet.rules:
        display = (rule.get("display") or "").lower()
        align = (rule.get("align-items") or "").lower()
        justify = (rule.get("justify-content") or "").lower()
        min_height = (rule.get("min-height") or "").strip()
        height = (rule.get("height") or "").strip()

        is_full_viewport = bool(_VH_RE.match(min_height) or _VH_RE.match(height))
        if (
            display in ("flex", "grid")
            and align in ("center", "centre")
            and justify in ("center", "centre")
            and is_full_viewport
        ):
            findings.append(
                Finding(
                    check_id="slop-centered-card",
                    label="full-viewport centred container",
                    severity="fail",
                    detail=(
                        f"selector {rule.selector!r} centres its content in a full viewport "
                        "-- the canonical 'single card on a gradient' shape"
                    ),
                    evidence=f"{rule.selector} {{ display:{display}; align-items:{align}; justify-content:{justify}; min-height:{min_height or height} }}",
                    weight=0.25,
                    check_class="heuristic",
                )
            )
    return findings


_CLASS_ATTR_RE = re.compile(r"\bclass\s*=\s*['\"]([^'\"]+)['\"]", re.IGNORECASE)
_VIOLET_UTILITY_RE = re.compile(
    r"\b(?:bg|text|from|to|via|border|ring)-(?:violet|purple|fuchsia|indigo)-\d{2,3}\b",
    re.IGNORECASE,
)
_GRADIENT_UTILITY_RE = re.compile(
    r"\bbg-gradient-(?:to-[a-z]+|radial|conic)\b", re.IGNORECASE
)
_SHADOW_UTILITY_RE = re.compile(r"\bshadow-(?:sm|md|lg|xl|2xl)\b", re.IGNORECASE)
_PILL_UTILITY_RE = re.compile(r"\brounded-full\b", re.IGNORECASE)
_FULL_VIEWPORT_UTILITIES = frozenset({"min-h-screen", "h-screen"})
_CENTERING_UTILITIES = frozenset({"flex", "grid", "items-center", "justify-center"})


def _check_utility_class_cliches(source: str) -> list[Finding]:
    """Spot catalogue cliches expressed as utility classes, not CSS rules.

    A CDN stylesheet hides the declarations from ``analyse_slop``.  The class
    names are still in the HTML and still say what the page is doing.  The
    finding ids deliberately reuse the catalogue ids, so an essence exemption
    applies identically to a hand-written gradient and to ``from-violet-600``.
    """
    findings: list[Finding] = []
    hits: dict[str, list[str]] = {}

    for match in _CLASS_ATTR_RE.finditer(source):
        raw = match.group(1)
        tokens = tuple(t.rsplit(":", 1)[-1] for t in raw.split())
        token_set = set(tokens)

        for token in tokens:
            if _VIOLET_UTILITY_RE.match(token):
                hits.setdefault("violet-saas-hex", []).append(token)
            if _GRADIENT_UTILITY_RE.match(token):
                hits.setdefault("gradient-hue", []).append(token)
            if _SHADOW_UTILITY_RE.match(token):
                hits.setdefault("floating-card-shadow", []).append(token)
            if _PILL_UTILITY_RE.match(token):
                hits.setdefault("pill-radius-everywhere", []).append(token)

        if _FULL_VIEWPORT_UTILITIES & token_set and _CENTERING_UTILITIES <= token_set:
            hits.setdefault("centered-card", []).append(raw)

    specs = (
        ("violet-saas-hex", "the violet SaaS accent", 0.30),
        ("gradient-hue", "gradient in the generic SaaS hue window", 0.30),
        ("centered-card", "full-viewport centred container", 0.25),
        ("floating-card-shadow", "uniform soft floating-card shadow", 0.20),
        ("pill-radius-everywhere", "fully-rounded pills on containers", 0.15),
    )
    for check_id, label, weight in specs:
        matched = hits.get(check_id)
        if not matched:
            continue
        findings.append(
            Finding(
                check_id=f"slop-{check_id}",
                label=label,
                severity="fail",
                detail=f"utility class {matched[0]!r} expresses a banned catalogue pattern",
                evidence=", ".join(dict.fromkeys(matched))[:160],
                weight=weight,
                check_class="heuristic",
            )
        )
    return findings


def _check_typography_system(
    sheet: Stylesheet, html: str, accidents: Accidents
) -> list[Finding]:
    """How many typefaces the document actually has, and whether they are slop."""
    findings: list[Finding] = []

    declared: list[str] = []
    for value in sheet.all_values("font-family"):
        declared.extend(_family_names(value))

    for match in _GOOGLE_FONT_RE.finditer(html):
        for param in match.group(1).split("&"):
            if param.startswith("family="):
                for family in param[len("family=") :].split("|"):
                    declared.append(_normalise_family(family.split(":")[0].replace("+", " ")))

    for match in _IMPORT_RE.finditer(html):
        url = match.group(1)
        for family in re.findall(r"family=([^&|:]+)", url):
            declared.append(_normalise_family(family.replace("+", " ")))

    distinct = sorted({d for d in declared if d})
    if not distinct:
        return findings

    banned = {f.lower() for f in (accidents.banned_fonts or BANNED_FONTS)}
    hits = [d for d in distinct if d in banned]
    if not hits:
        return findings

    only_generic = len(distinct) == 1
    weight = 0.35 if only_generic else min(0.30, 0.15 * len(hits))

    findings.append(
        Finding(
            check_id="slop-overused-font",
            label="overused typeface",
            severity="fail" if only_generic else "warn",
            detail=(
                f"{', '.join(hits)} "
                + (
                    "is the entire type system -- no pairing, no hierarchy, no voice"
                    if only_generic
                    else f"appears among {len(distinct)} declared families"
                )
            ),
            evidence=", ".join(distinct[:8]),
            weight=weight,
            check_class="heuristic",
        )
    )
    return findings


def _check_absolute_layout(sheet: Stylesheet) -> list[Finding]:
    rules = [r for r in sheet.rules if (r.get("position") or "").lower() == "absolute"]
    if len(rules) < 4:
        return []
    return [
        Finding(
            check_id="slop-absolute-layout",
            label="absolute positioning used as layout",
            severity="warn",
            detail=f"{len(rules)} rules position absolutely; layout by offset breaks at every other width",
            evidence=", ".join(r.selector for r in rules[:5]),
            weight=0.20,
            check_class="heuristic",
        )
    ]


def _check_font_size_soup(sheet: Stylesheet) -> list[Finding]:
    sizes: list[float] = []
    for value in sheet.all_values("font-size"):
        m = _FONT_SIZE_RE.match(f"font-size:{value}")
        if not m:
            continue
        number, unit = float(m.group(1)), m.group(2).lower()
        if unit == "px":
            sizes.append(number)
        elif unit in ("rem", "em"):
            sizes.append(number * 16.0)
        elif unit == "pt":
            sizes.append(number * 1.333)

    distinct = sorted(set(round(s, 1) for s in sizes))
    if len(distinct) < 7:
        return []

    # A modular scale has roughly constant ratios between neighbours.
    ratios = [distinct[i + 1] / distinct[i] for i in range(len(distinct) - 1) if distinct[i] > 0]
    spread = (max(ratios) - min(ratios)) if ratios else 0.0
    if spread < 0.18:
        return []  # a genuine scale, however many steps

    return [
        Finding(
            check_id="slop-font-size-soup",
            label="ad-hoc type sizes with no scale",
            severity="warn",
            detail=f"{len(distinct)} distinct sizes with neighbour ratios spanning {spread:.2f} -- chosen one at a time, not derived",
            evidence=", ".join(f"{s}px" for s in distinct[:10]),
            weight=0.20,
            check_class="heuristic",
        )
    ]


def _check_shadow_spam(sheet: Stylesheet) -> list[Finding]:
    shadows = sheet.all_values("box-shadow")
    meaningful = [s for s in shadows if "none" not in s.lower()]
    if len(meaningful) < 4:
        return []
    return [
        Finding(
            check_id="slop-shadow-spam",
            label="drop shadow on every surface",
            severity="warn",
            detail=f"{len(meaningful)} box-shadow declarations -- when everything floats, nothing does",
            weight=0.15,
            check_class="heuristic",
        )
    ]


_HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")


def _active_source(source: str) -> str:
    """Return only what a browser would parse: no HTML or CSS comments.

    A commented-out ``@media`` block documents an intention; it does not
    disable animation.  Both gates must read the active source.
    """
    return strip_comments(_HTML_COMMENT_RE.sub("", source))


def _has_declared_motion(sheet: Stylesheet) -> bool:
    """True only for real animation/transition values, not the guard's ``none``."""

    def meaningful(values: Sequence[str]) -> bool:
        return any(
            value.strip() and value.strip().lower().split()[0] != "none"
            for value in values
        )

    return meaningful(sheet.all_values("animation")) or meaningful(
        sheet.all_values("transition")
    )


def _check_reduced_motion(html: str, sheet: Stylesheet) -> list[Finding]:
    has_motion = _has_declared_motion(sheet)
    # The feature name alone is not a guard: `prefers-reduced-motion:
    # no-preference` contains the same substring and means the opposite.
    # Nor is a guard inside a comment something a browser will honour.
    has_guard = bool(
        re.search(
            r"prefers-reduced-motion\s*:\s*reduce", _active_source(html), re.IGNORECASE
        )
    )
    if has_motion and not has_guard:
        return [
            Finding(
                check_id="slop-no-reduced-motion",
                label="animation without prefers-reduced-motion",
                severity="warn",
                detail="the document animates but never honours the reduced-motion preference",
                weight=0.20,
                check_class="heuristic",
            )
        ]
    return []


def _check_viewport(html: str) -> list[Finding]:
    if re.search(r"<meta[^>]+name\s*=\s*['\"]viewport['\"]", html, re.IGNORECASE):
        return []
    return [
        Finding(
            check_id="slop-no-viewport-meta",
            label="missing viewport meta",
            severity="fail",
            detail="no <meta name=\"viewport\"> -- mobile browsers will render at 980px and scale down",
            weight=0.30,
            check_class="proof",
        )
    ]


def _check_duplicate_h1(elements: Sequence[Element]) -> list[Finding]:
    h1s = [e for e in elements if e.tag == "h1"]
    if len(h1s) <= 1:
        return []
    return [
        Finding(
            check_id="slop-duplicate-h1",
            label="more than one h1",
            severity="warn",
            detail=f"{len(h1s)} h1 elements; the document has no single subject",
            weight=0.10,
            check_class="heuristic",
        )
    ]


def _check_three_card_pattern(html: str, elements: Sequence[Element]) -> list[Finding]:
    """Three sibling blocks with the same class, each heading + paragraph."""
    card_classes: dict[str, int] = {}
    for el in elements:
        for cls in el.classes:
            if re.search(r"(card|feature|tile|panel|box)", cls, re.IGNORECASE):
                card_classes[cls] = card_classes.get(cls, 0) + 1

    for cls, count in card_classes.items():
        if count >= 3 and len({c for c in card_classes if card_classes[c] >= 3}) <= 2:
            return [
                Finding(
                    check_id="slop-card-trio",
                    label="repeated card trio",
                    severity="warn",
                    detail=f"{count} elements share the class {cls!r} -- the icon/title/paragraph row",
                    evidence=cls,
                    weight=0.15,
                    check_class="heuristic",
                )
            ]
    return []


def _check_palette_discipline(sheet: Stylesheet) -> list[Finding]:
    """Count distinct colours; a designed palette has few."""
    colours: set[str] = set()
    for rule in sheet.rules:
        for prop in ("color", "background", "background-color", "border-color", "fill", "stroke"):
            value = rule.get(prop)
            if not value:
                continue
            for token in _HEX_IN_VALUE_RE.findall(value):
                colours.add(token.lower())

    if len(colours) <= 8:
        return []
    return [
        Finding(
            check_id="slop-colour-sprawl",
            label="colour sprawl",
            severity="warn",
            detail=f"{len(colours)} distinct hex colours -- more than a palette, less than a system",
            evidence=", ".join(sorted(colours)[:12]),
            weight=0.15,
            check_class="heuristic",
        )
    ]


# ---------------------------------------------------------------------------
# Deep craft: a second gate after safety
# ---------------------------------------------------------------------------

_LIBRARY_PATTERNS: Mapping[str, str] = {
    "gsap": r"(?<![\w])gsap(?:[./@-]|['\"]|\b)",
    "scrolltrigger": r"\bscrolltrigger\b",
    "splittest": r"\bsplittext\b",
    "morphsvg": r"\bmorphsvg(?:plugin)?\b|\bmorphsvg(?:plugin)?",
    "drawsvg": r"\bdrawsvg(?:plugin)?\b|\bdrawsvg(?:plugin)?",
    "lenis": r"\blenis\b",
    "animejs": r"\banime(?:js|@|\.es\.js|\.min\.js)\b",
    "oklch": r"\boklch\s*\(",
    "three": r"\bthree(?:@|\.js|\.min\.js)\b|\bTHREE\.",
    "culori": r"\bculori\b",
    "canvas": r"<canvas\b",
    "webgl": r"\bwebgl\b",
    "clamp": r"\bclamp\s*\(",
    "modular_scale": r"--(?:type-step|tw-type-scale)\s*:\s*1\.(?:25|333|414|5)\b",
    "grid_subgrid": r"\bsubgrid\b",
}

_CUSTOM_GRAPHIC_RE = re.compile(
    r"<svg\b[^>]*>[\s\S]*?</svg>|<svg\b[^>]*/>|<canvas\b[^>]*>[\s\S]*?</canvas>",
    re.IGNORECASE,
)
_CLAMP_RE = re.compile(
    r"clamp\s*\(\s*([\d.]+)(rem|em|px)\s*,\s*[^,]+,\s*([\d.]+)(rem|em|px)\s*\)",
    re.IGNORECASE,
)
_MODULAR_SCALE_RE = re.compile(
    r"--(?:type-step|tw-type-scale)\s*:\s*1\.(?:25|333|414|5)\b", re.IGNORECASE
)
_GENERIC_CLASS_RE = re.compile(r"\b(card|feature|tile|panel|box)\b", re.IGNORECASE)

# Importing a library is not motion.  These are calls that actually drive a
# frame loop or a tween; a bare ``gsap.min.js`` script tag must not satisfy the
# kinetic gate.
_ACTIVE_MOTION_RE = re.compile(
    r"\bgsap\s*\.\s*(?:to|from|fromTo|timeline)\s*\("
    r"|\bScrollTrigger\s*\.\s*create\s*\("
    r"|\bnew\s+ScrollTrigger\s*\("
    r"|\bnew\s+Lenis\s*\("
    r"|\banime\s*(?:\s*\.\s*timeline)?\s*\("
    r"|\brequestAnimationFrame\s*\("
    r"|\.animate\s*\(",
    re.IGNORECASE,
)


def detect_craft_libraries(source: str) -> tuple[str, ...]:
    """Recognise a deliberate 2026 motion/colour stack without rewarding it.

    A CDN script is not proof of craft -- it is proof that the artifact is
    using a tool.  We still need the custom graphic, the hierarchy, and the
    absence of generic repetition below.  But a page that *does* use GSAP,
    Lenis, ``oklch()`` and a generative canvas should be read as such, not
    mistaken for an unstyled document with a few external links.
    """
    found = {
        name
        for name, pattern in _LIBRARY_PATTERNS.items()
        if re.search(pattern, source, re.IGNORECASE)
    }
    return tuple(sorted(found))


def _has_custom_graphic(source: str) -> bool:
    return bool(_CUSTOM_GRAPHIC_RE.search(source))


def _has_kinetic_motion(
    source: str, sheet: Stylesheet, libraries: Sequence[str]
) -> bool:
    active = _active_source(source)
    has_guard = bool(
        re.search(
            r"prefers-reduced-motion\s*:\s*reduce", active, re.IGNORECASE
        )
    )
    if not has_guard:
        return False
    # A CDN reference only says a tool is available.  Credit motion when the
    # page actually calls it, or when the stylesheet itself animates.
    has_library_motion = bool(_ACTIVE_MOTION_RE.search(active))
    has_css_motion = _has_declared_motion(sheet) or bool(
        re.search(r"@keyframes\b", sheet.raw, re.IGNORECASE)
    )
    return has_library_motion or has_css_motion


def _has_typographic_hierarchy(source: str, sheet: Stylesheet) -> bool:
    css = f"{sheet.raw}\n{source}"
    modular = bool(_MODULAR_SCALE_RE.search(css))
    dramatic = False
    for low, low_unit, high, high_unit in _CLAMP_RE.findall(css):
        if low_unit.lower() != high_unit.lower():
            continue
        lo = float(low)
        hi = float(high)
        if hi >= 3.5 and hi - lo >= 2.0:
            dramatic = True
            break
    return modular and dramatic


def _has_no_generic_repetition(
    source: str, elements: Sequence[Element], slop: SlopAnalysis | None
) -> bool:
    if re.search(r"\blorem\s+ipsum\b", source, re.IGNORECASE):
        return False
    if slop is not None and "card-trio" in slop.triggered_ids:
        return False

    counts: Counter[str] = Counter()
    for element in elements:
        for cls in element.classes:
            if _GENERIC_CLASS_RE.search(cls):
                counts[cls] += 1
    return not any(count >= 3 for count in counts.values())


def analyse_craft(
    source: str,
    *,
    sheet: Stylesheet | None = None,
    elements: Sequence[Element] | None = None,
    slop: SlopAnalysis | None = None,
) -> CraftAnalysis:
    """Judge whether an artifact was *made*, not merely found safe."""
    sheet = sheet or parse_stylesheet(source)
    elements = tuple(elements) if elements is not None else extract_elements(source)
    slop = slop or analyse_slop(
        source, accidents=BASELINE_ACCIDENTS, sheet=sheet, elements=elements
    )
    libraries = detect_craft_libraries(source)

    checks = {
        "custom_graphic": _has_custom_graphic(source),
        "kinetic_motion": _has_kinetic_motion(source, sheet, libraries),
        "typographic_hierarchy": _has_typographic_hierarchy(source, sheet),
        "no_generic_repetition": _has_no_generic_repetition(source, elements, slop),
    }
    missing = tuple(name for name in CRAFT_CHECKS if not checks[name])
    score = round(sum(1 for ok in checks.values() if ok) / len(CRAFT_CHECKS), 4)
    findings = FindingSet(
        tuple(
            Finding(
                check_id=f"craft-{name}",
                label=f"craft signal: {name}",
                severity="info" if checks[name] else "warn",
                detail=(
                    "present"
                    if checks[name]
                    else "missing -- safety alone does not make an artifact good"
                ),
                check_class="heuristic",
            )
            for name in CRAFT_CHECKS
        )
    )
    return CraftAnalysis(
        checks=checks,
        score=score,
        passed=all(checks.values()),
        missing=missing,
        libraries=libraries,
        findings=findings,
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def analyse_slop(
    source: str,
    *,
    accidents: Accidents,
    sheet: Stylesheet | None = None,
    elements: Sequence[Element] | None = None,
    essence: Essence | None = None,
) -> SlopAnalysis:
    """Score an artifact against the accident catalogue.

    ``essence`` may explicitly permit a narrow set of domain-required styles.
    Those hits stay visible as ``info`` findings but do not contribute to the
    slop score, do not count as active triggers, and cannot cause ``Cat(a)``.
    """
    sheet = sheet or parse_stylesheet(source)
    elements = tuple(elements) if elements is not None else extract_elements(source)
    text = decode_char_refs(strip_comments(source))
    exempted_ids = essence_exempted_slop_ids(
        essence,
        banned_hue_ranges=accidents.banned_hue_ranges or BANNED_HUE_RANGES,
    )

    findings: list[Finding] = []
    triggered: set[str] = set()
    score = 0.0

    # -- catalogue regexes ------------------------------------------------
    for pattern in accidents.banned_patterns:
        try:
            compiled = pattern.compile()
        except re.error:
            continue
        matches = compiled.findall(text)
        if not matches:
            continue
        count = len(matches)
        exempted = pattern.pattern_id in exempted_ids
        if exempted:
            findings.append(
                Finding(
                    check_id=f"slop-{pattern.pattern_id}",
                    label=pattern.label,
                    severity="info",
                    detail=f"permitted by essence: {pattern.rationale or pattern.label}",
                    evidence=f"{count} match(es); exempted",
                    weight=pattern.weight,
                    check_class="heuristic",
                )
            )
            continue
        triggered.add(pattern.pattern_id)
        score += pattern.weight
        findings.append(
            Finding(
                check_id=f"slop-{pattern.pattern_id}",
                label=pattern.label,
                severity="catastrophe" if pattern.fatal else "fail",
                detail=pattern.rationale or pattern.label,
                evidence=f"{count} match(es)",
                weight=pattern.weight,
                check_class="heuristic",
            )
        )

    # -- programmatic -----------------------------------------------------
    programmatic = [
        *_check_gradient_hues(sheet.raw, accidents),
        *_check_centered_card(sheet),
        *_check_utility_class_cliches(source),
        *_check_typography_system(sheet, source, accidents),
        *_check_absolute_layout(sheet),
        *_check_font_size_soup(sheet),
        *_check_shadow_spam(sheet),
        *_check_reduced_motion(source, sheet),
        *_check_viewport(source),
        *_check_duplicate_h1(elements),
        *_check_three_card_pattern(source, elements),
        *_check_palette_discipline(sheet),
    ]
    for finding in programmatic:
        check_id = finding.check_id.removeprefix("slop-")
        if check_id in exempted_ids:
            findings.append(
                replace(
                    finding,
                    severity="info",
                    detail=f"permitted by essence: {finding.detail}",
                    evidence=(finding.evidence or "") + "; exempted",
                )
            )
            continue
        triggered.add(check_id)
        score += finding.weight
        findings.append(finding)

    # Cap the score at 1.0 so it reads as a proportion of a whole.
    score = min(1.0, round(score, 4))
    is_catastrophic = score >= SLOP_CATASTROPHE_THRESHOLD

    return SlopAnalysis(
        findings=FindingSet(tuple(findings)),
        score=score,
        triggered_ids=frozenset(triggered),
        is_catastrophic=is_catastrophic,
        exempted_ids=exempted_ids,
    )
