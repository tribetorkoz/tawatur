"""Domain model: stakes, essence, accidents, design tokens.

The split that everything else rests on:

* ``Essence``  -- what the interface must *do*, for whom, at what cost of
  failure.  Not negotiable with the model.
* ``Accidents`` -- the disposable surface: which gradient, which font, which
  card.  These are named up front so they can be *banned* rather than merely
  discouraged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from enum import IntEnum
from typing import Iterable, Literal, Mapping, Sequence

from .lattice import Grade

__all__ = [
    "Stakes",
    "g_min",
    "Illah",
    "Essence",
    "BannedPattern",
    "Accidents",
    "FontChoice",
    "Color",
    "DesignTokens",
    "StakesPolicy",
    "stakes_policy",
]


# ---------------------------------------------------------------------------
# Stakes
# ---------------------------------------------------------------------------


class Stakes(IntEnum):
    """``stakes(G)`` -- the cost of getting this interface wrong."""

    LOW = 0
    MEDIUM = 1
    HIGH = 2
    CRITICAL = 3

    @property
    def min_grade(self) -> Grade:
        """``g_min(stakes(G))``."""
        return {
            Stakes.LOW: Grade.QY,
            Stakes.MEDIUM: Grade.Z,
            Stakes.HIGH: Grade.Y,
            Stakes.CRITICAL: Grade.Y,
        }[self]

    @property
    def require_sbc(self) -> bool:
        """Critical interfaces must be safe *by construction*, not by test."""
        return self is Stakes.CRITICAL

    @property
    def min_contrast(self) -> float:
        """Body-text contrast floor.  WCAG 2.1 AAA at HIGH and above."""
        return 7.0 if self >= Stakes.HIGH else 4.5

    @property
    def label(self) -> str:
        return self.name.lower()


def g_min(stakes: Stakes) -> Grade:
    """Free function form of ``Stakes.min_grade``."""
    return stakes.min_grade


@dataclass(frozen=True, slots=True)
class StakesPolicy:
    """Everything the controller needs to know about a stakes level."""

    stakes: Stakes
    min_grade: Grade
    require_sbc: bool
    min_contrast: float
    epsilon: float  # minimum acceptable rho_lcb
    catastrophic_tolerance: int  # how many catastrophe flags are survivable

    @property
    def label(self) -> str:
        return self.stakes.label


def stakes_policy(stakes: Stakes, *, epsilon: float | None = None) -> StakesPolicy:
    """Per-stakes safety policy.

    ``epsilon`` is the minimum acceptable lower bound on the artifact's
    safety.  The ladder below is calibrated against what is *reachable*: at
    a typical ``n = 35`` the ceiling is about 0.918 (Clopper-Pearson) or 0.920
    (Bayesian beta with a uniform prior).  An epsilon above the ceiling would
    reject even a perfect artifact, forever, which is the most expensive
    possible way to be careful.

    What each level tolerates at ``n = 35``:

    ========  =======  ==========================
    stakes    epsilon  failures still admissible
    ========  =======  ==========================
    LOW       0.55     ~10 of 35
    MEDIUM    0.70     ~5 of 35
    HIGH      0.82     ~3 of 35
    CRITICAL  0.90     0 -- perfection only
    ========  =======  ==========================

    :func:`tawatur.numerics.stats.max_achievable_lcb` exposes the ceiling, and
    the verifier reports when a policy is unreachable rather than silently
    rejecting everything.
    """
    default_epsilon = {
        Stakes.LOW: 0.55,
        Stakes.MEDIUM: 0.70,
        Stakes.HIGH: 0.82,
        Stakes.CRITICAL: 0.90,
    }[stakes]
    return StakesPolicy(
        stakes=stakes,
        min_grade=stakes.min_grade,
        require_sbc=stakes.require_sbc,
        min_contrast=stakes.min_contrast,
        epsilon=default_epsilon if epsilon is None else epsilon,
        catastrophic_tolerance=0,
    )


# ---------------------------------------------------------------------------
# Illah -- the effective cause
# ---------------------------------------------------------------------------

#: The canonical cause vocabulary.  Essences and aesthetic references are both
#: expressed in these terms, which is what makes cross-domain qiyas possible
#: at all: without a shared vocabulary, "compare the causes" is a wish.
ILLAH_VOCABULARY: tuple[str, ...] = (
    "restraint",
    "precision",
    "functional_clarity",
    "calm",
    "focus",
    "rhythm",
    "dignity",
    "warmth",
    "playfulness",
    "urgency",
    "glanceability",
    "high_information_density",
    "low_cognitive_load",
    "material_honesty",
    "craft_visible",
    "permanence",
    "hierarchy_by_light",
    "hierarchy_by_scale",
    "imperfection",
    "trust",
    "novelty",
    "intimacy",
    "authority",
    "energy",
)

ILLAH_SET = frozenset(ILLAH_VOCABULARY)


@dataclass(frozen=True, slots=True)
class Illah:
    """The effective cause of a design requirement.

    ``attributes`` is a subset of :data:`ILLAH_VOCABULARY`; ``rationale`` is
    the one-line reason, kept so a human can audit the analogy rather than
    take it on faith.
    """

    attributes: frozenset[str]
    rationale: str = ""

    def __post_init__(self) -> None:
        unknown = set(self.attributes) - ILLAH_SET
        if unknown:
            raise ValueError(f"unknown illah attribute(s): {sorted(unknown)}")

    def __or__(self, other: "Illah") -> "Illah":
        return Illah(self.attributes | other.attributes, self.rationale or other.rationale)

    def __len__(self) -> int:
        return len(self.attributes)


# ---------------------------------------------------------------------------
# Essence
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Essence:
    """``E_t`` -- the non-negotiable core of the request."""

    statement: str
    functional_constraints: tuple[str, ...]
    emotional_tone: tuple[str, ...]
    target_domain: str
    stakes: Stakes
    illah: Illah
    audience: str | None = None
    forbidden: tuple[str, ...] = ()
    source: Literal["llm", "heuristic", "merged"] = "llm"
    confidence: float = 1.0
    #: Explicit style permissions.  These exempt only the matching anti-slop
    #: rules; they never turn a failed proof into a pass.
    allow_symmetry: bool = False
    allowed_hue_ranges: tuple[tuple[float, float], ...] = ()
    domain_tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.statement.strip():
            raise ValueError("essence.statement must be non-empty")
        for low, high in self.allowed_hue_ranges:
            if not 0.0 <= low <= high <= 360.0:
                raise ValueError("allowed_hue_ranges must be ordered pairs in [0, 360]")

    @property
    def ambiguity(self) -> float:
        """How under-specified this essence is, in [0, 1].

        Used by the fallback gate: an ambiguous high-stakes request is a
        reason to ask the user, not to guess.
        """
        signals = 0.0
        if len(self.functional_constraints) == 0:
            signals += 0.55
        elif len(self.functional_constraints) == 1:
            signals += 0.25
        if not self.audience:
            signals += 0.20
        if len(self.emotional_tone) == 0:
            signals += 0.15
        if self.target_domain in {"", "unspecified", "generic"}:
            signals += 0.15
        return min(1.0, signals)

    def with_stakes(self, stakes: Stakes) -> "Essence":
        return replace(self, stakes=stakes)


# ---------------------------------------------------------------------------
# Accidents -- the disposable surface, named so it can be banned
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BannedPattern:
    """A named surface cliché to reject on sight.

    ``fatal`` patterns are catastrophic on their own; the rest accumulate
    into a slop score.
    """

    pattern_id: str
    label: str
    regex: str
    weight: float = 0.25
    fatal: bool = False
    category: Literal[
        "palette", "typography", "layout", "motion", "copy", "iconography", "texture"
    ] = "layout"
    rationale: str = ""

    def compile(self) -> re.Pattern[str]:
        return re.compile(self.regex, re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Accidents:
    """``A_t`` -- what must *not* appear, whatever else changes."""

    surface_cliches: tuple[str, ...] = ()
    banned_patterns: tuple[BannedPattern, ...] = ()
    banned_fonts: tuple[str, ...] = ()
    banned_hue_ranges: tuple[tuple[float, float], ...] = ()
    banned_layouts: tuple[str, ...] = ()

    def __add__(self, other: "Accidents") -> "Accidents":
        return Accidents(
            surface_cliches=_dedupe(self.surface_cliches + other.surface_cliches),
            banned_patterns=_dedupe_by(
                self.banned_patterns + other.banned_patterns, lambda p: p.pattern_id
            ),
            banned_fonts=_dedupe(self.banned_fonts + other.banned_fonts),
            banned_hue_ranges=self.banned_hue_ranges + other.banned_hue_ranges,
            banned_layouts=_dedupe(self.banned_layouts + other.banned_layouts),
        )

    @property
    def pattern_ids(self) -> frozenset[str]:
        return frozenset(p.pattern_id for p in self.banned_patterns)


def _dedupe(items: Iterable[str]) -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for item in items:
        seen.setdefault(item, None)
    return tuple(seen)


def _dedupe_by(items: Iterable, key) -> tuple:
    seen: dict[object, None] = {}
    out: list = []
    for item in items:
        k = key(item)
        if k in seen:
            continue
        seen[k] = None
        out.append(item)
    return tuple(out)


# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Color:
    """A palette entry with its target area share.

    ``ratio`` is the fraction of the surface this colour should occupy.
    The 60/30/10 rule is enforced by summing the three roles, not by hoping.
    """

    hex: str
    role: Literal["dominant", "secondary", "accent", "ink", "paper"]
    name: str
    ratio: float = 0.0

    def __post_init__(self) -> None:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", self.hex):
            raise ValueError(f"invalid hex colour {self.hex!r}")
        if not 0.0 <= self.ratio <= 1.0:
            raise ValueError("ratio must be in [0, 1]")

    @property
    def rgb(self) -> tuple[int, int, int]:
        h = self.hex.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

    @property
    def hsl(self) -> tuple[float, float, float]:
        return rgb_to_hsl(*self.rgb)


@dataclass(frozen=True, slots=True)
class FontChoice:
    family: str
    fallbacks: tuple[str, ...]
    category: Literal["serif", "sans", "mono", "display", "slab"]

    def __post_init__(self) -> None:
        # JSON gives lists; the type promises tuples.  Coerce rather than
        # trusting every caller to remember.
        if not isinstance(self.fallbacks, tuple):
            object.__setattr__(self, "fallbacks", tuple(self.fallbacks))

    @property
    def generic_fallback(self) -> str:
        return {
            "serif": "serif",
            "slab": "serif",
            "mono": "monospace",
            "display": "system-ui",
            "sans": "system-ui",
        }[self.category]

    @property
    def stack(self) -> str:
        parts = (self.family,) + tuple(self.fallbacks) + (self.generic_fallback, "sans-serif")
        # De-duplicate while preserving order, so `sans-serif` is never listed
        # twice when a caller already put it in the fallback list.
        seen: dict[str, None] = {}
        for part in parts:
            seen.setdefault(part, None)
        return ", ".join(seen)

    @property
    def is_generic(self) -> bool:
        generic = {"system-ui", "-apple-system", "sans-serif", "serif", "ui-sans-serif"}
        return self.family.lower() in generic


@dataclass(frozen=True, slots=True)
class DesignTokens:
    """Concrete tokens derived from a non-web reference.

    These are the *output* of qiyas.  The model never gets to pick a purple
    gradient when the cause says "hierarchy by light".
    """

    reference_id: str
    reference_name: str
    domain: str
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
    density: Literal["airy", "balanced", "dense"]
    illah: Illah
    rationale: str = ""

    # -- validation -------------------------------------------------------
    def __post_init__(self) -> None:
        if self.type_scale <= 1.0:
            raise ValueError("type_scale must be > 1.0 to form an ascending scale")
        if self.grid_columns < 1:
            raise ValueError("grid_columns must be >= 1")
        if self.asymmetry_ratio < 1.0:
            raise ValueError("asymmetry_ratio must be >= 1.0")
        if self.spacing_base_px < 2:
            raise ValueError("spacing_base_px too small")

    # -- colour -----------------------------------------------------------
    @property
    def by_role(self) -> dict[str, Color]:
        return {c.role: c for c in self.palette}

    @property
    def ratio_total(self) -> float:
        return round(sum(c.ratio for c in self.palette if c.role in {"dominant", "secondary", "accent"}), 6)

    def check_603010(self, *, tolerance: float = 0.06) -> tuple[bool, str]:
        """Verify the 60/30/10 area split."""
        roles = self.by_role
        missing = {"dominant", "secondary", "accent"} - roles.keys()
        if missing:
            return False, f"palette missing role(s): {sorted(missing)}"
        targets = {"dominant": 0.60, "secondary": 0.30, "accent": 0.10}
        problems = [
            f"{role} {roles[role].ratio:.2f} != {target:.2f}"
            for role, target in targets.items()
            if abs(roles[role].ratio - target) > tolerance
        ]
        if problems:
            return False, "; ".join(problems)
        return True, "60/30/10 satisfied"

    # -- derived css ------------------------------------------------------
    def css_variables(self) -> dict[str, str]:
        roles = self.by_role
        out = {
            "--tw-paper": roles.get("dominant", self.palette[0]).hex,
            "--tw-ink": roles.get("ink", self.palette[-1]).hex,
            "--tw-accent": roles.get("accent", self.palette[-1]).hex,
            "--tw-type-scale": f"{self.type_scale:.3f}",
            "--tw-space": f"{self.spacing_base_px}px",
            "--tw-radius": f"{self.radius_px}px",
            "--tw-gutter": f"{self.gutter_px}px",
            "--tw-motion": f"{self.motion_ms}ms",
            "--tw-ease": self.easing,
            "--tw-asymmetry": f"{self.asymmetry_ratio:.3f}",
            "--tw-display": self.display_font.stack,
            "--tw-body": self.body_font.stack,
        }
        return out

    def to_dict(self) -> dict:
        return {
            "reference_id": self.reference_id,
            "reference_name": self.reference_name,
            "domain": self.domain,
            "palette": [
                {"hex": c.hex, "role": c.role, "name": c.name, "ratio": c.ratio}
                for c in self.palette
            ],
            "display_font": self.display_font.family,
            "body_font": self.body_font.family,
            "type_scale": self.type_scale,
            "spacing_base_px": self.spacing_base_px,
            "spacing_scale": list(self.spacing_scale),
            "asymmetry_ratio": self.asymmetry_ratio,
            "grid_columns": self.grid_columns,
            "gutter_px": self.gutter_px,
            "radius_px": self.radius_px,
            "motion_ms": self.motion_ms,
            "easing": self.easing,
            "density": self.density,
            "illah": sorted(self.illah.attributes),
            "rationale": self.rationale,
        }


# ---------------------------------------------------------------------------
# Colour maths (shared by tokens and by the verifier)
# ---------------------------------------------------------------------------


def rgb_to_hsl(r: int, g: int, b: int) -> tuple[float, float, float]:
    """Return ``(hue_degrees, saturation_pct, lightness_pct)``."""
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    mx, mn = max(rf, gf, bf), min(rf, gf, bf)
    delta = mx - mn

    lightness = (mx + mn) / 2.0
    if delta == 0:
        return 0.0, 0.0, lightness * 100.0

    saturation = delta / (1.0 - abs(2.0 * lightness - 1.0))

    if mx == rf:
        hue = ((gf - bf) / delta) % 6.0
    elif mx == gf:
        hue = (bf - rf) / delta + 2.0
    else:
        hue = (rf - gf) / delta + 4.0

    return hue * 60.0, saturation * 100.0, lightness * 100.0
