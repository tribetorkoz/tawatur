"""Regressions for the independent review of the three production fixes."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from tawatur.abstractor import DECOMPOSITION_SCHEMA, EssenceAccidentDecomposer
from tawatur.checks import browser as browser_module
from tawatur.checks.contrast import contrast_ratio
from tawatur.checks.css import parse_stylesheet
from tawatur.llm_adapter import ScriptedAdapter
from tawatur.numerics.stats import assertions_needed, max_achievable_lcb
from tawatur.types import Stakes
from tawatur.verifier import BurhanVerifier, Grade, uses_external_css

from conftest import make_essence


class _FakeBrowser:
    browser = "chromium"

    def __init__(self, measurements) -> None:
        self.measurements = measurements

    @classmethod
    def available(cls) -> bool:
        return True

    def measure(self, html: str, *, viewports=()):
        return self.measurements


def _page_with_external_css(style: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Measured page</title>
<link rel="stylesheet" href="https://cdn.tailwindcss.com/app.css">
<style>{style}</style>
</head>
<body><main><h1>Status</h1><p class="lede">All systems nominal.</p></main></body>
</html>
"""


def _measurements(color: str = "#111111", background: str = "#ffffff", font: str = "Serif"):
    from tawatur.checks.browser import (
        BrowserMeasurements,
        RenderedTextPair,
        ViewportMeasurement,
    )

    return BrowserMeasurements(
        viewports=(
            ViewportMeasurement(375, 812, 375, 375, 0),
            ViewportMeasurement(1280, 800, 1280, 1280, 0),
        ),
        text_pairs=(
            RenderedTextPair(
                selector="p",
                text="rendered by tailwind",
                color=color,
                background=background,
                background_from="body",
                font_family=font,
                font_size_px=16.0,
                font_weight=400,
            ),
        ),
        tap_targets=(),
    )


# --- browser-primary contrast ------------------------------------------------


def test_browser_primary_body_contrast_below_stakes_floor_is_bot(clean_html):
    high = make_essence(stakes=Stakes.HIGH)
    measurements = _measurements(color="#777777", background="#ffffff")
    result = BurhanVerifier(browser=_FakeBrowser(measurements)).verify(
        _page_with_external_css(".lede { color: #111111; background: #ffffff; }"), high
    )

    assert result.browser_primary is True
    assert contrast_ratio("#777777", "#ffffff") < high.stakes.min_contrast
    assert any(i.check_id == "contrast-body" and not i.passed for i in result.invariants)
    assert result.grade is Grade.BOT, result.summary()


# --- per-viewport computed styles -------------------------------------------


def test_browser_keeps_computed_styles_for_every_viewport():
    collector = getattr(browser_module, "collect_viewport_styles", None)
    assert collector is not None, "computed styles must be captured per viewport"

    small = collector(
        {
            "textPairs": [
                {
                    "selector": "p",
                    "text": "mobile",
                    "color": "#111111",
                    "background": "#ffffff",
                    "background_from": "body",
                    "font_family": "Serif",
                    "font_size_px": 16,
                    "font_weight": 400,
                }
            ],
            "tapTargets": [],
            "backgroundImages": [],
        },
        375,
    )
    large = collector(
        {
            "textPairs": [
                {
                    "selector": "p",
                    "text": "desktop",
                    "color": "#777777",
                    "background": "#ffffff",
                    "background_from": "body",
                    "font_family": "Serif",
                    "font_size_px": 16,
                    "font_weight": 400,
                }
            ],
            "tapTargets": [],
            "backgroundImages": [],
        },
        1280,
    )

    assert (small.width, large.width) == (375, 1280)
    assert small.text_pairs[0].color == "#111111"
    assert large.text_pairs[0].color == "#777777"


# --- confidence trials -------------------------------------------------------


def test_font_family_observation_does_not_create_a_free_assertion():
    with_font = BurhanVerifier(browser=_FakeBrowser(_measurements(font="Inter"))).verify(
        _page_with_external_css(), make_essence()
    )
    without_font = BurhanVerifier(browser=_FakeBrowser(_measurements(font=""))).verify(
        _page_with_external_css(), make_essence()
    )

    assert with_font.assertions_total == without_font.assertions_total


# --- Tailwind utility cliches ------------------------------------------------


TAILWIND_SLOP_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Next generation workflow</title>
<link rel="stylesheet" href="https://cdn.tailwindcss.com/app.css">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;700" rel="stylesheet">
</head>
<body>
<main class="min-h-screen flex items-center justify-center bg-gradient-to-r from-violet-600 to-fuchsia-500">
  <div class="rounded-2xl p-8 shadow-xl">
    <h1>Empower your workflow</h1>
    <p>A calm, dependable place to work.</p>
  </div>
