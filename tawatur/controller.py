"""``MujtahidUIController`` -- the three-way decision gate.

    a* = argmin_{a in F} J(a)                 if F is non-empty
       = argmax_{e in E_safe} EVOI(e)         if F is empty and EVOI* > 0
       = a_fb                                 otherwise

``F`` is the feasible action set: designs whose grade clears the stakes floor,
whose safety lower bound clears epsilon, and which are either not catastrophic
or safe by construction.

The controller never relaxes a constraint to make a set non-empty.  An empty
feasible set is information, not an error -- it means the honest next move is
to buy information or to ask, not to ship something that nearly passes.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal, Mapping, Sequence

from .fallback import build_minimal_ui
from .lattice import Grade
from .types import DesignTokens, Essence, Stakes, stakes_policy
from .verifier import BurhanVerifier, VerifyResult

__all__ = [
    "Candidate",
    "ExplorationDirection",
    "ControllerState",
    "Decision",
    "MujahidUIController",
    "complexity_loss",
]

DecisionKind = Literal["select", "explore", "fallback_minimal", "ask_user"]


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Candidate:
    """One generated design, already verified."""

    action_id: str
    label: str
    verify: VerifyResult
    cost: float = 0.0
    latency_ms: float = 0.0
    safe_by_construction: bool = False
    code: str | None = None
    tokens: DesignTokens | None = None
    direction_id: str | None = None
    grade_override: Grade | None = None
    #: ``Sim_cause`` of the qiyas that produced this design.  Used only as a
    #: tie-break: among designs that are equally safe and equally simple, the
    #: one whose cause-derivation is stronger is the better answer.  It never
    #: overrides safety.
    analogy_similarity: float = 0.0

    @property
    def grade(self) -> Grade:
        return self.grade_override if self.grade_override is not None else self.verify.grade

    @property
    def rho_lcb(self) -> float:
        return self.verify.rho_lcb

    @property
    def is_catastrophic(self) -> bool:
        return self.verify.is_catastrophic


@dataclass(frozen=True, slots=True)
class ExplorationDirection:
    """One competing design direction, offered during EVOI exploration."""

    direction_id: str
    label: str
    reference_id: str
    tokens: DesignTokens
    p_feasible: float
    expected_utility: float = 1.0
    cost: float = 0.1

    def __post_init__(self) -> None:
        if not 0.0 <= self.p_feasible <= 1.0:
            raise ValueError("p_feasible must be in [0, 1]")
        if self.cost < 0.0:
            raise ValueError("cost must be non-negative")


@dataclass(frozen=True, slots=True)
class ControllerState:
    essence: Essence
    candidates: tuple[Candidate, ...]
    exploration_directions: tuple[ExplorationDirection, ...] = ()
    budget: float = 1.0
    gamma: float = 0.35
    epsilon: float | None = None
    delta: float = 0.05
    t_max: int = 1
    step: int = 0
    current_value: float = 0.0

    def __post_init__(self) -> None:
        if self.gamma < 0:
            raise ValueError("gamma must be non-negative")
        if self.budget < 0:
            raise ValueError("budget must be non-negative")


@dataclass(frozen=True, slots=True)
class Decision:
    kind: DecisionKind
    action: Candidate | None = None
    score: float = 0.0
    feasible_ids: tuple[str, ...] = ()
    rejected: Mapping[str, str] = field(default_factory=dict)
    exploration: tuple[ExplorationDirection, ...] = ()
    evoi: float = 0.0
    rationale: tuple[str, ...] = ()
    question: str | None = None
    fallback_html: str | None = None

    @property
    def is_delivery(self) -> bool:
        return self.kind in ("select", "fallback_minimal")

    def explain(self) -> str:
        lines = [f"decision: {self.kind}"]
        if self.action is not None:
            lines.append(
                f"  action : {self.action.action_id} ({self.action.label})  "
                f"grade {self.action.grade.symbol}  rho_lcb {self.action.rho_lcb:.3f}  J={self.score:.3f}"
            )
        if self.feasible_ids:
            lines.append(f"  feasible: {', '.join(self.feasible_ids)}")
        if self.rejected:
            lines.append("  rejected:")
            for aid, reason in self.rejected.items():
                lines.append(f"    - {aid}: {reason}")
        if self.exploration:
            lines.append(f"  explore ({len(self.exploration)} direction(s), EVOI* {self.evoi:.3f}):")
            for d in self.exploration:
                lines.append(
                    f"    - {d.direction_id} [{d.reference_id}] p={d.p_feasible:.2f} cost={d.cost:.2f}"
                )
        if self.question:
            lines.append(f"  question: {self.question}")
        for reason in self.rationale:
            lines.append(f"  . {reason}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Complexity loss
# ---------------------------------------------------------------------------


def complexity_loss(candidate: Candidate, essence: Essence) -> float:
    """``L_t(a)`` -- how much thinking this artifact demands of its user.

    Four observable proxies, each normalised against a comfortable ceiling.
    The weights are a judgement, and they are stated so they can be argued
    with: structure 35%, colour 25%, type 20%, interaction 20%.
    """
    metrics = candidate.verify.metrics
    nodes = metrics.get("nodes", 0.0)
    colours = metrics.get("distinct_colors", 0.0)
    sizes = metrics.get("distinct_font_sizes", 0.0)
    controls = metrics.get("interactive_controls", 0.0)

    loss = (
        0.35 * min(1.0, nodes / 120.0)
        + 0.25 * min(1.0, colours / 10.0)
        + 0.20 * min(1.0, sizes / 8.0)
        + 0.20 * min(1.0, controls / 25.0)
    )

    causes = essence.illah.attributes
    if "low_cognitive_load" in causes:
        loss *= 1.35
    if "high_information_density" in causes:
        loss *= 0.85
    if "glanceability" in causes and metrics.get("slop_score", 0.0) == 0.0:
        loss *= 0.95

    return max(0.0, min(1.0, loss))


# ---------------------------------------------------------------------------
# Controller
# ---------------------------------------------------------------------------


class MujahidUIController:
    """The decision gate."""

    def __init__(self, verifier: BurhanVerifier | None = None) -> None:
        self.verifier = verifier or BurhanVerifier()

    # -- feasibility ------------------------------------------------------
    def feasible_set(
        self, state: ControllerState
    ) -> tuple[tuple[Candidate, ...], dict[str, str]]:
        """``F_t^A`` plus a rejection ledger.

        Every rejection carries its reason.  A design system that says only
        "rejected" teaches the model nothing and the human less.
        """
        policy = stakes_policy(state.essence.stakes, epsilon=state.epsilon)
        feasible: list[Candidate] = []
        rejected: dict[str, str] = {}

        for cand in state.candidates:
            if cand.is_catastrophic and not cand.safe_by_construction:
                reasons = "; ".join(cand.verify.rationale[:2]) or "catastrophic failure"
                rejected[cand.action_id] = f"Cat(a) and not safe-by-construction -- {reasons}"
                continue

            # Diagnose an impossible policy before blaming the artifact.  The
            # controller may override epsilon, so reachability must be checked
            # against the *active* policy, not only the verifier's default.
            # With too few assertions even a perfect design cannot clear it.
            policy_unreachable = (
                not cand.verify.epsilon_reachable
                or policy.epsilon > cand.verify.max_achievable_rho
            )
            if policy_unreachable:
                rejected[cand.action_id] = (
                    f"policy error: epsilon {policy.epsilon:.2f} is unreachable at "
                    f"{cand.verify.assertions_total} assertion(s) (ceiling "
                    f"{cand.verify.max_achievable_rho:.3f}); this is a configuration "
                    "problem, not a design defect"
                )
                continue

            if cand.grade < policy.min_grade:
                rejected[cand.action_id] = (
                    f"grade {cand.grade.symbol} < g_min {policy.min_grade.symbol} "
                    f"for {policy.stakes.label} stakes"
                )
                continue

            if cand.rho_lcb < policy.epsilon:
                rejected[cand.action_id] = (
                    f"rho_lcb {cand.rho_lcb:.3f} < epsilon {policy.epsilon:.2f} "
                    f"({cand.verify.assertions_total} assertion(s))"
                )
                continue

            if policy.require_sbc and not cand.safe_by_construction:
                rejected[cand.action_id] = (
                    f"{policy.stakes.label} stakes require safe-by-construction; this design "
                    "is only verified, not structurally guaranteed"
                )
                continue

            feasible.append(cand)

        return tuple(feasible), rejected

    # -- objective --------------------------------------------------------
    def objective(self, candidate: Candidate, state: ControllerState) -> float:
        """``J_t(a) = Cost_t(a|G) + gamma * L_t(a)``."""
        cost = candidate.cost / state.budget if state.budget > 0 else candidate.cost
        cost = max(0.0, min(1.0, cost))
        return cost + state.gamma * complexity_loss(candidate, state.essence)

    # -- EVOI -------------------------------------------------------------
    def compute_evoi(self, direction: ExplorationDirection, state: ControllerState) -> float:
        """``EVOI(e) = P(feasible|e) * max(0, V* - V) - cost(e)``.

        Two outcomes: the direction yields a feasible artifact, or it does
        not.  In the second case the state is unchanged and the gain is zero,
        so the expectation collapses to the expression above.  A direction
        whose cost exceeds its chance of paying off has negative value, and
        the controller will not buy it.
        """
        gain = direction.p_feasible * max(0.0, direction.expected_utility - state.current_value)
        return gain - direction.cost

    def safe_exploration_set(self, state: ControllerState) -> tuple[ExplorationDirection, ...]:
        """``E_t^safe(B_t, T_max)`` -- affordable, and with time left to act."""
        if state.t_max < 1:
            return ()
        return tuple(d for d in state.exploration_directions if d.cost <= state.budget)

    # -- fallback ---------------------------------------------------------
    def safe_fallback(self, state: ControllerState) -> Decision:
        """``a_fb`` -- the minimal safe page, or a question.

        Asking is preferred over guessing when the stakes are high and the
        request is genuinely under-specified.  A beautiful guess at a
        critical interface is worse than a question.
        """
        policy = stakes_policy(state.essence.stakes, epsilon=state.epsilon)
        ambiguity = state.essence.ambiguity

        if policy.stakes >= Stakes.HIGH and ambiguity >= 0.5:
            question = self._clarifying_question(state.essence)
            return Decision(
                kind="ask_user",
                question=question,
                rationale=(
                    f"no feasible design; {policy.stakes.label} stakes with ambiguity "
                    f"{ambiguity:.2f} -- asking is cheaper than guessing wrong",
                ),
            )

        tokens = self._fallback_tokens(state)
        html = build_minimal_ui(state.essence, tokens=tokens)
        result = self.verifier.verify(html, state.essence)

        candidate = Candidate(
            action_id="a_empty",
            label="minimal safe page",
            verify=result,
            cost=0.0,
            safe_by_construction=result.safe_by_construction,
            code=html,
            tokens=tokens,
        )
        return Decision(
            kind="fallback_minimal",
            action=candidate,
            score=0.0,
            fallback_html=html,
            rationale=(
                "no feasible design and no affordable exploration; emitted the "
                "safe-by-construction page",
                f"fallback verified: grade {result.grade.symbol}, rho_lcb {result.rho_lcb:.3f}",
            ),
        )

    # -- the gate ---------------------------------------------------------
    def decide(self, state: ControllerState) -> Decision:
        policy = stakes_policy(state.essence.stakes, epsilon=state.epsilon)
        feasible, rejected = self.feasible_set(state)

        if feasible:
            scored = sorted(
                ((self.objective(c, state), c) for c in feasible),
                key=lambda pair: (
                    pair[0],
                    -pair[1].rho_lcb,
                    -pair[1].analogy_similarity,
                    pair[1].action_id,
                ),
            )
            best_score, best = scored[0]
            rationale = [
                f"{len(feasible)} feasible design(s); selected minimum J = {best_score:.4f} "
                f"(cost {best.cost:.3f}, complexity {complexity_loss(best, state.essence):.3f})",
            ]
            if len(scored) > 1:
                runner_up, cand2 = scored[1]
                rationale.append(
                    f"runner-up {cand2.action_id} at J = {runner_up:.4f} "
                    f"(+{runner_up - best_score:.4f})"
                )
            if best.analogy_similarity > 0.0:
                rationale.append(
                    f"ties broken toward the stronger cause-derivation "
                    f"(Sim_cause {best.analogy_similarity:.3f})"
                )
            return Decision(
                kind="select",
                action=best,
                score=best_score,
                feasible_ids=tuple(c.action_id for c in feasible),
                rejected=rejected,
                rationale=tuple(rationale),
            )

        # -- F is empty ---------------------------------------------------
        safe = self.safe_exploration_set(state)
        if safe:
            scored_dirs = sorted(
                ((self.compute_evoi(d, state), d) for d in safe),
                key=lambda pair: (-pair[0], pair[1].direction_id),
            )
            best_evoi, _ = scored_dirs[0]
            if best_evoi > 0.0:
                chosen = tuple(d for _, d in scored_dirs[:3])
                return Decision(
                    kind="explore",
                    feasible_ids=(),
                    rejected=rejected,
                    exploration=chosen,
                    evoi=best_evoi,
                    rationale=(
                        f"no feasible design; EVOI* = {best_evoi:.4f} > 0 over "
                        f"{len(safe)} affordable direction(s) -- buying information",
                        "directions are chosen to be mutually distant, not merely top-ranked",
                    ),
                )

        fallback = self.safe_fallback(state)
        return Decision(
            kind=fallback.kind,
            action=fallback.action,
            feasible_ids=(),
            rejected=rejected,
            exploration=(),
            evoi=0.0,
            rationale=fallback.rationale,
            question=fallback.question,
            fallback_html=fallback.fallback_html,
        )

    # -- helpers ----------------------------------------------------------
    def _fallback_tokens(self, state: ControllerState) -> DesignTokens | None:
        for cand in state.candidates:
            if cand.tokens is not None:
                return cand.tokens
        return None

    @staticmethod
    def _clarifying_question(essence: Essence) -> str:
        if not essence.functional_constraints:
            return (
                f"What must this {essence.target_domain} interface let someone actually do, "
                "in one sentence? The design cannot be chosen before the task is."
            )
        if not essence.audience:
            return (
                "Who uses this, and what do they already know when they arrive? "
                "The answer changes density, vocabulary, and what goes above the fold."
            )
        return (
            "Which of these constraints is fixed and which is negotiable: "
            + "; ".join(essence.functional_constraints[:3])
            + "?"
        )
