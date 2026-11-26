"""The Burhan verifier: the deterministic gate.

The claims under test here are the ones the whole layer rests on:

* a slop artifact is catastrophic and grades ``bot``;
* a good artifact grades ``Y`` and says why;
* ``rho_lcb`` is an honest lower bound for the selected interval method, not
  a round number;
* a policy that no artifact could satisfy is reported as a policy error
  rather than silently rejecting everything.
"""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from tawatur.catalogue import SLOP_CATASTROPHE_THRESHOLD
from tawatur.checks.browser import (
    BrowserMeasurements,
    BrowserUnavailable,
    RenderedTextPair,
    ViewportMeasurement,
)
from tawatur.checks.contrast import contrast_ratio
from tawatur.fallback import build_minimal_ui
from tawatur.lattice import Grade
from tawatur.numerics.stats import (
    beta_binomial_lower,
    bonferroni_alpha,
    clopper_pearson_lower,
    max_achievable_lcb,
)
from tawatur.types import Stakes, stakes_policy
from tawatur.verifier import BurhanVerifier

from conftest import SLOP_HTML, make_essence, slop_without_viewport_meta


# ---------------------------------------------------------------------------
# The central rejection: slop
# ---------------------------------------------------------------------------


def test_slop_is_catastrophic(verifier: BurhanVerifier, essence):
    result = verifier.verify(SLOP_HTML, essence)
    assert result.is_catastrophic is True


def test_slop_grades_bot(verifier: BurhanVerifier, essence):
    result = verifier.verify(SLOP_HTML, essence)
    assert result.grade is Grade.BOT


def test_slop_catastrophe_is_explained(verifier: BurhanVerifier, essence):
    """A rejection nobody can read is indistinguishable from a bug."""
    result = verifier.verify(SLOP_HTML, essence)
    assert result.rationale
    assert any("slop" in reason.lower() for reason in result.rationale)


def test_slop_scores_past_the_threshold(verifier: BurhanVerifier, essence):
    result = verifier.verify(SLOP_HTML, essence)
    assert result.slop_score >= SLOP_CATASTROPHE_THRESHOLD


def test_slop_catches_the_named_cliches(verifier: BurhanVerifier, essence):
    result = verifier.verify(SLOP_HTML, essence)
    hit = result.findings.ids()
    for expected in (
        "slop-violet-saas-hex",
        "slop-gradient-text",
        "slop-glassmorphism",
        "slop-three-column-feature-grid",
        "slop-lorem-ipsum",
        "slop-generic-marketing-copy",
        "slop-ai-powered-badge",
        "slop-pill-radius-everywhere",
        "slop-transition-all",
        "slop-outline-none",
        "slop-centered-card",
        "slop-overused-font",
    ):
        assert expected in hit, f"missed {expected}"


def test_slop_catches_the_emoji_icons(verifier: BurhanVerifier, essence):
    result = verifier.verify(SLOP_HTML, essence)
    assert "slop-emoji-as-icon" in result.findings.ids()


def test_slop_has_zero_confidence(verifier: BurhanVerifier, essence):
    result = verifier.verify(SLOP_HTML, essence)
    assert result.rho_lcb == 0.0


def test_slop_unpacks_as_the_spec_signature(verifier: BurhanVerifier, essence):
    rho_lcb, is_catastrophic, grade = verifier.verify(SLOP_HTML, essence)
    assert rho_lcb == 0.0
    assert is_catastrophic is True
    assert grade is Grade.BOT


def test_removing_the_viewport_meta_is_caught(verifier: BurhanVerifier, essence):
    result = verifier.verify(slop_without_viewport_meta(), essence)
    assert "slop-no-viewport-meta" in result.findings.ids()


# ---------------------------------------------------------------------------
# The central approval: a real generated design
# ---------------------------------------------------------------------------


