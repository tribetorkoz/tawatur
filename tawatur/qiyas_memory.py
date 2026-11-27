"""``K_Isnad`` -- cross-domain qiyas and the anti-slop memory.

    E* = argmax_{e in K_Isnad} Sim_cause(Illah(E_t), Illah(e))

The store holds references from outside the web: architecture, print,
industrial design, craft, cartography, painting, textile.  Each reference
carries the *cause* it answers to and the concrete tokens that cause
produced in its own discipline.

Why this exists: a base model asked for "a calm dashboard" reaches for the
statistical mode of its training set, which is a violet gradient.  Asked to
justify the same dashboard against Ryōan-ji, it reaches for the space between
stones.  The reference does the work the instruction could not.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from importlib import resources
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from .checks.contrast import adjust_for_contrast, contrast_ratio
from .numerics.similarity import cause_similarity, inverse_document_frequency
from .types import (
    Color,
    DesignTokens,
    Essence,
    FontChoice,
    Illah,
    Stakes,
    stakes_policy,
)

__all__ = [
    "AestheticReference",
    "QiyasResult",
    "IsnadMemoryStore",
    "VisualFingerprint",
    "NoveltyState",
    "load_default_store",
]


@dataclass(frozen=True, slots=True)
class VisualFingerprint:
    """The three axes a user actually perceives as 'the same look again'.

    A different reference id is not novelty: a new object rendered in the same
    movement, temperature and type pairing is a repeat.  These axes are
    deliberately coarse -- they are the memory of a *direction*, not of a
    pixel.
    """

    movement: str
    color_temperature: str
    font_pairing: str
    reference_id: str = ""

    @classmethod
    def from_reference(cls, ref: "AestheticReference") -> "VisualFingerprint":
        return cls(
            movement=ref.movement,
            color_temperature=ref.color_temperature,
            font_pairing=ref.font_pairing,
            reference_id=ref.reference_id,
        )

    def shares_axis_with(self, other: "VisualFingerprint") -> bool:
        return (
            self.movement == other.movement
            or self.color_temperature == other.color_temperature
            or self.font_pairing == other.font_pairing
        )


@dataclass(slots=True)
class NoveltyState:
    """Cross-task memory: no visual axis may repeat consecutively."""

    history: tuple[VisualFingerprint, ...] = ()

    @property
    def last(self) -> VisualFingerprint | None:
        return self.history[-1] if self.history else None

    def permits(self, candidate: VisualFingerprint) -> bool:
        previous = self.last
        return previous is None or not previous.shares_axis_with(candidate)

    def record(self, candidate: VisualFingerprint) -> None:
        if not self.permits(candidate):
            raise ValueError(
                "novelty violation: candidate repeats movement, colour temperature "
                "or font pairing from the immediately previous fingerprint"
            )
        self.history = self.history + (candidate,)


@dataclass(frozen=True, slots=True)
class AestheticReference:
    """One entry in the memory."""

    reference_id: str
    name: str
    domain: str
    illah: Illah
    palette: tuple[Color, ...]
    display_font: FontChoice
    body_font: FontChoice
    type_scale: float
    spacing_base_px: int
    spacing_scale: tuple[int, ...]
    asymmetry_ratio: float
    grid_columns: int
    gutter_px: int
    radius_px: int
    motion_ms: int
    easing: str
    density: str
    rationale: str = ""
    movement: str = ""
    color_temperature: str = ""
    font_pairing: str = ""

    @classmethod
    def from_dict(cls, raw: Mapping) -> "AestheticReference":
        palette = tuple(
            Color(
                hex=str(c["hex"]),
                role=str(c["role"]),  # type: ignore[arg-type]
                name=str(c.get("name", "")),
                ratio=float(c.get("ratio", 0.0)),
            )
            for c in raw["palette"]
        )
        return cls(
            reference_id=str(raw["id"]),
            name=str(raw["name"]),
            domain=str(raw["domain"]),
            illah=Illah(frozenset(raw["illah"]), rationale=str(raw.get("rationale", ""))),
            palette=palette,
            display_font=FontChoice(**raw["display_font"]),
            body_font=FontChoice(**raw["body_font"]),
            type_scale=float(raw["type_scale"]),
            spacing_base_px=int(raw["spacing_base_px"]),
            spacing_scale=tuple(int(x) for x in raw["spacing_scale"]),
            asymmetry_ratio=float(raw["asymmetry_ratio"]),
            grid_columns=int(raw["grid_columns"]),
            gutter_px=int(raw["gutter_px"]),
            radius_px=int(raw["radius_px"]),
            motion_ms=int(raw["motion_ms"]),
            easing=str(raw["easing"]),
            density=str(raw["density"]),
            rationale=str(raw.get("rationale", "")),
            movement=str(raw.get("movement", "")),
            color_temperature=str(raw.get("color_temperature", "")),
            font_pairing=str(raw.get("font_pairing", "")),
        )

    def to_tokens(self) -> DesignTokens:
        return DesignTokens(
            reference_id=self.reference_id,
            reference_name=self.name,
            domain=self.domain,
            palette=self.palette,
            display_font=self.display_font,
            body_font=self.body_font,
            type_scale=self.type_scale,
            spacing_base_px=self.spacing_base_px,
            spacing_scale=self.spacing_scale,
            asymmetry_ratio=self.asymmetry_ratio,
            grid_columns=self.grid_columns,
            gutter_px=self.gutter_px,
            radius_px=self.radius_px,
            motion_ms=self.motion_ms,
            easing=self.easing,
            density=self.density,  # type: ignore[arg-type]
            illah=self.illah,
            rationale=self.rationale,
        )


@dataclass(frozen=True, slots=True)
class QiyasResult:
    """The outcome of a cross-domain analogy, with its audit trail."""

    reference_id: str
    reference_name: str
    domain: str
    similarity: float
    tokens: DesignTokens
    shared_illah: frozenset[str]
    unmatched_illah: frozenset[str]
    adaptations: tuple[str, ...] = ()

    @property
    def is_strong(self) -> bool:
        """An analogy below ~0.2 is decoration, not derivation."""
        return self.similarity >= 0.20

    def explain(self) -> str:
        shared = ", ".join(sorted(self.shared_illah)) or "(none)"
        gaps = ", ".join(sorted(self.unmatched_illah)) or "(none)"
        lines = [
            f"{self.reference_name} [{self.domain}] -- Sim_cause {self.similarity:.3f}",
            f"  shared causes : {shared}",
            f"  unmet causes  : {gaps}",
        ]
        for note in self.adaptations:
            lines.append(f"  adapted       : {note}")
        return "\n".join(lines)


class IsnadMemoryStore:
    """The structured memory of non-web aesthetic references."""

    def __init__(self, references: Sequence[AestheticReference]) -> None:
        if not references:
            raise ValueError("memory store must contain at least one reference")
        ids = [r.reference_id for r in references]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate reference ids in memory store")
        self._references = tuple(references)
        self._idf = inverse_document_frequency(r.illah.attributes for r in self._references)

    # -- construction -----------------------------------------------------
    @classmethod
    def from_dict(cls, raw: Mapping) -> "IsnadMemoryStore":
        return cls([AestheticReference.from_dict(r) for r in raw["references"]])

    @classmethod
    def from_json_file(cls, path: str | Path) -> "IsnadMemoryStore":
        with open(path, "r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    # -- access -----------------------------------------------------------
    @property
    def references(self) -> tuple[AestheticReference, ...]:
        return self._references

    @property
    def domains(self) -> frozenset[str]:
        return frozenset(r.domain for r in self._references)

    def get(self, reference_id: str) -> AestheticReference:
        for r in self._references:
            if r.reference_id == reference_id:
                return r
        raise KeyError(reference_id)

    def __len__(self) -> int:
        return len(self._references)

    def __iter__(self):
        return iter(self._references)

    # -- the qiyas operator ----------------------------------------------
    def rank(self, essence: Essence) -> list[tuple[AestheticReference, float]]:
        """All references ordered by ``Sim_cause``, descending."""
        target = essence.illah.attributes
        scored = [
            (ref, cause_similarity(target, ref.illah.attributes, attribute_weights=self._idf))
            for ref in self._references
        ]
        scored.sort(key=lambda pair: (-pair[1], pair[0].reference_id))
        return scored

    def find_cross_domain_analogy(
        self,
        essence: Essence,
        *,
        threshold: float = 0.20,
        exclude: Iterable[str] = (),
        novelty_state: NoveltyState | None = None,
    ) -> QiyasResult | None:
        """``E* = argmax Sim_cause(Illah(E_t), Illah(e))``.

        Returns ``None`` when the best analogy is too weak to justify
        anything -- in which case ``G_an`` is unavailable and the grade cannot
        rise above heuristic on analogical grounds.
        """
        excluded = set(exclude)
        ranked = [
            (r, s)
            for r, s in self.rank(essence)
            if r.reference_id not in excluded
            and (novelty_state is None or novelty_state.permits(VisualFingerprint.from_reference(r)))
        ]
        if not ranked:
            return None

        best, score = ranked[0]
        if score < threshold:
            return None

        tokens, adaptations = self._adapt(best, essence)
        if novelty_state is not None:
            novelty_state.record(VisualFingerprint.from_reference(best))
        return QiyasResult(
            reference_id=best.reference_id,
            reference_name=best.name,
            domain=best.domain,
            similarity=score,
            tokens=tokens,
            shared_illah=frozenset(essence.illah.attributes & best.illah.attributes),
            unmatched_illah=frozenset(essence.illah.attributes - best.illah.attributes),
            adaptations=adaptations,
        )

    def orthogonal_directions(
        self,
        essence: Essence,
        k: int = 3,
        *,
        threshold: float = 0.0,
        novelty_state: NoveltyState | None = None,
    ) -> list[QiyasResult]:
        """Pick ``k`` mutually distant analogies.

        EVOI exploration is worthless if the three "competing directions" are
        three shades of the same idea.  This greedily selects the best-scoring
        reference, then the reference least similar *to the ones already
        chosen* while still sharing some cause with the essence.  The result
        is genuine disagreement, not a fan of one option.
        """
        if k < 1:
            return []

        candidates = self.rank(essence)
        chosen: list[tuple[AestheticReference, float]] = []
        chosen_fingerprints: list[VisualFingerprint] = []

        def available(ref: AestheticReference) -> bool:
            fp = VisualFingerprint.from_reference(ref)
            if novelty_state is not None and not novelty_state.permits(fp):
                return False
            return not any(fp.shares_axis_with(old) for old in chosen_fingerprints)

        first = next((c for c in candidates if c[1] >= threshold and available(c[0])), None)
        if first is None:
            return []
        chosen.append(first)
        chosen_fingerprints.append(VisualFingerprint.from_reference(first[0]))

        while len(chosen) < k:
            best_pick: tuple[AestheticReference, float] | None = None
            best_distance = -1.0
            for ref, score in candidates:
                if any(ref.reference_id == c[0].reference_id for c in chosen):
                    continue
                if score < threshold or not available(ref):
                    continue
                distance = min(
                    1.0
                    - cause_similarity(
                        ref.illah.attributes, c[0].illah.attributes, attribute_weights=self._idf
                    )
                    for c in chosen
                )
                # Prefer distant, but never at the cost of relevance.
                objective = distance * (0.5 + 0.5 * score)
                if objective > best_distance:
                    best_distance = objective
                    best_pick = (ref, score)
            if best_pick is None:
                break
            chosen.append(best_pick)
            chosen_fingerprints.append(VisualFingerprint.from_reference(best_pick[0]))

        results: list[QiyasResult] = []
        for ref, score in chosen:
            tokens, adaptations = self._adapt(ref, essence)
            results.append(
                QiyasResult(
                    reference_id=ref.reference_id,
                    reference_name=ref.name,
                    domain=ref.domain,
                    similarity=score,
                    tokens=tokens,
                    shared_illah=frozenset(essence.illah.attributes & ref.illah.attributes),
                    unmatched_illah=frozenset(essence.illah.attributes - ref.illah.attributes),
                    adaptations=adaptations,
                )
            )
        return results

    # -- adaptation -------------------------------------------------------
    def _adapt(
        self, ref: AestheticReference, essence: Essence
    ) -> tuple[DesignTokens, tuple[str, ...]]:
        """Bend the reference's tokens toward the essence's unmet causes.

        Two rules, both deterministic and both recorded:

        1. **Contrast floor** -- the ink is moved along lightness until it
           clears the stakes floor against the dominant field.  A beautiful
           palette that fails contrast is not a palette.
        2. **Density and motion** -- urgency tightens, calm loosens.  These
           are the two axes where a cause changes the artifact most.
        """
        tokens = ref.to_tokens()
        notes: list[str] = []

        # 1. contrast floor
        tokens, contrast_note = self._enforce_contrast(tokens, essence.stakes)
        if contrast_note:
            notes.append(contrast_note)

        # 2. density / motion
        causes = essence.illah.attributes
        if "urgency" in causes and tokens.density != "dense":
            tokens = replace(tokens, density="dense", motion_ms=min(tokens.motion_ms, 180))
            notes.append("urgency: density -> dense, motion capped at 180ms")
        elif "low_cognitive_load" in causes and tokens.density == "dense":
            tokens = replace(tokens, density="airy", grid_columns=min(tokens.grid_columns, 8))
            notes.append("low_cognitive_load: density -> airy, grid narrowed")
        elif "high_information_density" in causes and tokens.density == "airy":
            tokens = replace(tokens, density="balanced")
            notes.append("high_information_density: density -> balanced")

        if "calm" in causes and tokens.motion_ms < 320:
            tokens = replace(tokens, motion_ms=320)
            notes.append("calm: motion lengthened to 320ms")

        if "playfulness" in causes and tokens.radius_px == 0:
            tokens = replace(tokens, radius_px=8)
            notes.append("playfulness: radius 0 -> 8px")

        if ("trust" in causes or "authority" in causes) and tokens.radius_px > 4:
            tokens = replace(tokens, radius_px=2)
            notes.append("trust/authority: radius capped at 2px")

        if "hierarchy_by_scale" in causes and tokens.type_scale < 1.25:
            tokens = replace(tokens, type_scale=1.25)
            notes.append("hierarchy_by_scale: type scale widened to 1.25")

        return tokens, tuple(notes)

    @staticmethod
    def _enforce_contrast(tokens: DesignTokens, stakes: Stakes) -> tuple[DesignTokens, str]:
        floor = stakes_policy(stakes).min_contrast
        roles = tokens.by_role
        field = roles.get("dominant")
        ink = roles.get("secondary")
        if field is None or ink is None:
            return tokens, ""

        current = contrast_ratio(ink.hex, field.hex)
        if current >= floor:
            return tokens, ""

        new_hex, achieved = adjust_for_contrast(ink.hex, field.hex, floor)
        if achieved < floor:
            # Could not reach the floor by lightness alone: swap to the
            # extreme that maximises it.
            new_hex, achieved = adjust_for_contrast(ink.hex, field.hex, 21.0)

        new_palette = tuple(
            replace(c, hex=new_hex, name=f"{c.name} (contrast-adjusted)")
            if c.role == "secondary"
            else c
            for c in tokens.palette
        )
        note = (
            f"contrast: ink {ink.hex} on {field.hex} was {current:.2f}:1, "
            f"below the {floor:.1f}:1 floor for {stakes.label} stakes; "
            f"moved to {new_hex} ({achieved:.2f}:1)"
        )
        return replace(tokens, palette=new_palette), note


def load_default_store() -> IsnadMemoryStore:
    """Load the packaged reference set."""
    try:
        ref = resources.files("tawatur").joinpath("data/isnad.json")
        with ref.open("r", encoding="utf-8") as fh:
            return IsnadMemoryStore.from_dict(json.load(fh))
    except (FileNotFoundError, ModuleNotFoundError):  # pragma: no cover - source checkout
        fallback = Path(__file__).parent / "data" / "isnad.json"
        return IsnadMemoryStore.from_json_file(fallback)
