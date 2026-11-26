"""The epistemic certainty lattice.

    bot  <  Qy  <  Z  <  Y

``Y``   (``G_pr``) deterministic proof, or ``Mutawātir`` corroboration.
``Z``   (``G_at``) high-confidence heuristic support.
``Qy``  (``G_an``) cross-domain analogical derivation.
``bot`` unverified.  In this layer, ``bot`` is what "AI Slop" grades as.

The grading operator is a least fixed point::

    Grade_t := lfp(Gamma_t),      Gamma_t(q) = max{G_pr(q), G_at(q), G_an(q)}

Because ``Gamma_t`` is monotone and the lattice is finite, Kleene iteration
from the bottom element converges.  A cycle of claims with no grounded base
case therefore stays at ``bot`` -- circular justification proves nothing.
That is the intended behaviour, not an accident.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Iterable, Mapping, Sequence

__all__ = [
    "Grade",
    "GroundKind",
    "Ground",
    "Corroboration",
    "MutawatirResult",
    "Claim",
    "grade_from_grounds",
    "compute_lfp_grade",
    "check_mutawatir",
    "max_grade",
    "min_grade",
]


class Grade(IntEnum):
    """The certainty order.  Values are ordered: BOT < QY < Z < Y."""

    BOT = 0
    QY = 1
    Z = 2
    Y = 3

    # -- presentation -----------------------------------------------------
    @property
    def symbol(self) -> str:
        return {0: "\u22a5", 1: "Qy", 2: "Z", 3: "Y"}[int(self)]

    @property
    def label(self) -> str:
        return {
            0: "unverified (slop / no ground)",
            1: "analogical (qiyas)",
            2: "heuristic (Zann)",
            3: "proven (Yaqin / mutawatir)",
        }[int(self)]

    @property
    def ground(self) -> "GroundKind | None":
        return {
            0: None,
            1: GroundKind.ANALOGY,
            2: GroundKind.HEURISTIC,
            3: GroundKind.PROOF,
        }[int(self)]

    # -- comparison -------------------------------------------------------
    def at_least(self, other: "Grade") -> bool:
        return int(self) >= int(other)

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return self.symbol


class GroundKind(IntEnum):
    """Which of the three grounds justified a grade."""

    ANALOGY = 1  # G_an  -> Qy
    HEURISTIC = 2  # G_at  -> Z
    PROOF = 3  # G_pr  -> Y


# The thresholds named in the specification.
TAU_I_DEFAULT = 0.70  # tau_I : heuristic support threshold for Z
RHO_REL_DEFAULT = 0.85  # rho_rel : minimum per-source reliability for mutawatir
K0_DEFAULT = 3  # k_0 : minimum independent corroborations for mutawatir


@dataclass(frozen=True, slots=True)
class Ground:
    """One of the three grounds for a single claim.

    ``value`` is the strength of that ground in [0, 1]; ``0.0`` means the
    ground is absent.  A ground is *sufficient* only when it clears its own
    threshold, which is why ``sufficient`` is computed rather than stored.
    """

    kind: GroundKind
    value: float = 0.0
    detail: str = ""
    threshold: float = 0.0

    @property
    def sufficient(self) -> bool:
        return self.value > 0.0 and self.value >= self.threshold


def _ground_to_grade(ground: Ground | None) -> Grade:
    if ground is None or not ground.sufficient:
        return Grade.BOT
    return {GroundKind.ANALOGY: Grade.QY, GroundKind.HEURISTIC: Grade.Z, GroundKind.PROOF: Grade.Y}[
        ground.kind
    ]


def grade_from_grounds(
    proof: bool = False,
    heuristic: float = 0.0,
    analogy: float = 0.0,
    *,
    conflict: bool = False,
    tau_i: float = TAU_I_DEFAULT,
) -> Grade:
    """One step of ``Gamma_t``: ``max{G_pr, G_at, G_an}``.

    A detected conflict zeroes every ground, because a contradicted claim is
    not a graded claim -- it is an unresolved one.
    """
    if conflict:
        return Grade.BOT
    if proof:
        return Grade.Y
    if heuristic > 0.0 and heuristic >= tau_i:
        return Grade.Z
    if analogy > 0.0:
        return Grade.QY
    return Grade.BOT


# ---------------------------------------------------------------------------
# Mutawatir corroboration
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Corroboration:
    """A single independent report that supports a claim.

    Independence is enforced on two axes, exactly as the specification
    requires:

    * ``evidence`` -- the set of evidence items the report rests on.  Two
      reports sharing any evidence item are not independent, however
      differently they are worded.
    * ``lineage``  -- upstream provenance (same vendor, same corpus, same
      upstream source).  Two reports from the same lineage are one report
      wearing two hats.
    """

    source_id: str
    supports: bool
    reliability: float
    evidence: frozenset[str] = frozenset()
    lineage: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not 0.0 <= self.reliability <= 1.0:
            raise ValueError(f"reliability must be in [0,1], got {self.reliability!r}")
        if not self.source_id:
            raise ValueError("source_id must be non-empty")


@dataclass(frozen=True, slots=True)
class MutawatirResult:
    ok: bool
    reasons: tuple[str, ...] = ()
    eligible: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        return self.ok


def check_mutawatir(
    corroborations: Sequence[Corroboration],
    *,
    k0: int = K0_DEFAULT,
    rho_rel: float = RHO_REL_DEFAULT,
    conflict: bool = False,
) -> MutawatirResult:
    """Evaluate

        Mutawatir_t(q)  <=>  exists c_1..c_k :
            [all i: c_i proves q]  and  [all i != j: E(c_i) n E(c_j) = {}]
            and Ind(c_1..c_k)  and  min_i rel(c_i) >= rho_rel
            and k >= k_0 >= 1  and  not Conflict_t(q)

    Returns a result object rather than a bare bool so callers can explain a
    rejection to a human.  An unexplainable rejection is indistinguishable
    from a bug.
    """
    if k0 < 1:
        raise ValueError("k_0 must be >= 1")

    if conflict:
        return MutawatirResult(False, ("conflict detected on the claim",))

    if len(corroborations) < k0:
        return MutawatirResult(
            False,
            (f"only {len(corroborations)} corroboration(s); k_0 = {k0}",),
        )

    reasons: list[str] = []
    eligible: list[Corroboration] = []

    for c in corroborations:
        if not c.supports:
            reasons.append(f"{c.source_id} does not support the claim")
            continue
        if c.reliability < rho_rel:
            reasons.append(
                f"{c.source_id} reliability {c.reliability:.2f} < rho_rel {rho_rel:.2f}"
            )
            continue
        eligible.append(c)

    if len(eligible) < k0:
        reasons.append(f"only {len(eligible)} corroboration(s) clear rho_rel; k_0 = {k0}")
        return MutawatirResult(False, tuple(reasons), tuple(c.source_id for c in eligible))

    # Pairwise disjointness of evidence.
    for i in range(len(eligible)):
        for j in range(i + 1, len(eligible)):
            a, b = eligible[i], eligible[j]
            shared = a.evidence & b.evidence
            if shared:
                reasons.append(
                    f"{a.source_id} and {b.source_id} share evidence "
                    f"{sorted(shared)} -- not independent"
                )

    # Pairwise disjointness of lineage.
    for i in range(len(eligible)):
        for j in range(i + 1, len(eligible)):
            a, b = eligible[i], eligible[j]
            shared = a.lineage & b.lineage
            if shared:
                reasons.append(
                    f"{a.source_id} and {b.source_id} share lineage "
                    f"{sorted(shared)} -- one source wearing two hats"
                )

    if reasons:
        return MutawatirResult(False, tuple(reasons), tuple(c.source_id for c in eligible))

    return MutawatirResult(True, (), tuple(c.source_id for c in eligible))


# ---------------------------------------------------------------------------
# The fixed-point grading operator
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Claim:
    """A single graded proposition about the artifact.

    ``depends_on`` expresses derivation: this claim is entailed by those.
    A derived claim is only as strong as its weakest support, which is why
    ``Gamma`` uses ``min`` over dependencies and ``max`` over grounds.
    """

    claim_id: str
    statement: str
    proof: bool = False
    heuristic: float = 0.0
    analogy: float = 0.0
    depends_on: tuple[str, ...] = ()
    conflict: bool = False
    corroborations: tuple[Corroboration, ...] = ()
    mutawatir_k0: int = K0_DEFAULT
    mutawatir_rho_rel: float = RHO_REL_DEFAULT

    def __post_init__(self) -> None:
        if not self.claim_id:
            raise ValueError("claim_id must be non-empty")

    @property
    def is_mutawatir(self) -> bool:
        if not self.corroborations:
            return False
        return check_mutawatir(
            self.corroborations,
            k0=self.mutawatir_k0,
            rho_rel=self.mutawatir_rho_rel,
            conflict=self.conflict,
        ).ok

    @property
    def grounded_grade(self) -> Grade:
        """``Gamma_t(q)`` ignoring dependencies."""
        return grade_from_grounds(
            proof=self.proof or self.is_mutawatir,
            heuristic=self.heuristic,
            analogy=self.analogy,
            conflict=self.conflict,
        )


def compute_lfp_grade(
    claims: Iterable[Claim],
    *,
    max_iterations: int | None = None,
) -> dict[str, Grade]:
    """Compute ``Grade_t := lfp(Gamma_t)`` over a claim graph.

    Kleene iteration from the bottom element.  Returns a mapping of claim id
    to its fixed-point grade.  Claims caught in an unsupported cycle converge
    to ``Grade.BOT`` -- correctly, since a circle of mutually supporting
    assertions with no grounded member establishes nothing.
    """
    by_id: dict[str, Claim] = {}
    for c in claims:
        if c.claim_id in by_id:
            raise ValueError(f"duplicate claim_id {c.claim_id!r}")
        by_id[c.claim_id] = c

    for c in by_id.values():
        for dep in c.depends_on:
            if dep not in by_id:
                raise ValueError(f"claim {c.claim_id!r} depends on unknown claim {dep!r}")
            if dep == c.claim_id:
                raise ValueError(f"claim {c.claim_id!r} depends on itself")

    sigma: dict[str, Grade] = {cid: Grade.BOT for cid in by_id}

    if max_iterations is None:
        # Finite lattice of height 4 over |claims| elements: Kleene reaches
        # the fixed point in at most height * |claims| steps.
        max_iterations = 4 * max(1, len(by_id)) + 4

    for _ in range(max_iterations):
        changed = False
        next_sigma = dict(sigma)
        for cid, claim in by_id.items():
            own = claim.grounded_grade
            if claim.depends_on:
                derived = min(sigma[d] for d in claim.depends_on)
                value = max(own, derived)
            else:
                value = own
            if value != sigma[cid]:
                next_sigma[cid] = value
                changed = True
        sigma = next_sigma
        if not changed:
            return sigma

    raise RuntimeError("lfp did not converge -- Gamma_t is not monotone?")


def max_grade(grades: Iterable[Grade]) -> Grade:
    return max(grades, default=Grade.BOT)


def min_grade(grades: Iterable[Grade]) -> Grade:
    return min(grades, default=Grade.BOT)
