"""System 2 Deep Craft: safety is necessary, craft is also necessary.

A page can be perfectly safe and still be garbage. The verifier must say so:
``Grade.Y`` is reserved for artifacts that are both mathematically safe and
deliberately made.
"""

from __future__ import annotations

import re

import pytest

from tawatur.catalogue import BASELINE_ACCIDENTS
from tawatur.checks.browser import (
    BrowserMeasurements,
    BrowserUnavailable,
    ViewportMeasurement,
)
from tawatur.checks.css import extract_elements, parse_stylesheet
from tawatur.checks.slop import analyse_craft, analyse_slop, detect_craft_libraries
from tawatur.fallback import build_minimal_ui
from tawatur.lattice import Grade
from tawatur.verifier import BurhanVerifier

from conftest import make_essence


DEEP_CRAFT_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Signal register — June operations</title>
<style>
  :root {
    --paper: #F4F1EA;
    --ink: #141414;
    --accent: #D93A2B;
    --rule: #B9B3A6;
    --type-step: 1.333;
    --accent-oklch: oklch(0.58 0.19 28);
  }
  *, *::before, *::after { box-sizing: border-box; }
  html { background: var(--paper); }
  body {
    margin: 0;
    background: var(--paper);
    color: var(--ink);
    font-family: "Archivo", "Helvetica Neue", sans-serif;
    font-size: 1rem;
    line-height: 1.6;
  }
  :focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; }
  .sheet { max-width: 64rem; margin: 0 auto; padding: 2rem 1.5rem 4rem; }
  .masthead {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 0.382fr);
    gap: 1.5rem;
    border-bottom: 2px solid var(--rule);
  }
  h1 {
    margin: 0;
    font-family: "Bodoni Moda", Georgia, serif;
    font-size: clamp(2.5rem, 8vw, 6rem);
    line-height: 0.96;
    letter-spacing: -0.04em;
    font-weight: 500;
    overflow-wrap: break-word;
  }
  h2 {
    margin: 0 0 0.5rem;
    font-size: calc(1rem * var(--type-step));
    line-height: 1.2;
  }
  p { margin: 0 0 1rem; overflow-wrap: break-word; }
  .eyebrow {
    margin: 0;
    font-size: calc(1rem / var(--type-step));
    letter-spacing: 0.12em;
    text-transform: uppercase;
  }
  .diagram { width: 100%; height: auto; display: block; }
  .canvas { width: 100%; height: 10rem; display: block; }
  .accent-rule { border-top: 3px solid var(--accent); }
  .chart { transition: stroke 200ms ease; }
  @keyframes draw-line { from { stroke-dashoffset: 240; } to { stroke-dashoffset: 0; } }
  .chart { stroke-dasharray: 240; animation: draw-line 900ms ease-out both; }
  @media (min-width: 52em) {
    .sheet { padding: 3rem 3rem 5rem; }
    .masthead { grid-template-columns: minmax(0, 1fr) minmax(0, 0.618fr); }
  }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation: none !important; transition: none !important; }
  }
</style>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/gsap.min.js" defer></script>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/ScrollTrigger.min.js" defer></script>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/SplitText.min.js" defer></script>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/MorphSVGPlugin.min.js" defer></script>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/DrawSVGPlugin.min.js" defer></script>
<script src="https://unpkg.com/lenis@1.1.20/dist/lenis.min.js" defer></script>
<script src="https://cdn.jsdelivr.net/npm/animejs@4.0.2/lib/anime.es.js" defer></script>
<script src="https://unpkg.com/three@0.180.0/build/three.min.js" defer></script>
<script>
  window.addEventListener("load", function () {
    if (!window.gsap || !window.ScrollTrigger) return;
    gsap.registerPlugin(ScrollTrigger);
    gsap.from(".masthead h1", { y: 24, duration: 0.8, ease: "power2.out" });
  });
