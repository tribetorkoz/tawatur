"""The epistemic lattice: order, fixed point, and mutawatir corroboration."""

from __future__ import annotations

import pytest

from tawatur.lattice import (
    Claim,
    Corroboration,
    Grade,
    GroundKind,
    check_mutawatir,
    compute_lfp_grade,
    grade_from_grounds,
    max_grade,
    min_grade,
)


# ---------------------------------------------------------------------------
# The order
# ---------------------------------------------------------------------------


def test_grade_order_is_bot_qy_z_y():
    assert Grade.BOT < Grade.QY < Grade.Z < Grade.Y
    assert int(Grade.BOT) == 0
    assert int(Grade.Y) == 3


def test_grade_symbols():
    assert Grade.BOT.symbol == "\u22a5"
    assert Grade.QY.symbol == "Qy"
    assert Grade.Z.symbol == "Z"
    assert Grade.Y.symbol == "Y"


def test_grade_ground_mapping():
    assert Grade.BOT.ground is None
    assert Grade.QY.ground is GroundKind.ANALOGY
    assert Grade.Z.ground is GroundKind.HEURISTIC
    assert Grade.Y.ground is GroundKind.PROOF


def test_max_and_min_grade():
    assert max_grade([Grade.QY, Grade.Y, Grade.BOT]) is Grade.Y
    assert min_grade([Grade.QY, Grade.Y, Grade.BOT]) is Grade.BOT
    assert max_grade([]) is Grade.BOT
    assert min_grade([]) is Grade.BOT


# ---------------------------------------------------------------------------
# One step of Gamma
# ---------------------------------------------------------------------------


def test_proof_dominates_everything():
    assert grade_from_grounds(proof=True, heuristic=0.0, analogy=0.0) is Grade.Y
    assert grade_from_grounds(proof=True, heuristic=1.0, analogy=1.0) is Grade.Y


def test_heuristic_needs_to_clear_tau_i():
    assert grade_from_grounds(heuristic=0.69, tau_i=0.70) is Grade.BOT
    assert grade_from_grounds(heuristic=0.70, tau_i=0.70) is Grade.Z
    assert grade_from_grounds(heuristic=0.99, tau_i=0.70) is Grade.Z


def test_heuristic_outranks_analogy():
    assert grade_from_grounds(heuristic=0.9, analogy=1.0) is Grade.Z


def test_analogy_alone_is_qy():
    assert grade_from_grounds(analogy=0.4) is Grade.QY


def test_conflict_zeroes_every_ground():
    assert grade_from_grounds(proof=True, heuristic=1.0, analogy=1.0, conflict=True) is Grade.BOT


def test_no_ground_is_bot():
    assert grade_from_grounds() is Grade.BOT


# ---------------------------------------------------------------------------
# Kleene fixed point
# ---------------------------------------------------------------------------


def test_grounded_claim_is_its_own_grade():
    grades = compute_lfp_grade([Claim("a", "proven", proof=True)])
    assert grades["a"] is Grade.Y


def test_derived_claim_is_as_weak_as_its_weakest_dependency():
    grades = compute_lfp_grade(
        [
            Claim("root", "proven", proof=True),
            Claim("weak", "heuristic only", heuristic=0.9),
            Claim("derived", "depends on both", depends_on=("root", "weak")),
        ]
    )
    assert grades["root"] is Grade.Y
    assert grades["weak"] is Grade.Z
    # min(Y, Z) = Z: a chain of proofs does not launder a heuristic link.
    assert grades["derived"] is Grade.Z


def test_derivation_never_exceeds_its_own_grounds():
    grades = compute_lfp_grade(
        [
            Claim("a", "grounded", proof=True),
            Claim("b", "depends", depends_on=("a",)),
        ]
    )
    assert grades["b"] is Grade.Y


def test_unsupported_cycle_stays_bot():
    """A circle of mutual assertion with no grounded member proves nothing."""
    grades = compute_lfp_grade(
        [
            Claim("a", "a because b", depends_on=("b",)),
            Claim("b", "b because c", depends_on=("c",)),
            Claim("c", "c because a", depends_on=("a",)),
        ]
    )
    assert grades == {"a": Grade.BOT, "b": Grade.BOT, "c": Grade.BOT}


def test_cycle_with_a_grounded_member_lifts():
    """The same cycle, plus one proof, is no longer circular."""
    grades = compute_lfp_grade(
        [
            Claim("a", "a because b", depends_on=("b",)),
            Claim("b", "grounded", proof=True, depends_on=("a",)),
        ]
    )
    assert grades["b"] is Grade.Y
    assert grades["a"] is Grade.Y


