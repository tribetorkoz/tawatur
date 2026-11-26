"""Numerics: contrast, exact binomial bounds, similarity."""

from __future__ import annotations

import math

import pytest

from tawatur.checks.contrast import (
    adjust_for_contrast,
    contrast_ratio,
    hex_to_rgb,
    hsl_to_hex,
    level_for,
    meets_wcag,
    parse_color,
    relative_luminance,
    rgb_to_hex,
    rgb_to_hsl,
)
from tawatur.numerics.similarity import (
    cause_similarity,
    cosine,
    inverse_document_frequency,
    jaccard,
    weighted_jaccard,
)
from tawatur.numerics.stats import (
    assertions_needed,
    beta_ppf,
    bonferroni_alpha,
    beta_binomial_lower,
    clopper_pearson_lower,
    clopper_pearson_upper,
    max_achievable_lcb,
    regularized_incomplete_beta,
    wilson_lower,
)


# ---------------------------------------------------------------------------
# Contrast -- the specification's own numbers
# ---------------------------------------------------------------------------


def test_black_on_white_is_exactly_21():
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0, abs=1e-9)


def test_contrast_is_symmetric():
    assert contrast_ratio("#123456", "#abcdef") == pytest.approx(
        contrast_ratio("#abcdef", "#123456")
    )


def test_identical_colours_are_one():
    assert contrast_ratio("#808080", "#808080") == pytest.approx(1.0)


def test_mid_grey_on_white():
    """#777777 on white is the classic 'just misses AA' pair."""
    assert contrast_ratio("#777777", "#ffffff") == pytest.approx(4.478, abs=0.002)


def test_aa_boundary_grey_on_white():
    """#767676 is the lightest grey that clears 4.5:1 on white."""
    assert contrast_ratio("#767676", "#ffffff") >= 4.5
    assert contrast_ratio("#777777", "#ffffff") < 4.5


def test_relative_luminance_extremes():
    assert relative_luminance((0, 0, 0)) == pytest.approx(0.0)
    assert relative_luminance((255, 255, 255)) == pytest.approx(1.0)


def test_short_hex_expands():
    assert hex_to_rgb("#fff") == (255, 255, 255)
    assert hex_to_rgb("abc") == (170, 187, 204)


def test_parse_color_forms():
    assert parse_color("#fff") == (255, 255, 255)
    assert parse_color("rgb(255, 0, 0)") == (255, 0, 0)
    assert parse_color("rgba(0, 0, 0, 0.5)") == (0, 0, 0)
    assert parse_color("black") == (0, 0, 0)
    assert parse_color("hsl(0, 100%, 50%)") == (255, 0, 0)
    assert parse_color("not-a-colour") is None


def test_rgb_hex_roundtrip():
    assert rgb_to_hex(*hex_to_rgb("#1f3a6e")) == "#1f3a6e"


def test_hsl_roundtrip_preserves_hue():
    for hex_value in ("#1f3a6e", "#c9a227", "#3fa9a0", "#e8e3d9"):
        h, s, l = rgb_to_hsl(*hex_to_rgb(hex_value))
        back = hsl_to_hex(h, s, l)
        assert contrast_ratio(back, hex_value) == pytest.approx(1.0, abs=0.02)


def test_wcag_levels():
    assert meets_wcag(21.0, level="AAA")
    assert not meets_wcag(4.0, level="AA")
    assert meets_wcag(4.5, level="AA")
    assert level_for(21.0) == "AAA"
    assert level_for(4.6) == "AA"
    assert level_for(2.0) == "fail"


def test_adjust_for_contrast_reaches_the_target():
    new_hex, ratio = adjust_for_contrast("#bbbbbb", "#ffffff", 7.0)
    assert ratio >= 7.0
    assert contrast_ratio(new_hex, "#ffffff") >= 7.0


def test_adjust_for_contrast_is_a_noop_when_already_passing():
    new_hex, ratio = adjust_for_contrast("#000000", "#ffffff", 4.5)
    assert new_hex == "#000000"
    assert ratio == pytest.approx(21.0)


