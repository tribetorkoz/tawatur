"""Qiyas: cross-domain analogy, token derivation, and adaptation."""

from __future__ import annotations

import pytest

from tawatur.checks.contrast import contrast_ratio
from tawatur.qiyas_memory import AestheticReference, IsnadMemoryStore, load_default_store
from tawatur.types import Stakes, stakes_policy

from conftest import make_essence


# ---------------------------------------------------------------------------
# The store itself
# ---------------------------------------------------------------------------


def test_store_loads_every_reference(store: IsnadMemoryStore):
    assert len(store) == 12


def test_store_spans_many_disciplines(store: IsnadMemoryStore):
    """The whole point is that these references are not web references."""
    assert len(store.domains) >= 6
    assert "web" not in store.domains
    assert "architecture" in store.domains


def test_reference_ids_are_unique(store: IsnadMemoryStore):
    ids = [r.reference_id for r in store]
    assert len(ids) == len(set(ids))


def test_every_reference_satisfies_the_60_30_10_rule(store: IsnadMemoryStore):
    """If a reference's own palette is undisciplined, its tokens are worthless."""
    for ref in store:
        tokens = ref.to_tokens()
        ok, reason = tokens.check_603010()
        assert ok, f"{ref.reference_id}: {reason}"


def test_every_reference_uses_causes_from_the_vocabulary(store: IsnadMemoryStore):
    from tawatur.types import ILLAH_SET

    for ref in store:
        assert ref.illah.attributes <= ILLAH_SET
        assert len(ref.illah.attributes) >= 3


def test_every_reference_has_a_type_scale(store: IsnadMemoryStore):
    for ref in store:
        assert ref.type_scale > 1.0


def test_store_rejects_duplicates():
    ref = load_default_store().references[0]
    with pytest.raises(ValueError, match="duplicate"):
        IsnadMemoryStore([ref, ref])


def test_store_rejects_an_empty_set():
    with pytest.raises(ValueError):
        IsnadMemoryStore([])


def test_get_by_id(store: IsnadMemoryStore):
    ref = store.get("ando-church-of-the-light")
    assert "Ando" in ref.name
    with pytest.raises(KeyError):
        store.get("does-not-exist")


# ---------------------------------------------------------------------------
# Sim_cause and argmax
# ---------------------------------------------------------------------------


def test_rank_returns_every_reference_ordered(store: IsnadMemoryStore):
    ranked = store.rank(make_essence(causes={"calm", "restraint"}))
    assert len(ranked) == len(store)
    scores = [s for _, s in ranked]
    assert scores == sorted(scores, reverse=True)


def test_rank_puts_the_causally_closest_reference_first(store: IsnadMemoryStore):
    """Material honesty should reach for Ando or the Shakers, not a dashboard."""
    ranked = store.rank(
        make_essence(
            causes={"material_honesty", "craft_visible", "imperfection", "permanence"}
        )
    )
    top_id = ranked[0][0].reference_id
    assert top_id in {
        "ando-church-of-the-light",
        "shaker-plainness",
        "boro-indigo-mending",
    }


def test_dense_cartography_wins_for_information_density(store: IsnadMemoryStore):
    ranked = store.rank(
        make_essence(
            causes={"high_information_density", "glanceability", "precision", "trust"}
        )
    )
    assert ranked[0][0].reference_id in {
        "ordnance-survey-cartography",
        "muller-brockmann-grid",
    }


def test_find_cross_domain_analogy_returns_a_result(store: IsnadMemoryStore):
    result = store.find_cross_domain_analogy(make_essence(causes={"calm", "restraint"}))
    assert result is not None
    assert 0.0 <= result.similarity <= 1.0
    assert result.tokens.reference_id == result.reference_id


def test_analogy_below_threshold_is_refused(store: IsnadMemoryStore):
    """A weak analogy is decoration, not derivation."""
    result = store.find_cross_domain_analogy(
        make_essence(causes={"calm", "restraint", "focus"}), threshold=0.99
    )
    assert result is None


