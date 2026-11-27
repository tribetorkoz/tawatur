"""The middleware run loop.

    prompt
      -> decompose        (essence | accidents)
      -> qiyas            (non-web reference -> design tokens)
      -> generate         (one candidate per orthogonal direction)
      -> verify           (grade, rho_lcb, catastrophe)
      -> decide           (select | explore | fallback | ask)

Nothing in this pipeline is a prompt instruction.  The model is asked for one
artifact per direction; every judgement about that artifact is made by code
that can be read, tested, and argued with.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Iterable, Mapping, Sequence

from .abstractor import Decomposition, EssenceAccidentDecomposer
from .catalogue import BASELINE_ACCIDENTS
from .controller import (
    Candidate,
    ControllerState,
    Decision,
    ExplorationDirection,
    MujahidUIController,
    complexity_loss,
)
from .generator import (
    BaseGenerator,
    GeneratedArtifact,
    LLMGenerator,
    TokenTemplateGenerator,
)
from .lattice import Claim, Grade, compute_lfp_grade
from .llm_adapter import BaseLLMAdapter
from .qiyas_memory import (
    IsnadMemoryStore,
    NoveltyState,
    QiyasResult,
    VisualFingerprint,
    load_default_store,
)
from .types import Accidents, Essence
from .verifier import BurhanVerifier

__all__ = ["RunConfig", "RunResult", "TawaturEngine"]


@dataclass(frozen=True, slots=True)
class RunConfig:
    n_candidates: int = 3
    budget: float = 1.0
    gamma: float = 0.35
    delta: float = 0.05
    t_max: int = 1
    use_browser: bool = False
    max_rounds: int = 1
    exploration_cost: float = 0.12
    analogy_threshold: float = 0.20


@dataclass(frozen=True, slots=True)
class RunResult:
    prompt: str
    decomposition: Decomposition
    qiyas: QiyasResult | None
    candidates: tuple[Candidate, ...]
    decision: Decision
    config: RunConfig
    claim_grades: Mapping[str, Grade] = field(default_factory=dict)
    rounds: int = 1

    @property
    def essence(self):
        return self.decomposition.essence

    @property
    def accidents(self):
        return self.decomposition.accidents

    @property
    def delivered(self) -> Candidate | None:
        return self.decision.action if self.decision.is_delivery else None

    def report(self) -> str:
        lines: list[str] = []
        add = lines.append

        add("# tawatur run report")
        add("")
        add(f"**Prompt.** {self.prompt.strip()}")
        add("")
        add("## 1. Essence (non-negotiable)")
        add("")
        add(f"- statement: {self.essence.statement}")
        add(f"- domain: {self.essence.target_domain}")
        add(f"- stakes: **{self.essence.stakes.label}** (floor grade {self.essence.stakes.min_grade.symbol})")
        add(f"- audience: {self.essence.audience or 'unspecified'}")
        add(f"- tone: {', '.join(self.essence.emotional_tone) or 'unspecified'}")
        add(f"- causes (illah): {', '.join(sorted(self.essence.illah.attributes))}")
        add(f"- ambiguity: {self.essence.ambiguity:.2f}")
        if self.essence.functional_constraints:
            add("- constraints:")
            for c in self.essence.functional_constraints:
                add(f"  - {c}")
        add("")

        add("## 2. Accidents (banned surface)")
        add("")
        for cliche in self.accidents.surface_cliches[:12]:
            add(f"- {cliche}")
        add("")

        add("## 3. Qiyas")
        add("")
        if self.qiyas is None:
            add("No analogy cleared the threshold. `G_an` is unavailable.")
        else:
            add("```")
            add(self.qiyas.explain())
            add("```")
        add("")

        add("## 4. Candidates")
        add("")
        add("| id | reference | grade | rho_lcb | assertions | catastrophic | L |")
        add("|---|---|---|---|---|---|---|")
        for cand in self.candidates:
            ref = cand.tokens.reference_id if cand.tokens else "--"
            add(
                f"| {cand.action_id} | {ref} | {cand.grade.symbol} | {cand.rho_lcb:.3f} "
                f"| {cand.verify.assertions_passed}/{cand.verify.assertions_total} "
                f"| {'yes' if cand.is_catastrophic else 'no'} "
                f"| {complexity_loss(cand, self.essence):.3f} |"
            )
        add("")

        add("## 5. Decision")
        add("")
        add("```")
        add(self.decision.explain())
        add("```")
        add("")

        if self.claim_grades:
            add("## 6. Fixed-point grades")
            add("")
            add("```")
            for claim_id, grade in sorted(self.claim_grades.items()):
                add(f"{grade.symbol:<3} {claim_id}")
            add("```")
            add("")

        delivered = self.delivered
        if delivered is not None:
            add("## 7. Delivered artifact verification")
            add("")
            add("```")
            add(delivered.verify.summary())
            add("```")

        return "\n".join(lines)


class TawaturEngine:
    """The cognitive middleware layer."""

    def __init__(
        self,
        adapter: BaseLLMAdapter | None = None,
        *,
        store: IsnadMemoryStore | None = None,
        verifier: BurhanVerifier | None = None,
        controller: MujahidUIController | None = None,
        generator: BaseGenerator | None = None,
        decomposer: EssenceAccidentDecomposer | None = None,
        config: RunConfig | None = None,
    ) -> None:
        self.config = config or RunConfig()
        self.adapter = adapter
        self.store = store or load_default_store()
        self.verifier = verifier or BurhanVerifier(
            use_browser=self.config.use_browser,
            delta=self.config.delta,
            t_max=self.config.t_max,
        )
        self.controller = controller or MujahidUIController(self.verifier)
        self.decomposer = decomposer or EssenceAccidentDecomposer(adapter)
        self.generator = generator or self._default_generator()
        self.novelty = NoveltyState()

    # ------------------------------------------------------------------
    def _default_generator(self) -> BaseGenerator:
        if self.adapter is not None and self.adapter.is_available():
            return LLMGenerator(self.adapter)
        return TokenTemplateGenerator()

    # ------------------------------------------------------------------
    def run(self, prompt: str) -> RunResult:
        decomposition = self.decomposer.decompose(prompt)
        essence = decomposition.essence
        accidents = decomposition.accidents

        directions = self.store.orthogonal_directions(
            essence,
            k=max(self.config.n_candidates, 1),
            threshold=0.0,
            novelty_state=self.novelty,
        )
        if not directions:
            raise RuntimeError("the qiyas memory produced no direction for this essence")

        primary = directions[0] if directions[0].similarity >= self.config.analogy_threshold else None
        if primary is not None:
            self.novelty.record(
                VisualFingerprint.from_reference(self.store.get(primary.reference_id))
            )

        candidates, used = self._generate_candidates(
            essence, accidents, directions[: self.config.n_candidates]
        )

        state = self._state(
            essence=essence,
            candidates=candidates,
            remaining=[d for d in directions if d.reference_id not in used],
        )
        decision = self.controller.decide(state)

        rounds = 1
        while decision.kind == "explore" and rounds <= self.config.max_rounds:
            extra, used_extra = self._generate_from_directions(
                essence, accidents, [d.tokens for d in decision.exploration], decision.exploration
            )
            candidates = candidates + extra
            used |= used_extra
            state = self._state(
                essence=essence,
                candidates=candidates,
                remaining=[d for d in directions if d.reference_id not in used],
                budget=max(0.0, state.budget - sum(d.cost for d in decision.exploration)),
            )
            decision = self.controller.decide(state)
            rounds += 1

        chosen = decision.action or (candidates[0] if candidates else None)
        grades = self._claim_grades(chosen, primary) if chosen is not None else {}

        return RunResult(
            prompt=prompt,
            decomposition=decomposition,
            qiyas=primary,
            candidates=candidates,
            decision=decision,
            config=self.config,
            claim_grades=grades,
            rounds=rounds,
        )

    # ------------------------------------------------------------------
    def evaluate(
        self,
        essence,
        accidents: Accidents,
        artifacts: Sequence[GeneratedArtifact],
        *,
        tokens_by_index: Sequence | None = None,
    ) -> tuple[tuple[Candidate, ...], Decision]:
        """Verify pre-generated artifacts and run the gate.

        Exposed so the decision logic can be tested without a model, a
        generator, or a network.
        """
        candidates = tuple(
            self._to_candidate(
                f"a{i}",
                artifact,
                essence,
                accidents,
                tokens=tokens_by_index[i - 1] if tokens_by_index and i - 1 < len(tokens_by_index) else None,
            )
            for i, artifact in enumerate(artifacts, start=1)
        )
        state = self._state(essence=essence, candidates=candidates, remaining=())
        return candidates, self.controller.decide(state)

    # ------------------------------------------------------------------
    def _generate_candidates(
        self, essence, accidents: Accidents, directions: Sequence[QiyasResult]
    ) -> tuple[tuple[Candidate, ...], set[str]]:
        candidates: list[Candidate] = []
        used: set[str] = set()

        for index, direction in enumerate(directions, start=1):
            artifact = self.generator.generate(
                essence,
                accidents,
                direction.tokens,
                direction_label=direction.reference_name,
            )
            candidates.append(
                self._to_candidate(
                    f"a{index}",
                    artifact,
                    essence,
                    accidents,
                    tokens=direction.tokens,
                    direction_id=direction.reference_id,
                    analogy_similarity=direction.similarity,
                )
            )
            used.add(direction.reference_id)

        return tuple(candidates), used

    def _generate_from_directions(
        self,
        essence,
        accidents: Accidents,
        tokens_list: Sequence,
        exploration: Sequence[ExplorationDirection],
    ) -> tuple[tuple[Candidate, ...], set[str]]:
        out: list[Candidate] = []
        used: set[str] = set()
        for index, (tokens, direction) in enumerate(zip(tokens_list, exploration), start=1):
            artifact = self.generator.generate(
                essence, accidents, tokens, direction_label=direction.label
            )
            out.append(
                self._to_candidate(
                    f"a_explore{index}",
                    artifact,
                    essence,
                    accidents,
                    tokens=tokens,
                    direction_id=direction.direction_id,
                )
            )
            used.add(direction.reference_id)
        return tuple(out), used

    # ------------------------------------------------------------------
    def _to_candidate(
        self,
        action_id: str,
        artifact: GeneratedArtifact,
        essence,
        accidents: Accidents,
        *,
        tokens=None,
        direction_id: str | None = None,
        analogy_similarity: float = 0.0,
    ) -> Candidate:
        result = self.verifier.verify(artifact.code, essence, accidents)
        return Candidate(
            action_id=action_id,
            label=f"{artifact.generator} ({artifact.model_id})",
            verify=result,
            cost=artifact.cost,
            latency_ms=artifact.latency_ms,
            safe_by_construction=result.safe_by_construction,
            code=artifact.code,
            tokens=tokens,
            direction_id=direction_id,
            analogy_similarity=analogy_similarity,
        )

    def _state(
        self,
        *,
        essence,
        candidates: Sequence[Candidate],
        remaining: Sequence[QiyasResult],
        budget: float | None = None,
    ) -> ControllerState:
        exploration = tuple(
            ExplorationDirection(
                direction_id=f"e{index}",
                label=direction.reference_name,
                reference_id=direction.reference_id,
                tokens=direction.tokens,
                p_feasible=min(0.95, 0.15 + 0.70 * direction.similarity),
                expected_utility=1.0,
                cost=self.config.exploration_cost,
            )
            for index, direction in enumerate(remaining, start=1)
        )
        return ControllerState(
            essence=essence,
            candidates=tuple(candidates),
            exploration_directions=exploration,
            budget=self.config.budget if budget is None else budget,
            gamma=self.config.gamma,
            delta=self.config.delta,
            t_max=self.config.t_max,
        )

    # ------------------------------------------------------------------
    def _claim_grades(self, candidate: Candidate, qiyas: QiyasResult | None) -> Mapping[str, Grade]:
        """Run the fixed-point operator over the candidate's real claims."""
        required = [i for i in candidate.verify.invariants if i.required]
        claims: list[Claim] = [
            Claim(
                claim_id=f"inv:{inv.check_id}",
                statement=inv.label,
                proof=inv.passed,
                conflict=not inv.passed,
            )
            for inv in required
        ]
        claims.append(
            Claim(
                claim_id="artifact:admissible",
                statement="the artifact may be delivered",
                depends_on=tuple(c.claim_id for c in claims),
            )
        )
        if qiyas is not None:
            claims.append(
                Claim(
                    claim_id="artifact:direction",
                    statement="the design direction is causally derived",
                    analogy=qiyas.similarity,
                )
            )
        return compute_lfp_grade(claims)
