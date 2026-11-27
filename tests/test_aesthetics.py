"""Computational aesthetics: safety is not the same as visual composition."""

from __future__ import annotations

import pytest

from tawatur.checks.aesthetics import (
    _accent_score,
    _font_size_px,
    _kinetic_score,
    analyse_aesthetics,
)
from tawatur.checks.css import parse_stylesheet
from tawatur.fallback import build_minimal_ui
from tawatur.lattice import Grade
from tawatur.verifier import BurhanVerifier

from conftest import make_essence
from test_deep_craft import DEEP_CRAFT_HTML


STERILE_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Notes</title><style>
*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; color: #111111; background: #ffffff; font-size: 1rem; line-height: 1.6; }
h1 { font-size: 2rem; }
@media (min-width: 40em) { body { padding: 1rem; } }
</style></head><body><h1>Notes</h1><p>One plain note.</p></body></html>
"""


def test_sterile_page_has_low_complexity_and_fails_the_gate():
    analysis = analyse_aesthetics(STERILE_HTML)
    assert analysis.passed is False
    assert analysis.checks["sufficient_complexity"] is False
    assert analysis.complexity < 0.35
    assert analysis.m > 3.0
    assert any(
        f.detail == "Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)"
        for f in analysis.findings
    )


def test_rich_balanced_page_passes_the_gate():
    analysis = analyse_aesthetics(DEEP_CRAFT_HTML)
    assert analysis.passed is True
    assert 0.8 <= analysis.m <= 3.0
    assert analysis.complexity >= 0.35
    assert analysis.hierarchy_ratio >= 2.0
    assert all(analysis.checks.values())


MEDIA_ONLY_SPACING_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><style>
body { margin: 0; font-size: 1rem; }
@media (min-width: 40em) { body { padding: 4rem; } }
</style></head><body><p>""" + ("word " * 40) + """</p></body></html>
"""

GUARD_ONLY_CSS = "@media (prefers-reduced-motion: reduce) { .x { animation: none; } }"
REAL_MOTION_CSS = (
    "@keyframes fade { from { opacity: 0 } to { opacity: 1 } }\n"
    ".x { animation: fade 1s; }\n" + GUARD_ONLY_CSS
)
MOTION_FLOOR_HTML = STERILE_HTML.replace(
    "color: #111111; background: #ffffff;",
    "color: #D93A2B; background: #ffffff;",
).replace("</style>", REAL_MOTION_CSS + "\n</style>")


def test_cdn_only_and_commented_motion_do_not_raise_complexity():
    # Direct component checks: real motion scores, a script URL does not.
    assert _accent_score(parse_stylesheet(MOTION_FLOOR_HTML)) == 1.0
    assert _kinetic_score(MOTION_FLOOR_HTML, parse_stylesheet(MOTION_FLOOR_HTML)) == 1.0
    assert analyse_aesthetics(MOTION_FLOOR_HTML).checks["sufficient_complexity"] is True

    cdn = MOTION_FLOOR_HTML.replace(REAL_MOTION_CSS, GUARD_ONLY_CSS).replace(
        "</head>",
        '<script src="https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/gsap.min.js"></script></head>',
    )
    assert _kinetic_score(cdn, parse_stylesheet(cdn)) == 0.0
    assert analyse_aesthetics(cdn).checks["sufficient_complexity"] is False

    commented = MOTION_FLOOR_HTML.replace(REAL_MOTION_CSS, "/* " + GUARD_ONLY_CSS + " */")
    assert _kinetic_score(commented, parse_stylesheet(commented)) == 0.0
    assert analyse_aesthetics(commented).checks["sufficient_complexity"] is False


def test_cramped_and_empty_pages_fail_balance():
    cramped = STERILE_HTML.replace("One plain note.", "word " * 400)
    empty = STERILE_HTML.replace("One plain note.", "Hi").replace(
        "padding: 1rem;", "padding: 400px;"
    )
    assert analyse_aesthetics(cramped).checks["not_cramped"] is False
    assert analyse_aesthetics(empty).checks["not_empty"] is False


def test_sterile_page_is_downgraded_to_z_with_exact_finding():
    result = BurhanVerifier().verify(STERILE_HTML, make_essence())
    assert result.grade is Grade.Z
    assert result.is_catastrophic is False
    assert result.safety.passed is True
    assert result.aesthetics.passed is False
    assert any(
        f.detail == "Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)"
        for f in result.findings
    )


def test_rich_page_earns_y_with_all_three_verdicts():
    result = BurhanVerifier().verify(DEEP_CRAFT_HTML, make_essence())
    assert result.grade is Grade.Y, result.summary()
    assert result.safety.passed is True
    assert result.craft.passed is True
    assert result.aesthetics.passed is True
    assert result.metrics["aesthetic_m"] >= 0.8


def test_responsive_spacing_overrides_are_not_added():
    analysis = analyse_aesthetics(build_minimal_ui(make_essence()))
    assert analysis.checks["not_empty"] is True
    assert analysis.whitespace_ratio <= 0.55


def test_compound_class_selector_resolves_hierarchy():
    html = STERILE_HTML.replace(
        "h1 { font-size: 2rem; }", "h1.headline { font-size: 2.5rem; }"
    ).replace("<h1>Notes</h1>", '<h1 class="headline">Notes</h1>')
    analysis = analyse_aesthetics(html)
    assert analysis.hierarchy_ratio == pytest.approx(2.5)
    assert analysis.checks["strong_hierarchy"] is True


def test_id_selector_resolves_hierarchy():
    html = STERILE_HTML.replace(
        "h1 { font-size: 2rem; }", "#hero { font-size: 2.5rem; }"
    ).replace("<h1>Notes</h1>", '<h1 id="hero">Notes</h1>')
    analysis = analyse_aesthetics(html)
    assert analysis.hierarchy_ratio == pytest.approx(2.5)
    assert analysis.checks["strong_hierarchy"] is True


def test_subthreshold_composite_hierarchy_does_not_default_to_two():
    html = (
        DEEP_CRAFT_HTML.replace(
            "font-size: clamp(2.5rem, 8vw, 6rem);", "font-size: 1.5rem;", 1
        )
        .replace("  h1 {", "  h1.headline {", 1)
        .replace("<h1>Signal register</h1>", '<h1 class="headline">Signal register</h1>', 1)
    )
    analysis = analyse_aesthetics(html)
    assert analysis.hierarchy_ratio == pytest.approx(1.5)
    assert analysis.checks["strong_hierarchy"] is False

    result = BurhanVerifier().verify(html, make_essence())
    assert result.grade is Grade.Z, result.summary()
    assert result.aesthetics.passed is False


def test_media_only_spacing_does_not_inflate_whitespace():
    analysis = analyse_aesthetics(MEDIA_ONLY_SPACING_HTML)
    assert analysis.whitespace_ratio == pytest.approx(0.0)
    assert analysis.checks["not_cramped"] is False


def test_calc_font_sizes_are_evaluated():
    assert _font_size_px("calc(1rem * 1.333)") == pytest.approx(21.328)
    assert _font_size_px("calc(1rem + 0.5rem)") == pytest.approx(24.0)
    assert _font_size_px(
        "calc(1rem * var(--type-step))", variables={"--type-step": "1.333"}
    ) == pytest.approx(21.328)
