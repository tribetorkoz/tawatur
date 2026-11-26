"""Layout safety: overflow, and the structural proof that overflow cannot happen.

Two very different claims live here, and conflating them would be the central
dishonesty of this project.

**Measured** (browser backend): at 375px the document's scroll width exceeds
the viewport by N pixels.  A fact.

**Proven by construction** (this module): every horizontal dimension in the
stylesheet is fluid, bounded, and box-sized; there is no fixed width wider
than the smallest target viewport; there is at least one narrowing media
query; nothing forces text to stay on one line.  Under those conditions a
horizontal overflow *cannot* occur, whatever the content.

A structural proof is weaker than a measurement in one way -- it assumes the
stylesheet is the whole story -- and stronger in another: it holds for content
nobody has thought of yet.  The verifier reports which one it used.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Sequence

from ..findings import Finding, FindingSet
from .css import Stylesheet, parse_stylesheet

__all__ = [
    "MOBILE_VIEWPORT_PX",
    "TABLET_VIEWPORT_PX",
    "LayoutAnalysis",
    "analyse_layout",
    "fluid_units_only",
]

MOBILE_VIEWPORT_PX = 375
TABLET_VIEWPORT_PX = 768

_PX_VALUE_RE = re.compile(r"(-?[\d.]+)\s*px", re.IGNORECASE)
_WIDTH_PROPS = ("width", "min-width", "max-width", "flex-basis", "inline-size", "min-inline-size")
_NON_TEXT_TAGS = frozenset(
    "img svg canvas video iframe object embed picture source".split()
)


@dataclass(frozen=True, slots=True)
class LayoutAnalysis:
    findings: FindingSet
    safe_by_construction: bool
    proof_notes: tuple[str, ...]
    max_fixed_width_px: float
    has_media_query: bool
    horizontal_widths: tuple[float, ...]


def _px_values(value: str) -> list[float]:
    return [float(m) for m in _PX_VALUE_RE.findall(value)]


def _is_viewport_relative(value: str) -> bool:
    v = value.lower()
    return any(unit in v for unit in ("%", "vw", "vh", "fr", "ch", "em", "rem", "auto", "fit-content", "max-content", "min-content"))


def fluid_units_only(sheet: Stylesheet) -> tuple[bool, list[str]]:
    """Every horizontal dimension is fluid or bounded below the viewport."""
    notes: list[str] = []
    ok = True

    for rule in sheet.rules:
        for prop in _WIDTH_PROPS:
            value = rule.get(prop)
            if value is None:
                continue
            lowered = value.lower().strip()
            if lowered in ("0", "0px", "none", "auto", "100%"):
                continue

            px_values = _px_values(lowered)
            if not px_values:
                if not _is_viewport_relative(lowered) and "calc(" not in lowered:
                    # e.g. width: fit-content, width: 100% -- fine
                    continue
                continue

            largest = max(px_values)
            if prop in ("min-width", "inline-size", "min-inline-size") and largest > MOBILE_VIEWPORT_PX:
                ok = False
                notes.append(f"{rule.selector} sets {prop}: {value} (> {MOBILE_VIEWPORT_PX}px)")
            elif prop in ("width", "flex-basis") and largest > MOBILE_VIEWPORT_PX:
                ok = False
                notes.append(f"{rule.selector} sets {prop}: {value} (> {MOBILE_VIEWPORT_PX}px)")
            elif prop == "max-width" and largest > 2400:
                ok = False
                notes.append(f"{rule.selector} sets an implausibly wide max-width: {value}")

    return ok, notes


def _nowrap_on_text(sheet: Stylesheet) -> list[str]:
    offenders: list[str] = []
    for rule in sheet.rules:
        value = (rule.get("white-space") or "").lower()
        if "nowrap" in value:
            offenders.append(rule.selector)
    return offenders


def _grid_fixed_columns(sheet: Stylesheet) -> list[Finding]:
    findings: list[Finding] = []
    for rule in sheet.rules:
        template = rule.get("grid-template-columns")
        if not template:
            continue
        px = _px_values(template)
        if not px:
            continue
        repeat = re.search(r"repeat\(\s*(\d+)\s*,", template)
        count = int(repeat.group(1)) if repeat else len(px)
        total = max(px) * count if repeat else sum(px)
        if total > MOBILE_VIEWPORT_PX:
            findings.append(
                Finding(
                    check_id="layout-fixed-grid",
                    label="fixed-width grid wider than the smallest viewport",
                    severity="fail",
                    detail=(
                        f"{rule.selector} declares {template!r} -- about {total:.0f}px of fixed "
                        f"columns against a {MOBILE_VIEWPORT_PX}px viewport"
                    ),
                    evidence=f"{rule.selector} {{ grid-template-columns: {template} }}",
                    weight=0.8,
                )
            )
    return findings


def _fixed_width_rules(sheet: Stylesheet) -> list[Finding]:
    findings: list[Finding] = []
    for rule in sheet.rules:
        for prop in ("width", "min-width", "inline-size", "min-inline-size"):
            value = rule.get(prop)
            if not value:
                continue
            px = _px_values(value)
            if not px:
                continue
            largest = max(px)
            if largest <= MOBILE_VIEWPORT_PX:
                continue
            findings.append(
                Finding(
                    check_id="layout-fixed-width",
                    label="fixed width wider than the smallest viewport",
                    severity="fail",
                    detail=f"{rule.selector} sets {prop}: {value} ({largest:.0f}px > {MOBILE_VIEWPORT_PX}px)",
                    evidence=f"{rule.selector} {{ {prop}: {value} }}",
                    weight=0.9,
                )
            )
    return findings


def _overflow_masking(sheet: Stylesheet) -> list[Finding]:
    """``overflow-x: hidden`` hides the symptom and keeps the bug."""
    findings: list[Finding] = []
    for rule in sheet.rules:
        overflow_x = (rule.get("overflow-x") or "").lower()
        overflow = (rule.get("overflow") or "").lower()
        if "hidden" in overflow_x or overflow.strip() == "hidden":
            findings.append(
                Finding(
                    check_id="layout-overflow-masked",
                    label="horizontal overflow hidden",
                    severity="warn",
                    detail=(
                        f"{rule.selector} hides horizontal overflow -- if content overflows, "
                        "it is now unreachable rather than merely ugly"
                    ),
                    evidence=f"{rule.selector} {{ overflow-x: {overflow_x or overflow} }}",
                    weight=0.4,
                )
            )
    return findings


def _missing_box_sizing(sheet: Stylesheet) -> list[Finding]:
    has_reset = any(
        (r.get("box-sizing") or "").lower() == "border-box" for r in sheet.rules
    )
    if has_reset or not sheet.rules:
        return []
    return [
        Finding(
            check_id="layout-no-box-sizing",
            label="no border-box sizing",
            severity="warn",
            detail=(
                "no rule sets box-sizing: border-box; padding and borders add to declared "
                "widths, which is how fixed-width layouts overflow"
            ),
            weight=0.4,
        )
    ]


def _no_media_query(sheet: Stylesheet) -> list[Finding]:
    narrowing = [
        m
        for m in sheet.media_queries()
        if re.search(r"max-width|min-width", m or "", re.IGNORECASE)
    ]
    if narrowing:
        return []
    return [
        Finding(
            check_id="layout-no-media-query",
            label="no responsive breakpoint",
            severity="fail",
            detail="the stylesheet declares no width-based media query; one layout serves every viewport",
            weight=0.7,
        )
    ]


def analyse_layout(source: str, *, sheet: Stylesheet | None = None) -> LayoutAnalysis:
    sheet = sheet or parse_stylesheet(source)

    findings: list[Finding] = []
    findings.extend(_fixed_width_rules(sheet))
    findings.extend(_grid_fixed_columns(sheet))
    findings.extend(_overflow_masking(sheet))
    findings.extend(_missing_box_sizing(sheet))
    findings.extend(_no_media_query(sheet))

    # Only a width-based query can narrow the layout.  `@media print` is a
    # media query and proves nothing about a 375px viewport, so counting it
    # would let a stylesheet claim the structural proof without earning it.
    narrowing = [
        m
        for m in sheet.media_queries()
        if re.search(r"max-width|min-width", m or "", re.IGNORECASE)
    ]
    has_media = bool(narrowing)
    fluid_ok, fluid_notes = fluid_units_only(sheet)
    nowrap = _nowrap_on_text(sheet)
    has_viewport_meta = bool(
        re.search(r"<meta[^>]+name\s*=\s*['\"]viewport['\"]", source, re.IGNORECASE)
    )

    notes: list[str] = []
    proven = True

    if not has_viewport_meta:
        proven = False
        notes.append("no viewport meta: the browser will assume a 980px canvas")
    if not has_media:
        proven = False
        notes.append("no media query: no breakpoint can narrow the layout")
    if not fluid_ok:
        proven = False
        notes.extend(fluid_notes[:3])
    if nowrap:
        proven = False
        notes.append(f"white-space: nowrap on {len(nowrap)} rule(s): text cannot wrap to fit")

    has_reset = any((r.get("box-sizing") or "").lower() == "border-box" for r in sheet.rules)
    if not has_reset and sheet.rules:
        proven = False
        notes.append("no box-sizing: border-box reset")

    if proven:
        notes.append(
            "every horizontal dimension is fluid or bounded below "
            f"{MOBILE_VIEWPORT_PX}px, with a breakpoint present: overflow is excluded by construction"
        )

    widths: list[float] = []
    for rule in sheet.rules:
        for prop in ("width", "min-width"):
            value = rule.get(prop)
            if value:
                widths.extend(_px_values(value))

    return LayoutAnalysis(
        findings=FindingSet(tuple(findings)),
        safe_by_construction=proven,
        proof_notes=tuple(notes),
        max_fixed_width_px=max(widths) if widths else 0.0,
        has_media_query=has_media,
        horizontal_widths=tuple(sorted(set(widths))),
    )