</script>
</head>
<body>
  <div class="sheet">
    <header class="masthead">
      <div>
        <p class="eyebrow">Operations register &middot; June 2026</p>
        <h1>Signal register</h1>
      </div>
      <svg class="diagram" viewBox="0 0 120 60" role="img" aria-label="Three measured branches converging on one ledger line">
        <title>Three measured branches</title>
        <path class="chart" d="M4 48 C 32 48, 38 12, 62 12 S 92 48, 116 48" fill="none" stroke="#D93A2B" stroke-width="2" />
        <circle cx="62" cy="12" r="4" fill="#141414" />
      </svg>
    </header>
    <main>
      <section class="accent-rule">
        <h2>Reconciliation</h2>
        <p>General ledger labor 2,411,030. Job-cost distribution 2,410,188. Payroll register 2,411,030.</p>
        <p>The 842 difference is a review item, not a verdict.</p>
      </section>
      <canvas class="canvas" aria-hidden="true" data-render="generative"></canvas>
    </main>
  </div>
</body>
</html>
"""


def _analyse(html: str):
    sheet = parse_stylesheet(html)
    elements = extract_elements(html)
    slop = analyse_slop(
        html, accidents=BASELINE_ACCIDENTS, sheet=sheet, elements=elements,
        essence=make_essence(),
    )
    return analyse_craft(html, sheet=sheet, elements=elements, slop=slop)


def _strip_craft(html: str) -> str:
    """Remove the craft signals while leaving the safety invariants intact."""
    out = re.sub(r"<svg\b.*?</svg>", "", html, flags=re.IGNORECASE | re.DOTALL)
    out = re.sub(r"<canvas\b.*?</canvas>", "", out, flags=re.IGNORECASE | re.DOTALL)
    out = re.sub(r"<script\b.*?</script>", "", out, flags=re.IGNORECASE | re.DOTALL)
    return out.replace("clamp(2.5rem, 8vw, 6rem)", "4rem")


# ---------------------------------------------------------------------------
# Craft analysis is its own judgement
# ---------------------------------------------------------------------------


def test_bespoke_page_passes_the_craft_threshold():
    analysis = _analyse(DEEP_CRAFT_HTML)
    assert analysis.passed, analysis.summary()
    assert analysis.score == pytest.approx(1.0)
    for check in (
        "custom_graphic",
        "kinetic_motion",
        "typographic_hierarchy",
        "no_generic_repetition",
    ):
        assert analysis.checks[check] is True


def test_safe_but_generic_page_fails_the_craft_threshold():
    analysis = _analyse(_strip_craft(DEEP_CRAFT_HTML))
    assert analysis.passed is False
    assert "custom_graphic" in analysis.missing
    assert "typographic_hierarchy" in analysis.missing
    assert analysis.score < 1.0


def test_repeated_card_trio_is_generic_repetition():
    cards = "".join(
        f'<div class="feature-card"><h3>Item {i}</h3><p>Detail {i}.</p></div>'
        for i in range(3)
    )
    repeated = DEEP_CRAFT_HTML.replace("</main>", cards + "</main>")
    analysis = _analyse(repeated)
    assert analysis.checks["no_generic_repetition"] is False
    assert analysis.passed is False


def test_generated_template_meets_the_craft_threshold(clean_html: str):
    assert _analyse(clean_html).passed is True


def test_minimal_fallback_meets_the_craft_threshold(essence):
    assert _analyse(build_minimal_ui(essence)).passed is True


# ---------------------------------------------------------------------------
# Library/CDN pages are recognised, not punished
# ---------------------------------------------------------------------------


def test_library_detection_recognises_the_2026_stack():
    libraries = set(detect_craft_libraries(DEEP_CRAFT_HTML))
    assert {
        "gsap",
        "scrolltrigger",
        "splittest",
        "morphsvg",
        "drawsvg",
        "lenis",
        "animejs",
        "oklch",
        "three",
    } <= libraries


def test_cdn_script_alone_is_not_kinetic_motion():
    """A script tag is a tool reference, not proof that anything moves."""
    html = """<!DOCTYPE html>
