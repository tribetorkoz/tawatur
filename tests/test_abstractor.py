"""Essence/accident decomposition -- both paths, same contract."""

from __future__ import annotations

import json

import pytest

from tawatur.abstractor import (
    EssenceAccidentDecomposer,
    infer_domain,
    infer_illah,
    infer_stakes,
)
from tawatur.catalogue import BASELINE_ACCIDENTS
from tawatur.llm_adapter import AdapterUnavailable, ScriptedAdapter
from tawatur.types import Stakes


# ---------------------------------------------------------------------------
# Deterministic inference
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        ("a landing page for a design studio", Stakes.LOW),
        ("a marketing splash for a waitlist", Stakes.LOW),
        ("a patient dosage calculator", Stakes.CRITICAL),
        ("a flight deck instrument panel", Stakes.CRITICAL),
        ("an insulin dosing guide for children", Stakes.CRITICAL),
        ("a payments dashboard for finance", Stakes.HIGH),
        ("an invoice approval workflow", Stakes.HIGH),
        ("a password reset screen", Stakes.HIGH),
        ("a colour picker for a hobby app", Stakes.MEDIUM),
    ],
)
def test_infer_stakes(prompt: str, expected: Stakes):
    assert infer_stakes(prompt) is expected


def test_infer_stakes_escalates_on_the_stronger_signal():
    """'medical landing page' must not be LOW just because 'landing page' appears."""
    assert infer_stakes("a medical landing page") is Stakes.CRITICAL


def test_infer_stakes_defaults_to_medium():
    assert infer_stakes("a settings screen") is Stakes.MEDIUM


def test_infer_illah_finds_causes():
    assert "glanceability" in infer_illah("an at-a-glance ops dashboard").attributes
    assert "trust" in infer_illah("a compliance audit console").attributes
    assert "playfulness" in infer_illah("a playful game for kids").attributes


def test_infer_illah_always_returns_something():
    """A request with no signal is still a request for clarity."""
    illah = infer_illah("xyzzy")
    assert illah.attributes == frozenset({"functional_clarity", "restraint"})


def test_infer_illah_never_invents_attributes():
    from tawatur.types import ILLAH_SET

    illah = infer_illah("a calm, precise, dense, trustworthy trading terminal")
    assert illah.attributes <= ILLAH_SET


@pytest.mark.parametrize(
    ("prompt", "domain"),
    [
        ("a patient intake form", "healthcare"),
        ("an invoice ledger", "finance"),
        ("a developer logs viewer", "devtools"),
        ("a magazine essay page", "editorial"),
        ("a warehouse dispatch board", "logistics"),
        ("something else entirely", "generic"),
    ],
)
def test_infer_domain(prompt: str, domain: str):
    assert infer_domain(prompt) == domain


# ---------------------------------------------------------------------------
# Heuristic path
# ---------------------------------------------------------------------------


def test_heuristic_decomposition_returns_the_pair(decomposer: EssenceAccidentDecomposer):
    essence, accidents = decomposer.decompose(
        "A calm dashboard for on-call engineers that must show the current incident."
    )
    assert essence.statement
    assert essence.source == "heuristic"
    assert essence.confidence < 1.0
    assert accidents is not None


def test_heuristic_path_still_bans_the_baseline():
    """A decomposer that forgets the violet gradient must not thereby permit it."""
    decomposer = EssenceAccidentDecomposer()
    _, accidents = decomposer.decompose("a dashboard")
    assert "violet-saas-hex" in accidents.pattern_ids
    assert "glassmorphism" in accidents.pattern_ids
    assert "Inter" in accidents.banned_fonts


def test_heuristic_extracts_constraints():
    essence, _ = EssenceAccidentDecomposer().decompose(
        "A tool that must list open incidents and allow filtering by severity."
    )
    joined = " ".join(essence.functional_constraints).lower()
    assert "list" in joined or "filter" in joined


def test_heuristic_reports_missing_constraints_as_a_warning():
    result = EssenceAccidentDecomposer().decompose("Something calm.")
    assert any("functional constraint" in w for w in result.warnings)


def test_heuristic_extracts_audience():
    essence, _ = EssenceAccidentDecomposer().decompose(
        "A dashboard for on-call engineers, calm and dense."
    )
    assert essence.audience is not None
    assert "engineers" in essence.audience.lower()


def test_heuristic_extracts_tone():
    essence, _ = EssenceAccidentDecomposer().decompose("A calm, quiet reading interface.")
    assert "calm" in essence.emotional_tone


def test_heuristic_extracts_forbidden():
    essence, _ = EssenceAccidentDecomposer().decompose(
        "A landing page, no gradients, avoid stock photos."
    )
    joined = " ".join(essence.forbidden).lower()
    assert "gradients" in joined


def test_empty_prompt_raises():
    with pytest.raises(ValueError):
        EssenceAccidentDecomposer().decompose("   ")


# ---------------------------------------------------------------------------
# LLM path
# ---------------------------------------------------------------------------