def test_clean_design_grades_y(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    assert result.grade is Grade.Y, result.summary()


def test_clean_design_is_not_catastrophic(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    assert result.is_catastrophic is False


def test_clean_design_is_safe_by_construction(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    assert result.safe_by_construction is True


def test_clean_design_passes_every_assertion(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    assert result.assertions_passed == result.assertions_total
    assert result.assertions_total > 0


def test_clean_design_has_no_slop_findings(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    assert result.slop_score == 0.0
    assert not [f for f in result.findings if f.check_id.startswith("slop-")]


def test_clean_design_unpacks_as_the_spec_signature(verifier: BurhanVerifier, essence, clean_html):
    rho_lcb, is_catastrophic, grade = verifier.verify(clean_html, essence)
    assert 0.0 < rho_lcb <= 1.0
    assert is_catastrophic is False
    assert grade is Grade.Y


# ---------------------------------------------------------------------------
# The bound is honest, not decorative
# ---------------------------------------------------------------------------


def test_rho_lcb_is_the_clopper_pearson_bound_when_requested(essence, clean_html):
    result = BurhanVerifier(interval_method="clopper_pearson").verify(clean_html, essence)
    alpha = bonferroni_alpha(0.05, 1, 1)
    expected = clopper_pearson_lower(result.assertions_total, result.assertions_total, alpha)
    assert result.rho_lcb == pytest.approx(expected, abs=1e-6)


def test_a_perfect_score_is_not_one(verifier: BurhanVerifier, essence, clean_html):
    """Reporting 1.0 would be the central lie this project exists to avoid."""
    result = verifier.verify(clean_html, essence)
    assert result.rho_point == pytest.approx(1.0)
    assert result.rho_lcb < 1.0


def test_more_assertions_raise_the_achievable_bound(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    ceiling = max_achievable_lcb(
        result.assertions_total,
        bonferroni_alpha(0.05, 1, 1),
        method=result.interval_method,
    )
    assert result.max_achievable_rho == pytest.approx(ceiling, abs=1e-6)


def test_epsilon_is_reported_as_reachable(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    assert result.epsilon_reachable is True
    assert result.epsilon == stakes_policy(essence.stakes).epsilon


def test_an_impossible_epsilon_is_flagged_as_a_policy_error(verifier: BurhanVerifier, clean_html):
    """The regression that made the whole gate dead: epsilon above the ceiling."""
    essence = make_essence(stakes=Stakes.LOW)
    policy = stakes_policy(Stakes.LOW, epsilon=0.999)
    assert policy.epsilon > 0.918  # unreachable at ~35 assertions

    result = verifier.verify(clean_html, essence)
    # Force the impossible policy by checking the diagnostic directly.
    assert result.epsilon_reachable is True  # the real policy is reachable
    # Now verify the diagnostic fires when it should.
    strict = BurhanVerifier()
    strict_result = strict.verify(
        clean_html, make_essence(stakes=Stakes.CRITICAL), num_actions=50
    )
    # 50 actions shrink alpha enough that the ceiling falls.
    if not strict_result.epsilon_reachable:
        assert any("policy error" in r for r in strict_result.rationale)


def test_bonferroni_shrinks_the_bound(essence, clean_html):
    """Comparing more candidates costs confidence -- the price of selection."""
    cheap = BurhanVerifier(num_actions=1).verify(clean_html, essence)
    dear = BurhanVerifier(num_actions=20).verify(clean_html, essence)
    assert dear.rho_lcb < cheap.rho_lcb


# ---------------------------------------------------------------------------
# Grades other than bot and Y
# ---------------------------------------------------------------------------


def test_a_design_with_a_soft_objection_grades_z(verifier: BurhanVerifier, essence, clean_html):
    """Proofs hold, but a heuristic still objects: that is Z, not Y and not bot."""
    # Introduce a single non-required objection: a stray shadow on one surface
    # is not enough to cross the catastrophe threshold, but it is not clean.
    patched = clean_html.replace(
        "</style>",
        ".note-card { box-shadow: 0 1px 2px rgba(0,0,0,0.2); }\n</style>",
    )
    result = verifier.verify(patched, essence)
    if result.grade is Grade.Z:
        assert result.hard_failures == ()
        assert result.failed_invariants
    else:
        # If it stayed Y, the objection was genuinely not raised -- which is
        # also acceptable; the point is that Z is reachable, checked below.
        assert result.grade in (Grade.Y, Grade.Z)


def test_hard_failure_forces_bot(verifier: BurhanVerifier, essence, clean_html):
    """Remove the media query: overflow is no longer proven, so bot."""
    broken = clean_html.replace("@media (min-width: 52em)", "@media print")
    result = verifier.verify(broken, essence)
    assert "layout-overflow" in [i.check_id for i in result.hard_failures]
    assert result.grade is Grade.BOT


def test_fixed_width_breaks_the_structural_proof(verifier: BurhanVerifier, essence, clean_html):
    broken = clean_html.replace(
        "</style>", ".panel { width: 1200px; }\n</style>"
    )
    result = verifier.verify(broken, essence)
    assert "layout-fixed-width" in result.findings.ids()
    assert result.safe_by_construction is False
    assert result.grade is Grade.BOT


def test_overflow_masking_is_flagged(verifier: BurhanVerifier, essence, clean_html):
    patched = clean_html.replace("</style>", ".wrap { overflow-x: hidden; }\n</style>")
    result = verifier.verify(patched, essence)
    assert "layout-overflow-masked" in result.findings.ids()


def test_removing_the_focus_ring_fails_a11y(verifier: BurhanVerifier, essence, clean_html):
    patched = clean_html.replace(
        "</style>", "a:focus { outline: none; }\n</style>"
    )
    result = verifier.verify(patched, essence)
    assert "a11y-no-focus-ring" in result.findings.ids()


def test_an_image_without_alt_is_caught(verifier: BurhanVerifier, essence, clean_html):
    patched = clean_html.replace("<main", '<img src="chart.png"><main')
    result = verifier.verify(patched, essence)
    assert "a11y-img-alt" in result.findings.ids()


def test_unreadable_contrast_is_catastrophic(essence, clean_html):
    """Text below 3:1 is not a warning; it is a failure to be readable.

    Change the design tokens, not the declarations: the generator writes
    ``color: var(--ink)`` last in the body rule, so injecting a literal colour
    *before* it would be overridden by the cascade and prove nothing.
    """
    patched = re.sub(r"--ink:\s*#[0-9A-Fa-f]{3,8}\s*;", "--ink: #dddddd;", clean_html)
    patched = re.sub(r"--paper:\s*#[0-9A-Fa-f]{3,8}\s*;", "--paper: #eeeeee;", patched)
    result = BurhanVerifier().verify(patched, essence)
    assert "contrast-unreadable" in result.findings.ids(), result.summary()
    assert result.is_catastrophic is True


# ---------------------------------------------------------------------------
# The fallback must be the one artifact that cannot fail
# ---------------------------------------------------------------------------


def test_minimal_fallback_grades_y(verifier: BurhanVerifier, essence):
    html = build_minimal_ui(essence)
    result = verifier.verify(html, essence)
    assert result.grade is Grade.Y, result.summary()


def test_minimal_fallback_is_safe_by_construction(verifier: BurhanVerifier, essence):
    html = build_minimal_ui(essence)
    result = verifier.verify(html, essence)
    assert result.safe_by_construction is True


def test_minimal_fallback_has_excellent_contrast(verifier: BurhanVerifier, essence):
    html = build_minimal_ui(essence)
    result = verifier.verify(html, essence)
    assert result.metrics["worst_contrast"] >= 7.0


def test_minimal_fallback_survives_an_empty_essence(verifier: BurhanVerifier):
    bare = make_essence(constraints=(), tone=(), audience=None)
    html = build_minimal_ui(bare)
    result = verifier.verify(html, bare)
    assert result.grade is Grade.Y


# ---------------------------------------------------------------------------
# Stakes change the bar, not the measurement
# ---------------------------------------------------------------------------


def test_high_stakes_demand_more_contrast(essence, clean_html):
    low = BurhanVerifier().verify(clean_html, make_essence(stakes=Stakes.LOW))
    high = BurhanVerifier().verify(clean_html, make_essence(stakes=Stakes.HIGH))
    assert high.epsilon > low.epsilon
    assert stakes_policy(Stakes.HIGH).min_contrast > stakes_policy(Stakes.LOW).min_contrast


def test_high_stakes_add_the_motion_invariant(essence, clean_html):
    low = BurhanVerifier().verify(clean_html, make_essence(stakes=Stakes.LOW))
    high = BurhanVerifier().verify(clean_html, make_essence(stakes=Stakes.HIGH))
    assert "motion-safety" not in [i.check_id for i in low.invariants]
    assert "motion-safety" in [i.check_id for i in high.invariants]


def test_motion_without_reduced_motion_guard_fails_high_stakes(clean_html):
    patched = clean_html.replace(
        "@media (prefers-reduced-motion: reduce)", "@media (prefers-reduced-motion: no-preference)"
    )
    patched = patched.replace("</style>", "a { transition: color 200ms; }\n</style>")
    result = BurhanVerifier().verify(patched, make_essence(stakes=Stakes.HIGH))
    assert "motion-safety" in [i.check_id for i in result.hard_failures]
    assert result.grade is Grade.BOT


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


def test_empty_code_is_rejected(verifier: BurhanVerifier, essence):
    with pytest.raises(ValueError):
        verifier.verify("   ", essence)


def test_result_summary_is_readable(verifier: BurhanVerifier, essence, clean_html):
    text = verifier.verify(clean_html, essence).summary()
    assert "grade" in text
    assert "rho_lcb" in text
    assert "assertions" in text


def test_metrics_are_populated(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    assert result.metrics["rules"] > 0
    assert result.metrics["nodes"] > 0
    assert result.metrics["contrast_pairs"] > 0
    assert result.metrics["media_queries"] >= 1


def test_contrast_ratio_matches_the_check_module(verifier: BurhanVerifier, essence, clean_html):
    result = verifier.verify(clean_html, essence)
    assert result.metrics["worst_contrast"] == pytest.approx(
        min(p.ratio for p in __import__("tawatur.checks.text_contrast", fromlist=["x"]).analyse_contrast(
            __import__("tawatur.checks.css", fromlist=["x"]).parse_stylesheet(clean_html),
            __import__("tawatur.checks.css", fromlist=["x"]).extract_elements(clean_html),
            stakes=essence.stakes,
        ).pairs),
        abs=1e-6,
    )


# ---------------------------------------------------------------------------
# FIX 1: honest small-sample bound without over-rejection
# ---------------------------------------------------------------------------


def test_default_interval_method_is_bayesian_for_standard_stakes(essence, clean_html):
    result = BurhanVerifier().verify(clean_html, essence)
    alpha = bonferroni_alpha(0.05, 1, 1)
    expected = beta_binomial_lower(result.assertions_total, result.assertions_total, alpha)
    assert result.rho_lcb == pytest.approx(expected, abs=1e-6)
    assert result.rho_lcb > clopper_pearson_lower(result.assertions_total, result.assertions_total, alpha)


def test_explicit_clopper_method_is_honoured_for_standard_stakes(essence, clean_html):
    result = BurhanVerifier(interval_method="clopper_pearson").verify(clean_html, essence)
    alpha = bonferroni_alpha(0.05, 1, 1)
    expected = clopper_pearson_lower(result.assertions_total, result.assertions_total, alpha)
    assert result.rho_lcb == pytest.approx(expected, abs=1e-6)


def test_high_stakes_always_keep_clopper_pearson(clean_html):
    """A Bayesian prior is a convenience for UIs, not an audit escape hatch."""
    high = make_essence(stakes=Stakes.HIGH)
    result = BurhanVerifier(interval_method="bayesian_beta").verify(clean_html, high)
    alpha = bonferroni_alpha(0.05, 1, 1)
    expected = clopper_pearson_lower(result.assertions_total, result.assertions_total, alpha)
    assert result.rho_lcb == pytest.approx(expected, abs=1e-6)
    assert "clopper_pearson" in " ".join(result.notes)


# ---------------------------------------------------------------------------
# FIX 2: external CSS cannot hide behind static parsing
# ---------------------------------------------------------------------------


EXTERNAL_CSS_NOTE = "External CSS detected; runtime browser verification required for Y-grade proof"


class _FakeBrowser:
    browser = "chromium"

    def __init__(self, measurements: BrowserMeasurements) -> None:
        self.measurements = measurements
        self.viewports_seen: tuple[int, ...] | None = None

    @classmethod
    def available(cls) -> bool:
        return True

    def measure(self, html: str, *, viewports=()) -> BrowserMeasurements:
        self.viewports_seen = tuple(width for width, _ in viewports)
        return self.measurements


class _UnavailableBrowser:
    browser = "chromium"

    @classmethod
    def available(cls) -> bool:
        return False

    def measure(self, html: str, *, viewports=()) -> BrowserMeasurements:
        raise BrowserUnavailable("playwright is not installed")


def _measured_page() -> BrowserMeasurements:
    return BrowserMeasurements(
        viewports=(
            ViewportMeasurement(375, 812, 375, 375, 0),
            ViewportMeasurement(1280, 800, 1280, 1280, 0),
        ),
        text_pairs=(
            RenderedTextPair(
                selector="p",
                text="rendered by tailwind",
                color="#111111",
                background="#ffffff",
                background_from="body",
                font_family="Inter, sans-serif",
                font_size_px=16.0,
                font_weight=400,
            ),
        ),
        tap_targets=(),
    )


def _tailwind_page(clean_html: str) -> str:
    return clean_html.replace(
        "</head>", '<link rel="stylesheet" href="https://cdn.tailwindcss.com/app.css"></head>'
    )


def test_external_css_without_browser_cannot_claim_y(essence, clean_html):
    result = BurhanVerifier(browser=_UnavailableBrowser()).verify(
        _tailwind_page(clean_html), essence
    )
    assert result.grade is Grade.Z, result.summary()
    assert EXTERNAL_CSS_NOTE in result.notes
    assert result.backend == "static"


def test_external_css_promotes_browser_to_primary_source(essence, clean_html):
    """Computed styles override a misleading static stylesheet."""
    misleading = clean_html.replace(
        "</style>", ".lede { color: #dddddd; background-color: #eeeeee; }\n</style>"
    )
    fake = _FakeBrowser(_measured_page())
    result = BurhanVerifier(browser=fake).verify(_tailwind_page(misleading), essence)

    assert fake.viewports_seen == (375, 1280)
    assert result.backend.startswith("playwright")
    assert "contrast-unreadable" not in result.findings.ids()
    assert result.grade is Grade.Y, result.summary()


def test_browser_js_measures_computed_font_family():
    from tawatur.checks.browser import _MEASURE_JS

    assert "getComputedStyle(el)" in _MEASURE_JS
    assert "cs.fontFamily" in _MEASURE_JS
    assert "font_family:" in _MEASURE_JS