</main>
</body>
</html>
"""


def test_tailwind_utility_cliches_cannot_hide_behind_a_clean_browser():
    result = BurhanVerifier(browser=_FakeBrowser(_measurements())).verify(
        TAILWIND_SLOP_PAGE, make_essence()
    )

    assert result.slop_score >= 0.75, result.summary()
    assert result.grade is Grade.BOT, result.summary()


# --- range-aware essence exemptions -----------------------------------------


GREEN_ALLOWED_VIOLET_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Clinical dashboard</title>
<style>
body { min-height: 100vh; display: flex; align-items: center; justify-content: center;
       background: linear-gradient(135deg, #8b5cf6 0%, #22c55e 100%); }
</style>
</head>
<body><main><h1>Patient overview</h1></main></body>
</html>
"""


def test_green_hue_permission_does_not_exempt_violet_gradient():
    from tawatur.checks.slop import analyse_slop
    from tawatur.catalogue import BASELINE_ACCIDENTS

    essence = replace(
        make_essence(domain="medical"),
        allow_symmetry=True,
        allowed_hue_ranges=((100.0, 140.0),),
        domain_tags=("medical",),
    )
    analysis = analyse_slop(GREEN_ALLOWED_VIOLET_HTML, accidents=BASELINE_ACCIDENTS, essence=essence)

    assert "violet-saas-hex" in analysis.triggered_ids
    assert "gradient-hue" in analysis.triggered_ids
    assert "violet-saas-hex" not in analysis.exempted_ids
    assert "gradient-hue" not in analysis.exempted_ids


# --- essence fields reach the real pipeline ----------------------------------


def test_llm_schema_exposes_explicit_style_permissions():
    properties = DECOMPOSITION_SCHEMA["properties"]["essence"]["properties"]
    assert "allow_symmetry" in properties
    assert "allowed_hue_ranges" in properties
    assert "domain_tags" in properties


def test_llm_path_parses_explicit_style_permissions():
    payload = {
        "essence": {
            "statement": "A clinical dashboard for nurses.",
            "functional_constraints": ["show current status"],
            "emotional_tone": ["calm"],
            "target_domain": "healthcare",
            "audience": "nurses",
            "stakes": "high",
            "illah": ["glanceability", "trust"],
            "forbidden": [],
            "allow_symmetry": True,
            "allowed_hue_ranges": [[100.0, 140.0]],
            "domain_tags": ["medical", "dashboard"],
        },
        "accidents": {
            "surface_cliches": [],
            "banned_fonts": ["Inter"],
            "banned_layouts": [],
        },
    }
    adapter = ScriptedAdapter([json.dumps(payload)])
    essence, _ = EssenceAccidentDecomposer(adapter).decompose("a clinical dashboard")

    assert essence.allow_symmetry is True
    assert essence.allowed_hue_ranges == ((100.0, 140.0),)
    assert essence.domain_tags == ("medical", "dashboard")


def test_heuristic_path_infers_domain_tags_and_explicit_style_permissions():
    essence, _ = EssenceAccidentDecomposer().decompose(
        "a medical dashboard with a symmetric layout and a green palette"
    )

    assert "medical" in essence.domain_tags
    assert "dashboard" in essence.domain_tags
    assert essence.allow_symmetry is True
    assert any(low <= 120.0 <= high for low, high in essence.allowed_hue_ranges)


# --- Bayesian reachability for non-unit priors -------------------------------


def test_bayesian_ceiling_uses_the_full_posterior_for_non_unit_prior():
    ceiling = max_achievable_lcb(
        6, 0.05, method="bayesian_beta", prior_alpha=2.0, prior_beta=2.0
    )
    assert ceiling == pytest.approx(0.5708644529681806, abs=1e-6)
    assert ceiling != pytest.approx(0.05 ** (1 / 8), abs=1e-3)


def test_assertions_needed_inverts_the_non_unit_prior_ceiling():
    needed = assertions_needed(
        0.57, 0.05, method="bayesian_beta", prior_alpha=2.0, prior_beta=2.0
    )
    ceiling = max_achievable_lcb(
        needed, 0.05, method="bayesian_beta", prior_alpha=2.0, prior_beta=2.0
    )
    assert ceiling == pytest.approx(0.57, abs=1e-6)


# --- external CSS detection and metrics --------------------------------------


def test_external_css_detection_covers_preload_import_and_comments():
    cases = (
        '<link rel="preload" as="style" href="/theme.css">',
        '<style>@import url("/theme.css");</style>',
        '<!-- <style> --><div class="p-4 bg-white">Cards</div>',
    )
    for source in cases:
        assert uses_external_css(source, parse_stylesheet(source)) is True, source


def test_browser_primary_metrics_report_the_measured_contrast():
    result = BurhanVerifier(
        browser=_FakeBrowser(_measurements(color="#777777", background="#ffffff"))
    ).verify(_page_with_external_css(".lede { color: #111111; background: #ffffff; }"), make_essence())

    assert result.metrics["worst_contrast"] == pytest.approx(
        contrast_ratio("#777777", "#ffffff"), abs=1e-6
    )
    assert result.metrics["contrast_pairs"] >= 1.0


def test_invalid_interval_method_fails_at_construction():
    with pytest.raises(ValueError):
        BurhanVerifier(interval_method="hand-wavy")