def test_unknown_dependency_raises():
    with pytest.raises(ValueError, match="unknown claim"):
        compute_lfp_grade([Claim("a", "x", depends_on=("nope",))])


def test_self_dependency_raises():
    with pytest.raises(ValueError, match="depends on itself"):
        compute_lfp_grade([Claim("a", "x", depends_on=("a",))])


def test_duplicate_claim_id_raises():
    with pytest.raises(ValueError, match="duplicate claim_id"):
        compute_lfp_grade([Claim("a", "x"), Claim("a", "y")])


def test_empty_graph_is_empty():
    assert compute_lfp_grade([]) == {}


# ---------------------------------------------------------------------------
# Mutawatir corroboration
# ---------------------------------------------------------------------------


def _corr(
    source_id: str,
    *,
    reliability: float = 0.95,
    supports: bool = True,
    evidence: frozenset[str] = frozenset(),
    lineage: frozenset[str] = frozenset(),
) -> Corroboration:
    return Corroboration(
        source_id=source_id,
        supports=supports,
        reliability=reliability,
        evidence=evidence,
        lineage=lineage,
    )


def test_mutawatir_requires_k0_sources():
    two = [_corr("a", evidence=frozenset({"e1"})), _corr("b", evidence=frozenset({"e2"}))]
    assert check_mutawatir(two, k0=3).ok is False
    assert check_mutawatir(two, k0=2).ok is True


def test_mutawatir_rejects_low_reliability():
    sources = [
        _corr("a", evidence=frozenset({"e1"})),
        _corr("b", reliability=0.50, evidence=frozenset({"e2"})),
        _corr("c", evidence=frozenset({"e3"})),
    ]
    result = check_mutawatir(sources, k0=3, rho_rel=0.85)
    assert result.ok is False
    assert any("reliability" in reason for reason in result.reasons)


def test_mutawatir_rejects_shared_evidence():
    """Two reports resting on the same evidence are one report."""
    sources = [
        _corr("a", evidence=frozenset({"ledger.pdf"})),
        _corr("b", evidence=frozenset({"ledger.pdf"})),
        _corr("c", evidence=frozenset({"e3"})),
    ]
    result = check_mutawatir(sources, k0=3)
    assert result.ok is False
    assert any("share evidence" in reason for reason in result.reasons)


def test_mutawatir_rejects_shared_lineage():
    """Two vendors reselling one upstream source is still one source."""
    sources = [
        _corr("a", evidence=frozenset({"e1"}), lineage=frozenset({"same-upstream"})),
        _corr("b", evidence=frozenset({"e2"}), lineage=frozenset({"same-upstream"})),
        _corr("c", evidence=frozenset({"e3"})),
    ]
    result = check_mutawatir(sources, k0=3)
    assert result.ok is False
    assert any("share lineage" in reason for reason in result.reasons)


def test_mutawatir_rejects_conflict():
    sources = [
        _corr("a", evidence=frozenset({"e1"})),
        _corr("b", evidence=frozenset({"e2"})),
        _corr("c", evidence=frozenset({"e3"})),
    ]
    assert check_mutawatir(sources, k0=3).ok is True
    assert check_mutawatir(sources, k0=3, conflict=True).ok is False


def test_mutawatir_ignores_non_supporting_sources():
    sources = [
        _corr("a", evidence=frozenset({"e1"})),
        _corr("b", evidence=frozenset({"e2"})),
        _corr("c", supports=False, evidence=frozenset({"e3"})),
    ]
    result = check_mutawatir(sources, k0=3)
    assert result.ok is False
    assert result.eligible == ("a", "b")


def test_mutawatir_requires_positive_k0():
    with pytest.raises(ValueError):
        check_mutawatir([], k0=0)


def test_corroboration_validates_reliability():
    with pytest.raises(ValueError):
        Corroboration(source_id="x", supports=True, reliability=1.5)


def test_claim_with_mutawatir_evidence_earns_proof():
    claim = Claim(
        "q",
        "corroborated",
        corroborations=(
            _corr("a", evidence=frozenset({"e1"})),
            _corr("b", evidence=frozenset({"e2"})),
            _corr("c", evidence=frozenset({"e3"})),
        ),
        mutawatir_k0=3,
    )
    assert claim.is_mutawatir is True
    assert claim.grounded_grade is Grade.Y


def test_claim_without_enough_corroboration_is_not_proof():
    claim = Claim(
        "q",
        "under-corroborated",
        corroborations=(
            _corr("a", evidence=frozenset({"e1"})),
            _corr("b", evidence=frozenset({"e2"})),
        ),
        mutawatir_k0=3,
    )
    assert claim.is_mutawatir is False
    assert claim.grounded_grade is Grade.BOT