def _payload(**overrides) -> str:
    payload = {
        "essence": {
            "statement": "An operations console for incident responders.",
            "functional_constraints": ["show the active incident", "page the owner"],
            "emotional_tone": ["calm", "precise"],
            "target_domain": "devtools",
            "audience": "on-call engineers",
            "stakes": "medium",
            "illah": ["glanceability", "calm", "precision"],
            "forbidden": ["purple gradients"],
        },
        "accidents": {
            "surface_cliches": ["violet gradient hero", "glass cards"],
            "banned_fonts": ["Inter"],
            "banned_layouts": ["three-column feature grid"],
            "banned_pattern_ids": ["glassmorphism", "gradient-text"],
        },
    }
    payload["essence"].update(overrides.pop("essence", {}))
    payload["accidents"].update(overrides.pop("accidents", {}))
    return json.dumps(payload)


def test_llm_path_parses_a_valid_payload():
    adapter = ScriptedAdapter([_payload()])
    result = EssenceAccidentDecomposer(adapter).decompose("an ops console")
    assert result.path == "llm"
    assert result.essence.source == "llm"
    assert result.essence.target_domain == "devtools"
    assert result.essence.illah.attributes == frozenset(
        {"glanceability", "calm", "precision"}
    )


def test_llm_path_records_the_request_it_made():
    adapter = ScriptedAdapter([_payload()])
    EssenceAccidentDecomposer(adapter).decompose("an ops console")
    assert len(adapter.calls) == 1
    assert "ops console" in adapter.calls[0].user


def test_llm_path_merges_the_baseline_ban_list():
    adapter = ScriptedAdapter([_payload()])
    _, accidents = EssenceAccidentDecomposer(adapter).decompose("an ops console")
    # The model named two patterns; the baseline must still be present in full.
    assert accidents.pattern_ids >= BASELINE_ACCIDENTS.pattern_ids


def test_llm_path_escalates_stakes_when_the_prompt_is_worse_than_the_model_said():
    """Under-stating stakes is the expensive error, so the prompt wins."""
    adapter = ScriptedAdapter([_payload(essence={"stakes": "low"})])
    result = EssenceAccidentDecomposer(adapter).decompose(
        "a patient medication schedule"
    )
    assert result.essence.stakes is Stakes.CRITICAL
    assert any("escalated" in w for w in result.warnings)


def test_llm_path_does_not_downgrade_stakes():
    adapter = ScriptedAdapter([_payload(essence={"stakes": "critical"})])
    result = EssenceAccidentDecomposer(adapter).decompose("a landing page")
    assert result.essence.stakes is Stakes.CRITICAL


def test_llm_path_ignores_unknown_pattern_ids():
    adapter = ScriptedAdapter([_payload(accidents={"banned_pattern_ids": ["not-a-thing"]})])
    result = EssenceAccidentDecomposer(adapter).decompose("an ops console")
    assert any("unknown pattern id" in w for w in result.warnings)
    assert "not-a-thing" not in result.accidents.pattern_ids


def test_llm_path_repairs_a_missing_statement():
    adapter = ScriptedAdapter([_payload(essence={"statement": ""})])
    result = EssenceAccidentDecomposer(adapter).decompose(
        "An operations console for incident responders."
    )
    assert result.essence.statement.startswith("An operations console")
    assert any("statement missing" in w for w in result.warnings)


def test_llm_path_falls_back_on_garbage():
    adapter = ScriptedAdapter(["I'm afraid I can't help with that."])
    result = EssenceAccidentDecomposer(adapter).decompose("a calm dashboard")
    assert result.path == "heuristic"
    assert any("fell back" in w for w in result.warnings)


def test_llm_path_falls_back_when_the_adapter_is_exhausted():
    adapter = ScriptedAdapter([])
    result = EssenceAccidentDecomposer(adapter).decompose("a calm dashboard")
    assert result.path == "heuristic"


def test_strict_mode_raises_instead_of_degrading():
    adapter = ScriptedAdapter(["not json"])
    with pytest.raises(Exception):
        EssenceAccidentDecomposer(adapter, strict=True).decompose("a dashboard")


def test_unavailable_adapter_is_reported():
    class Unavailable(ScriptedAdapter):
        def is_available(self) -> bool:
            return False

    result = EssenceAccidentDecomposer(Unavailable([_payload()])).decompose(
        "a calm dashboard"
    )
    assert result.path == "heuristic"
    assert any("unavailable" in w for w in result.warnings)


# ---------------------------------------------------------------------------
# Ambiguity -- the input to the "ask, don't guess" branch
# ---------------------------------------------------------------------------


def test_ambiguity_falls_with_more_specification():
    vague, _ = EssenceAccidentDecomposer().decompose("make it nice")
    detailed, _ = EssenceAccidentDecomposer().decompose(
        "A dashboard for on-call engineers that must list incidents, must filter by "
        "severity, must page the owner, and must export a report. Calm and precise."
    )
    assert vague.ambiguity > detailed.ambiguity


def test_ambiguity_is_bounded():
    essence, _ = EssenceAccidentDecomposer().decompose("x")
    assert 0.0 <= essence.ambiguity <= 1.0


def test_decomposition_unpacks_as_a_pair(decomposer: EssenceAccidentDecomposer):
    essence, accidents = decomposer.decompose("a calm dashboard")
    assert essence.stakes is not None
    assert accidents.pattern_ids