def test_adjust_for_contrast_rejects_impossible_targets():
    with pytest.raises(ValueError):
        adjust_for_contrast("#000000", "#ffffff", 22.0)


# ---------------------------------------------------------------------------
# Incomplete beta and the binomial bounds
# ---------------------------------------------------------------------------


def test_incomplete_beta_uniform_is_identity():
    """I_x(1, 1) = x."""
    for x in (0.1, 0.25, 0.5, 0.75, 0.9):
        assert regularized_incomplete_beta(1, 1, x) == pytest.approx(x, abs=1e-9)


def test_incomplete_beta_known_value():
    """I_0.5(2, 3) = 0.6875, exactly."""
    assert regularized_incomplete_beta(2, 3, 0.5) == pytest.approx(0.6875, abs=1e-9)


def test_incomplete_beta_boundaries():
    assert regularized_incomplete_beta(2, 3, 0.0) == 0.0
    assert regularized_incomplete_beta(2, 3, 1.0) == 1.0


def test_beta_ppf_inverts_the_cdf():
    for q in (0.05, 0.3, 0.5, 0.9):
        x = beta_ppf(q, 3, 5)
        assert regularized_incomplete_beta(3, 5, x) == pytest.approx(q, abs=1e-8)


def test_clopper_pearson_lower_all_pass_is_the_alpha_root():
    """With n successes out of n, the bound is alpha ** (1/n)."""
    for n in (10, 25, 35, 60):
        assert clopper_pearson_lower(n, n, 0.05) == pytest.approx(0.05 ** (1 / n), abs=1e-9)


def test_clopper_pearson_lower_known_value():
    """33/35 at alpha=0.05 is a well-known ~0.831."""
    assert clopper_pearson_lower(33, 35, 0.05) == pytest.approx(0.831, abs=0.002)


def test_clopper_pearson_lower_edges():
    assert clopper_pearson_lower(0, 10, 0.05) == 0.0
    assert clopper_pearson_lower(5, 0, 0.05) == 0.0


def test_clopper_pearson_lower_monotone_in_successes():
    values = [clopper_pearson_lower(k, 40, 0.05) for k in range(0, 41, 5)]
    assert values == sorted(values)


def test_clopper_pearson_upper_complements_lower():
    lower = clopper_pearson_lower(33, 35, 0.05)
    upper = clopper_pearson_upper(2, 35, 0.05)
    assert lower == pytest.approx(1.0 - upper, abs=1e-9)


def test_beta_binomial_lower_all_pass_uses_the_posterior_alpha():
    """Uniform prior: 6/6 has posterior Beta(7, 1), whose lower q is q**(1/7)."""
    for n in (6, 10, 35):
        assert beta_binomial_lower(n, n, 0.05) == pytest.approx(0.05 ** (1 / (n + 1)), abs=1e-9)


def test_beta_binomial_lower_small_sample_does_not_over_reject():
    """6/6 clears 0.65 under the Bayesian bound, but not under Clopper-Pearson."""
    lower = beta_binomial_lower(6, 6, 0.05)
    assert lower == pytest.approx(0.652, abs=0.002)
    assert lower >= 0.65
    assert clopper_pearson_lower(6, 6, 0.05) < 0.65


def test_beta_binomial_lower_edges_and_prior():
    assert beta_binomial_lower(0, 10, 0.05) == 0.0
    assert beta_binomial_lower(5, 0, 0.05) == 0.0
    jeffreys = beta_binomial_lower(6, 6, 0.05, prior_alpha=0.5, prior_beta=0.5)
    uniform = beta_binomial_lower(6, 6, 0.05)
    assert 0.0 < uniform < jeffreys < 1.0


def test_beta_binomial_lower_is_monotone_in_successes():
    values = [beta_binomial_lower(k, 20, 0.05) for k in range(0, 21, 4)]
    assert values == sorted(values)


def test_wilson_lower_is_below_the_point_estimate():
    assert wilson_lower(30, 35) < 30 / 35
    assert wilson_lower(0, 10) == 0.0