<html lang="en"><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body { background: #eeeeee; color: #111111; }
  @media (prefers-reduced-motion: reduce) { * { animation: none; } }
</style>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/gsap.min.js"></script>
</head><body><svg class="mark"><path d="M1 9 L47 3" /></svg></body></html>
"""
    analysis = analyse_craft(html)
    assert "gsap" in analysis.libraries
    assert analysis.checks["kinetic_motion"] is False


def test_commented_reduced_motion_guard_does_not_count():
    """A comment is documentation, not a media query the browser will honour."""
    html = """<!DOCTYPE html>
<html lang="en"><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body { background: #eeeeee; color: #111111; }
  .mark { animation: trace 800ms ease-out both; }
  /* @media (prefers-reduced-motion: reduce) { * { animation: none; } } */
</style>
</head><body><svg class="mark"><path d="M1 9 L47 3" /></svg></body></html>
"""
    analysis = analyse_craft(html)
    assert analysis.checks["kinetic_motion"] is False
    slop = analyse_slop(html, accidents=BASELINE_ACCIDENTS)
    assert "no-reduced-motion" in slop.triggered_ids


def test_inline_library_page_is_not_mistaken_for_external_css(essence):
    result = BurhanVerifier().verify(DEEP_CRAFT_HTML, essence)
    assert result.external_css is False
    assert result.grade is Grade.Y, result.summary()


# ---------------------------------------------------------------------------
# The verifier keeps Safety and Craft apart
# ---------------------------------------------------------------------------


def test_svg_stroke_color_is_not_treated_as_body_text(essence):
    """A graphic stroke needs 3:1 non-text contrast, not the 4.5:1 text floor."""
    from tawatur.checks.text_contrast import analyse_contrast

    html = """<!DOCTYPE html>
<html lang="en"><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body { background: #eeeeee; color: #111111; }
  .mark { color: #d93a2b; }
  .mark path { fill: none; stroke: currentColor; }
</style></head>
<body><svg class="mark" viewBox="0 0 48 12"><path d="M1 9 L47 3" /></svg></body></html>
"""
    analysis = analyse_contrast(
        parse_stylesheet(html), extract_elements(html), stakes=essence.stakes
    )
    assert [p.selector for p in analysis.pairs] == ["body"]


def test_verifier_reports_safety_and_craft_separately(verifier, essence):
    result = verifier.verify(DEEP_CRAFT_HTML, essence)
    assert result.safety.passed is True
    assert result.safety.hard_failures == ()
    assert result.craft.passed is True
    assert result.craft.checks["custom_graphic"] is True
    assert result.grade is Grade.Y


def test_safe_uncrafted_page_grades_z_not_y(verifier, essence):
    result = verifier.verify(_strip_craft(DEEP_CRAFT_HTML), essence)
    assert result.is_catastrophic is False
    assert result.safety.passed is True
    assert result.craft.passed is False
    assert "typographic_hierarchy" in result.craft.missing
    assert result.grade is Grade.Z, result.summary()
    assert any("craft" in reason.lower() for reason in result.rationale)


def test_slop_fails_safety_before_craft_is_considered(verifier, essence):
    from conftest import SLOP_HTML

    result = verifier.verify(SLOP_HTML, essence)
    assert result.safety.passed is False
    assert result.is_catastrophic is True
    assert result.grade is Grade.BOT


class _FakeBrowser:
    browser = "chromium"

    def __init__(self, measurements: BrowserMeasurements) -> None:
        self.measurements = measurements

    @classmethod
    def available(cls) -> bool:
        return True

    def measure(self, html: str, *, viewports=()) -> BrowserMeasurements:
        return self.measurements


def _measurements() -> BrowserMeasurements:
    return BrowserMeasurements(
        viewports=(ViewportMeasurement(375, 812, 375, 375, 0),),
        text_pairs=(),
        tap_targets=(),
    )


def test_external_css_browser_proof_still_requires_craft(essence):
    """Runtime proof fixes safety; it does not excuse a generic artifact."""
    generic = _strip_craft(DEEP_CRAFT_HTML)
    external = generic.replace(
        "</head>",
        '<link rel="stylesheet" href="https://cdn.example.test/app.css"></head>',
    )
    result = BurhanVerifier(browser=_FakeBrowser(_measurements())).verify(external, essence)
    assert result.browser_primary is True
    assert result.safety.passed is True
    assert result.craft.passed is False
    assert result.grade is Grade.Z, result.summary()


def test_summary_reports_both_verdicts(verifier, essence):
    text = verifier.verify(DEEP_CRAFT_HTML, essence).summary()
    assert "safety" in text.lower()
    assert "craft" in text.lower()
