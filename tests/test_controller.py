"""The decision gate: feasibility, argmin J, EVOI, and the safe fallback.

The controller is where all the other modules are cashed in.  These tests
check that it never relaxes a constraint to make a choice possible, that a
cheap unsafe design loses to an expensive safe one, and that an empty feasible
set produces information-seeking or a question -- never a guess.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from tawatur.controller import (
    Candidate,
    ControllerState,
    ExplorationDirection,
    MujahidUIController,
    complexity_loss,
)
from tawatur.lattice import Grade
from tawatur.verifier import BurhanVerifier

from conftest import SLOP_HTML, make_essence


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _candidate(
    verifier: BurhanVerifier,
    essence,
    html: str,
    *,
    action_id: str = "a1",
    cost: float = 0.0,
    safe_by_construction: bool | None = None,
    grade_override: Grade | None = None,
    similarity: float = 0.0,
    verify_kwargs: dict | None = None,
) -> Candidate:
    result = verifier.verify(html, essence, **(verify_kwargs or {}))
    return Candidate(
        action_id=action_id,
        label=f"fixture {action_id}",
        verify=result,
        cost=cost,
        safe_by_construction=(
            result.safe_by_construction
            if safe_by_construction is None
            else safe_by_construction
        ),
        code=html,
        grade_override=grade_override,
        analogy_similarity=similarity,
    )


def _state(essence, *candidates, **overrides) -> ControllerState:
    defaults = dict(essence=essence, candidates=tuple(candidates))
    defaults.update(overrides)
    return ControllerState(**defaults)


@pytest.fixture
def controller() -> MujahidUIController:
    return MujahidUIController()


# ---------------------------------------------------------------------------
# Feasibility: never relax a constraint
# ---------------------------------------------------------------------------


def test_clean_design_is_feasible(controller, essence, clean_html):
    cand = _candidate(BurhanVerifier(), essence, clean_html)
    feasible, rejected = controller.feasible_set(_state(essence, cand))
    assert feasible == (cand,)
    assert rejected == {}


def test_slop_design_is_rejected_with_a_reason(controller, essence):
    cand = _candidate(BurhanVerifier(), essence, SLOP_HTML, action_id="slop")
    feasible, rejected = controller.feasible_set(_state(essence, cand))
    assert feasible == ()
    assert "slop" in rejected
    assert "Cat(a)" in rejected["slop"]


def test_every_rejection_has_a_reason(controller, essence, clean_html):
    good = _candidate(BurhanVerifier(), essence, clean_html, action_id="good")
    bad = _candidate(BurhanVerifier(), essence, SLOP_HTML, action_id="bad")
    _, rejected = controller.feasible_set(_state(essence, good, bad))
    assert set(rejected) == {"bad"}
    assert rejected["bad"].strip()


def test_grade_below_the_floor_is_rejected(controller, essence, clean_html):
    cand = _candidate(
        BurhanVerifier(), essence, clean_html, grade_override=Grade.QY
    )
    feasible, rejected = controller.feasible_set(_state(essence, cand))
    assert feasible == ()
    assert "g_min" in rejected["a1"]


def test_low_stakes_admits_qy_but_high_does_not(controller, clean_html):
    from tawatur.types import Stakes

    cand = _candidate(
        BurhanVerifier(), make_essence(stakes=Stakes.LOW), clean_html,
        grade_override=Grade.QY,
    )
    low = _state(make_essence(stakes=Stakes.LOW), cand)
    high = _state(make_essence(stakes=Stakes.HIGH), cand)
    assert controller.feasible_set(low)[0] == (cand,)
    assert controller.feasible_set(high)[0] == ()


def test_critical_requires_safe_by_construction(controller, clean_html):
    from tawatur.types import Stakes
    essence = make_essence(stakes=Stakes.CRITICAL)
    cand = _candidate(
        BurhanVerifier(), essence, clean_html, safe_by_construction=False
    )
    feasible, rejected = controller.feasible_set(_state(essence, cand))
    assert feasible == ()
    assert "safe-by-construction" in rejected["a1"]


def test_unreachable_epsilon_is_a_configuration_error(controller, clean_html):
    """A design cannot be blamed for a policy no design could satisfy."""
    from tawatur.types import Stakes
    essence = make_essence(stakes=Stakes.CRITICAL)
    cand = _candidate(
        BurhanVerifier(num_actions=50),
        essence,
        clean_html,
        verify_kwargs={"num_actions": 50},
    )
    assert cand.verify.epsilon_reachable is False
    feasible, rejected = controller.feasible_set(_state(essence, cand))
    assert feasible == ()
    assert "policy error" in rejected["a1"]


def test_controller_epsilon_override_is_checked_for_reachability(controller, essence, clean_html):
    """A controller-supplied epsilon must not hide behind a rho rejection."""
    cand = _candidate(BurhanVerifier(), essence, clean_html)
    assert cand.verify.max_achievable_rho < 0.99
    feasible, rejected = controller.feasible_set(_state(essence, cand, epsilon=0.99))
    assert feasible == ()
    assert "policy error" in rejected["a1"]


# ---------------------------------------------------------------------------
# Objective: argmin J
# ---------------------------------------------------------------------------


def test_objective_is_cost_over_budget_plus_gamma_times_loss(controller, essence, clean_html):
    cand = _candidate(BurhanVerifier(), essence, clean_html, cost=0.25)
    state = _state(essence, cand, budget=0.5, gamma=0.4)
    expected = cand.cost / state.budget + state.gamma * complexity_loss(cand, essence)
    assert controller.objective(cand, state) == pytest.approx(expected)


def test_decide_selects_the_cheaper_feasible_design(controller, essence, clean_html):
    cheap = _candidate(BurhanVerifier(), essence, clean_html, action_id="cheap", cost=0.1)
    dear = _candidate(BurhanVerifier(), essence, clean_html, action_id="dear", cost=0.9)
    decision = controller.decide(_state(essence, cheap, dear))
    assert decision.kind == "select"
    assert decision.action.action_id == "cheap"
    assert set(decision.feasible_ids) == {"cheap", "dear"}
    assert decision.score < controller.objective(dear, _state(essence, cheap, dear))


def test_safety_beats_cost(controller, essence, clean_html):
    unsafe = _candidate(BurhanVerifier(), essence, SLOP_HTML, action_id="free-slop", cost=0.0)
    safe = _candidate(BurhanVerifier(), essence, clean_html, action_id="paid-clean", cost=1.0)
    decision = controller.decide(_state(essence, unsafe, safe))
    assert decision.kind == "select"
    assert decision.action.action_id == "paid-clean"
    assert "free-slop" in decision.rejected


def test_analogy_similarity_breaks_an_exact_tie(controller, essence, clean_html):
    base = _candidate(BurhanVerifier(), essence, clean_html, action_id="weak", cost=0.1)
    strong = replace(base, action_id="strong", analogy_similarity=0.8)
    decision = controller.decide(_state(essence, base, strong))
    assert decision.action.action_id == "strong"
    assert any("cause-derivation" in r for r in decision.rationale)


def test_tie_break_never_overrides_safety(controller, essence, clean_html):
    good = _candidate(BurhanVerifier(), essence, clean_html, action_id="good", cost=0.1)
    bad = replace(
        _candidate(BurhanVerifier(), essence, SLOP_HTML, action_id="bad", cost=0.1),
        analogy_similarity=1.0,
    )
    decision = controller.decide(_state(essence, good, bad))
    assert decision.action.action_id == "good"


def test_complexity_loss_is_bounded(controller, essence, clean_html):
    from tawatur.types import Illah

    cand = _candidate(BurhanVerifier(), essence, clean_html)
    assert 0.0 <= complexity_loss(cand, essence) <= 1.0

    huge = replace(
        cand,
        verify=replace(
            cand.verify,
            metrics={
                **cand.verify.metrics,
                "nodes": 10_000.0,
                "distinct_colors": 500.0,
                "distinct_font_sizes": 100.0,
                "interactive_controls": 500.0,
            },
        ),
    )
    # With no cause-based multiplier the raw proxies saturate at exactly 1.
    neutral = replace(essence, illah=Illah(frozenset({"trust"})))
    assert complexity_loss(huge, neutral) == pytest.approx(1.0)


def test_low_cognitive_load_raises_the_loss(controller, essence, clean_html):
    from tawatur.types import Illah
    cand = _candidate(BurhanVerifier(), essence, clean_html)
    plain = complexity_loss(cand, essence)
    demanding = complexity_loss(
        cand, replace(essence, illah=Illah(frozenset({"low_cognitive_load"})))
    )
    assert demanding > plain


# ---------------------------------------------------------------------------
# EVOI: buy information when nothing is safe enough
# ---------------------------------------------------------------------------

def test_evoi_formula(controller, essence):
    from tawatur.qiyas_memory import load_default_store

    tokens = load_default_store().references[0].to_tokens()
    d = ExplorationDirection(
        direction_id="e1",
        label="a new direction",
        reference_id=tokens.reference_id,
        tokens=tokens,
        p_feasible=0.8,
        expected_utility=1.0,
        cost=0.1,
    )
    state = _state(essence, current_value=0.2)
    assert controller.compute_evoi(d, state) == pytest.approx(0.8 * 0.8 - 0.1)


def test_evoi_is_zero_when_current_value_already_exceeds_the_gain(controller, essence):
    from tawatur.qiyas_memory import load_default_store

    tokens = load_default_store().references[0].to_tokens()
    d = ExplorationDirection(
        direction_id="e1", label="x", reference_id=tokens.reference_id,
        tokens=tokens, p_feasible=0.5, expected_utility=0.4, cost=0.0,
    )
    assert controller.compute_evoi(d, _state(essence, current_value=0.9)) == 0.0


def test_exploration_direction_validates_probability():
    from tawatur.qiyas_memory import load_default_store

    tokens = load_default_store().references[0].to_tokens()
    with pytest.raises(ValueError):
        ExplorationDirection("e", "x", tokens.reference_id, tokens, p_feasible=1.5)


def test_empty_feasible_set_with_positive_evoi_explores(controller, essence, clean_html):
    from tawatur.qiyas_memory import load_default_store

    tokens = load_default_store().references[0].to_tokens()
    slop = _candidate(BurhanVerifier(), essence, SLOP_HTML, action_id="slop")
    d = ExplorationDirection(
        direction_id="e1", label="x", reference_id=tokens.reference_id,
        tokens=tokens, p_feasible=0.8, cost=0.1,
    )
    decision = controller.decide(
        _state(essence, slop, exploration_directions=(d,))
    )
    assert decision.kind == "explore"
    assert decision.evoi > 0.0
    assert decision.exploration == (d,)
    assert decision.action is None


def test_negative_evoi_is_not_bought(controller, essence, clean_html):
    from tawatur.qiyas_memory import load_default_store

    tokens = load_default_store().references[0].to_tokens()
    slop = _candidate(BurhanVerifier(), essence, SLOP_HTML, action_id="slop")
    d = ExplorationDirection(
        direction_id="costly", label="x", reference_id=tokens.reference_id,
        tokens=tokens, p_feasible=0.1, cost=2.0,
    )
    decision = controller.decide(
        _state(essence, slop, exploration_directions=(d,))
    )
    assert decision.kind == "fallback_minimal"
    assert controller.compute_evoi(d, _state(essence, slop)) < 0.0


def test_unaffordable_directions_are_not_safe(controller, essence):
    from tawatur.qiyas_memory import load_default_store

    tokens = load_default_store().references[0].to_tokens()
    cheap = ExplorationDirection("cheap", "x", tokens.reference_id, tokens, 0.9, cost=0.2)
    dear = ExplorationDirection("dear", "x", tokens.reference_id, tokens, 0.9, cost=5.0)
    state = _state(essence, budget=1.0, exploration_directions=(cheap, dear))
    assert controller.safe_exploration_set(state) == (cheap,)


def test_no_time_left_means_no_exploration(controller, essence):
    from tawatur.qiyas_memory import load_default_store

    tokens = load_default_store().references[0].to_tokens()
    d = ExplorationDirection("e", "x", tokens.reference_id, tokens, 1.0, cost=0.0)
    assert controller.safe_exploration_set(_state(essence, t_max=0, exploration_directions=(d,))) == ()


# ---------------------------------------------------------------------------
# Fallback: the artifact that cannot fail, or a question
# ---------------------------------------------------------------------------


def test_nothing_at_all_falls_back_to_a_safe_page(controller, essence):
    decision = controller.decide(_state(essence))
    assert decision.kind == "fallback_minimal"
    assert decision.action is not None
    assert decision.action.action_id == "a_empty"
    assert decision.fallback_html is not None
    assert decision.is_delivery


def test_fallback_html_actually_verifies_as_y(controller, essence):
    decision = controller.decide(_state(essence))
    result = BurhanVerifier().verify(decision.fallback_html, essence)
    assert result.grade is Grade.Y
    assert result.safe_by_construction is True


def test_ambiguous_high_stakes_request_gets_a_question(controller, clean_html):
    from tawatur.types import Stakes
    essence = make_essence(
        stakes=Stakes.HIGH, constraints=(), tone=(), audience=None, domain="healthcare"
    )
    assert essence.ambiguity >= 0.5
    decision = controller.decide(_state(essence))
    assert decision.kind == "ask_user"
    assert decision.question
    assert "must" in decision.question.lower() or "who" in decision.question.lower()
    assert not decision.is_delivery


def test_specified_high_stakes_request_gets_the_page(controller):
    from tawatur.types import Stakes
    essence = make_essence(stakes=Stakes.HIGH)
    assert essence.ambiguity < 0.5
    assert controller.decide(_state(essence)).kind == "fallback_minimal"


def test_critical_question_mentions_the_constraints(controller):
    from tawatur.types import Stakes

    # One constraint + no tone + a generic domain = 0.55 ambiguity: high enough
    # to ask, but with both a constraint and an audience present so the question
    # is about which constraint is fixed, not about what the task is or who uses it.
    essence = make_essence(
        stakes=Stakes.CRITICAL,
        constraints=("show the dose",),
        audience="surgeons",
        tone=(),
        domain="generic",
    )
    assert essence.ambiguity >= 0.5
    decision = controller.decide(_state(essence))
    assert decision.kind == "ask_user"
    assert "fixed" in decision.question
    assert "show the dose" in decision.question


def test_fallback_reuses_a_candidate_token_set(controller, essence):
    from tawatur.qiyas_memory import load_default_store

    tokens = load_default_store().references[0].to_tokens()
    # The candidate must be rejected, otherwise decide() returns it directly
    # and never reaches safe_fallback(), where token reuse happens.
    cand = replace(
        _candidate(BurhanVerifier(), essence, SLOP_HTML, action_id="slop"),
        tokens=tokens,
    )
    decision = controller.decide(_state(essence, cand))
    assert decision.kind == "fallback_minimal"
    assert decision.action.tokens is tokens


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def test_decision_explain_is_human_readable(controller, essence, clean_html):
    cand = _candidate(BurhanVerifier(), essence, clean_html, cost=0.1)
    text = controller.decide(_state(essence, cand)).explain()
    assert "decision: select" in text
    assert "a1" in text
    assert "feasible" in text


def test_rejected_ledger_is_shown(controller, essence):
    bad = _candidate(BurhanVerifier(), essence, SLOP_HTML, action_id="slop")
    text = controller.decide(_state(essence, bad)).explain()
    assert "rejected:" in text
    assert "slop" in text


def test_controller_state_validates_its_numbers(essence):
    with pytest.raises(ValueError):
        _state(essence, gamma=-1.0)
    with pytest.raises(ValueError):
        _state(essence, budget=-1.0)