def test_bonferroni_splits_the_budget():
    assert bonferroni_alpha(0.05, 1, 1) == pytest.approx(0.05)
    assert bonferroni_alpha(0.05, 5, 1) == pytest.approx(0.01)
    assert bonferroni_alpha(0.05, 5, 4) == pytest.approx(0.0025)


def test_bonferroni_rejects_bad_delta():
    with pytest.raises(ValueError):
        bonferroni_alpha(0.0, 1, 1)
    with pytest.raises(ValueError):
        bonferroni_alpha(1.0, 1, 1)


# ---------------------------------------------------------------------------
# The reachability diagnostic -- this is what stops a dead gate
# ---------------------------------------------------------------------------


def test_max_achievable_lcb_matches_the_all_pass_bound():
    for n in (5, 20, 35, 60):
        assert max_achievable_lcb(n, 0.05) == pytest.approx(
            clopper_pearson_lower(n, n, 0.05), abs=1e-12
        )


def test_max_achievable_lcb_rises_with_more_assertions():
    assert max_achievable_lcb(10, 0.05) < max_achievable_lcb(35, 0.05)
    assert max_achievable_lcb(35, 0.05) < max_achievable_lcb(80, 0.05)


def test_assertions_needed_inverts_the_ceiling():
    for epsilon in (0.55, 0.70, 0.82, 0.90):
        n = assertions_needed(epsilon, 0.05)
        # At exactly n assertions the ceiling equals epsilon.
        assert max_achievable_lcb(n, 0.05) == pytest.approx(epsilon, abs=1e-9)
        # One fewer, and it is unreachable.
        assert max_achievable_lcb(n - 1, 0.05) < epsilon


def test_default_epsilons_are_reachable_at_a_typical_assertion_count():
    """The regression this guards: an epsilon nobody can satisfy."""
    from tawatur.types import Stakes, stakes_policy

    n = 35
    alpha = bonferroni_alpha(0.05, 1, 1)
    ceiling = max_achievable_lcb(n, alpha)
    for stakes in Stakes:
        policy = stakes_policy(stakes)
        assert policy.epsilon <= ceiling, (
            f"{stakes.label} epsilon {policy.epsilon} is unreachable at n={n} "
            f"(ceiling {ceiling:.3f})"
        )


def test_epsilon_ladder_is_monotone():
    from tawatur.types import Stakes, stakes_policy

    values = [stakes_policy(s).epsilon for s in Stakes]
    assert values == sorted(values)


# ---------------------------------------------------------------------------
# Similarity
# ---------------------------------------------------------------------------


def test_jaccard_basics():
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0
    assert jaccard({"a"}, {"b"}) == 0.0
    assert jaccard({"a", "b"}, {"b", "c"}) == pytest.approx(1 / 3)
    assert jaccard(set(), set()) == 1.0


def test_weighted_jaccard_respects_weights():
    weights = {"rare": 10.0, "common": 1.0}
    # Sharing the rare attribute matters far more than sharing the common one.
    rare_share = weighted_jaccard({"rare"}, {"rare", "common"}, weights)
    common_share = weighted_jaccard({"common"}, {"rare", "common"}, weights)
    assert rare_share > common_share
    assert rare_share == pytest.approx(10 / 11)


def test_cosine():
    assert cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert cosine([1, 0], [0, 1]) == pytest.approx(0.0)
    assert cosine([0, 0], [1, 1]) == 0.0
    with pytest.raises(ValueError):
        cosine([1], [1, 2])


def test_idf_weights_rare_attributes_more():
    corpus = [
        {"common", "rare"},
        {"common"},
        {"common"},
        {"common"},
    ]
    idf = inverse_document_frequency(corpus)
    assert idf["rare"] > idf["common"]


def test_idf_has_a_floor():
    corpus = [{"everywhere"} for _ in range(10)]
    idf = inverse_document_frequency(corpus, floor=1.0)
    assert idf["everywhere"] >= 1.0


def test_cause_similarity_is_symmetric():
    a = {"calm", "restraint"}
    b = {"calm", "focus"}
    assert cause_similarity(a, b) == pytest.approx(cause_similarity(b, a))