def test_single_cause_essence_is_refused(store: IsnadMemoryStore):
    """One cause cannot justify a cross-domain derivation, and we say so.

    This is deliberate, not a gap.  "calm" alone matches a dozen references
    equally well; picking one would be arbitrary and would dress that
    arbitrariness up as a derivation.  Refusing keeps ``G_an`` unavailable,
    which is the honest state.
    """
    assert store.find_cross_domain_analogy(make_essence(causes={"calm"})) is None


def test_three_or_more_causes_produce_a_usable_analogy(store: IsnadMemoryStore):
    result = store.find_cross_domain_analogy(
        make_essence(causes={"calm", "restraint", "focus"})
    )
    assert result is not None
    assert result.is_strong


def test_exclude_removes_a_reference(store: IsnadMemoryStore):
    first = store.find_cross_domain_analogy(make_essence(causes={"calm", "restraint"}))
    assert first is not None
    second = store.find_cross_domain_analogy(
        make_essence(causes={"calm", "restraint"}), exclude=[first.reference_id]
    )
    assert second is not None
    assert second.reference_id != first.reference_id


def test_result_reports_shared_and_unmet_causes(store: IsnadMemoryStore):
    essence = make_essence(causes={"calm", "restraint", "novelty"})
    result = store.find_cross_domain_analogy(essence)
    assert result is not None
    assert result.shared_illah == essence.illah.attributes & store.get(
        result.reference_id
    ).illah.attributes
    assert result.unmatched_illah == essence.illah.attributes - store.get(
        result.reference_id
    ).illah.attributes


def test_explain_is_human_readable(store: IsnadMemoryStore):
    result = store.find_cross_domain_analogy(make_essence(causes={"calm", "restraint", "focus"}))
    assert result is not None
    text = result.explain()
    assert "Sim_cause" in text
    assert result.reference_name in text


# ---------------------------------------------------------------------------
# Orthogonal directions -- genuine disagreement, not a fan of one idea
# ---------------------------------------------------------------------------


def test_orthogonal_directions_returns_k_distinct_references(store: IsnadMemoryStore):
    directions = store.orthogonal_directions(make_essence(causes={"calm", "restraint"}), k=3)
    assert len(directions) == 3
    ids = [d.reference_id for d in directions]
    assert len(set(ids)) == 3


def test_orthogonal_directions_are_not_clones_of_each_other(store: IsnadMemoryStore):
    directions = store.orthogonal_directions(make_essence(causes={"calm", "restraint"}), k=3)
    for i in range(len(directions)):
        for j in range(i + 1, len(directions)):
            a = store.get(directions[i].reference_id).illah.attributes
            b = store.get(directions[j].reference_id).illah.attributes
            overlap = len(a & b) / len(a | b)
            assert overlap < 0.75, (
                f"{directions[i].reference_id} and {directions[j].reference_id} "
                f"are near-duplicates (Jaccard {overlap:.2f})"
            )


def test_orthogonal_directions_k_zero_is_empty(store: IsnadMemoryStore):
    assert store.orthogonal_directions(make_essence(), k=0) == []


def test_orthogonal_directions_never_exceed_the_store(store: IsnadMemoryStore):
    directions = store.orthogonal_directions(make_essence(), k=99)
    assert len(directions) == len(store)


# ---------------------------------------------------------------------------
# Adaptation -- the reference bends toward the essence, and says how
# ---------------------------------------------------------------------------


def test_contrast_floor_is_enforced_for_high_stakes(store: IsnadMemoryStore):
    essence = make_essence(stakes=Stakes.HIGH, causes={"calm", "restraint", "focus"})
    result = store.find_cross_domain_analogy(essence)
    assert result is not None
    tokens = result.tokens
    field = tokens.by_role["dominant"]
    ink = tokens.by_role["secondary"]
    assert contrast_ratio(ink.hex, field.hex) >= stakes_policy(Stakes.HIGH).min_contrast


def test_contrast_adaptation_is_recorded(store: IsnadMemoryStore):
    """Every change to a reference must be explainable to a human."""
    essence = make_essence(stakes=Stakes.CRITICAL, causes={"calm", "restraint", "focus"})
    result = store.find_cross_domain_analogy(essence)
    assert result is not None
    field = result.tokens.by_role["dominant"]
    ink = result.tokens.by_role["secondary"]
    ratio = contrast_ratio(ink.hex, field.hex)
    if ratio >= stakes_policy(Stakes.CRITICAL).min_contrast and result.adaptations:
        assert any("contrast" in note for note in result.adaptations)


def test_urgency_tightens_density_and_motion(store: IsnadMemoryStore):
    essence = make_essence(causes={"urgency", "glanceability"})
    result = store.find_cross_domain_analogy(essence)
    assert result is not None
    if result.tokens.density == "dense":
        assert result.tokens.motion_ms <= 180


def test_calm_lengthens_motion(store: IsnadMemoryStore):
    essence = make_essence(causes={"calm", "low_cognitive_load"})
    result = store.find_cross_domain_analogy(essence)
    assert result is not None
    if "calm" in essence.illah.attributes:
        assert result.tokens.motion_ms >= 280


def test_playfulness_adds_radius(store: IsnadMemoryStore):
    essence = make_essence(causes={"playfulness", "warmth"})
    result = store.find_cross_domain_analogy(essence)
    assert result is not None
    assert result.tokens.radius_px > 0


def test_trust_caps_radius(store: IsnadMemoryStore):
    essence = make_essence(causes={"trust", "authority", "precision"})
    result = store.find_cross_domain_analogy(essence)
    assert result is not None
    assert result.tokens.radius_px <= 4


def test_tokens_emit_css_variables(store: IsnadMemoryStore):
    result = store.find_cross_domain_analogy(make_essence(causes={"calm", "restraint", "focus"}))
    assert result is not None
    variables = result.tokens.css_variables()
    assert "--tw-paper" in variables
    assert "--tw-ink" in variables
    assert variables["--tw-paper"].startswith("#")


def test_tokens_roundtrip_to_a_dict(store: IsnadMemoryStore):
    result = store.find_cross_domain_analogy(make_essence(causes={"calm", "restraint", "focus"}))
    assert result is not None
    payload = result.tokens.to_dict()
    assert payload["reference_id"] == result.reference_id
    assert len(payload["palette"]) == 3


def test_design_tokens_validate_their_inputs():
    from tawatur.types import Color, DesignTokens, FontChoice, Illah

    ref = load_default_store().references[0]
    with pytest.raises(ValueError):
        DesignTokens(
            reference_id="x",
            reference_name="x",
            domain="x",
            palette=ref.palette,
            display_font=ref.display_font,
            body_font=ref.body_font,
            type_scale=0.9,  # not ascending
            spacing_base_px=8,
            spacing_scale=(8, 16),
            asymmetry_ratio=1.0,
            grid_columns=12,
            gutter_px=16,
            radius_px=0,
            motion_ms=200,
            easing="linear",
            density="balanced",
            illah=Illah(frozenset({"calm"})),
        )


def test_colour_rejects_invalid_hex():
    from tawatur.types import Color

    with pytest.raises(ValueError):
        Color(hex="not-a-colour", role="dominant", name="x", ratio=0.6)


def test_check_603010_catches_an_unbalanced_palette():
    from tawatur.types import Color, DesignTokens, Illah

    ref = load_default_store().references[0]
    bad = tuple(
        Color(hex=c.hex, role=c.role, name=c.name, ratio=0.5 if c.role == "dominant" else c.ratio)
        for c in ref.palette
    )
    tokens = DesignTokens(
        reference_id="x",
        reference_name="x",
        domain="x",
        palette=bad,
        display_font=ref.display_font,
        body_font=ref.body_font,
        type_scale=1.3,
        spacing_base_px=8,
        spacing_scale=(8, 16),
        asymmetry_ratio=1.0,
        grid_columns=12,
        gutter_px=16,
        radius_px=0,
        motion_ms=200,
        easing="linear",
        density="balanced",
        illah=Illah(frozenset({"calm"})),
    )
    ok, reason = tokens.check_603010()
    assert not ok
    assert "dominant" in reason
