"""``Phi_Sina`` -- the essence/accident decomposer.

    Phi_Sina(o_t) = (E_t, A_t)

The decomposer is where a request stops being a sentence and becomes a
constraint set.  It is deliberately strict about one thing: the model may
propose the *shape* of the essence, but the layer decides the stakes, the
cause vocabulary, and the accident list.  A model that is allowed to grade
its own homework will.

Two paths, same return type:

* **LLM path** -- a schema-constrained completion, validated field by field.
* **Deterministic path** -- keyword inference over the raw prompt.  This is
  not a degraded mode to be embarrassed about: it is what makes the layer
  testable, offline-capable, and auditable when a provider is down.

The accident list is always unioned with :data:`BASELINE_ACCIDENTS`, so a
model that "forgets" to ban the violet gradient does not thereby permit it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from typing import Any, Iterable, Mapping, Sequence

from .catalogue import BASELINE_ACCIDENTS
from .llm_adapter import (
    AdapterError,
    BaseLLMAdapter,
    CompletionRequest,
    Message,
)
from .types import (
    Accidents,
    BannedPattern,
    Essence,
    Illah,
    Stakes,
    stakes_policy,
)

__all__ = [
    "Decomposition",
    "EssenceAccidentDecomposer",
    "infer_stakes",
    "infer_illah",
    "ILLAH_TRIGGERS",
    "STAKES_TRIGGERS",
    "DECOMPOSITION_SCHEMA",
]


# ---------------------------------------------------------------------------
# Deterministic inference tables
# ---------------------------------------------------------------------------

#: attribute -> trigger keywords.  Deliberately overlapping: "simple" is both
#: restraint and low cognitive load, and pretending otherwise loses signal.
ILLAH_TRIGGERS: dict[str, tuple[str, ...]] = {
    "restraint": ("minimal", "minimalist", "simple", "sparse", "quiet", "understated", "restrained", "plain", "austere"),
    "precision": ("precise", "accurate", "exact", "technical", "engineering", "measurement", "tabular", "numeric", "calibrat"),
    "functional_clarity": ("clear", "obvious", "intuitive", "understandable", "self-explanatory", "utility", "tool", "workflow", "operational"),
    "calm": ("calm", "serene", "peaceful", "tranquil", "gentle", "soothing", "relaxing", "unhurried"),
    "focus": ("focus", "concentrate", "deep work", "reading", "reader", "editor", "writing", "attention", "distraction"),
    "rhythm": ("rhythm", "repetition", "repeating", "pattern", "sequence", "cadence", "list", "timeline", "schedule"),
    "dignity": ("dignified", "serious", "institutional", "civic", "formal", "memorial", "legal", "solemn", "ceremon"),
    "warmth": ("warm", "friendly", "human", "approachable", "cosy", "cozy", "comfortable", "hospitality", "care", "welcoming"),
    "playfulness": ("playful", "fun", "whimsical", "delightful", "kids", "children", "game", "toy", "creative", "colourful", "colorful"),
    "urgency": ("urgent", "alert", "emergency", "incident", "real-time", "realtime", "live", "on-call", "pager", "alarm"),
    "glanceability": ("glance", "at-a-glance", "dashboard", "monitor", "kpi", "metric", "status", "overview", "ops", "telemetry"),
    "high_information_density": ("dense", "data", "table", "spreadsheet", "analytics", "report", "log", "inventory", "catalog", "ledger", "many records"),
    "low_cognitive_load": ("simple", "easy", "beginner", "onboarding", "wizard", "step-by-step", "accessib", "elderly", "non-technical", "first-time"),
    "material_honesty": ("material", "honest", "texture", "physical", "craft", "wood", "paper", "concrete", "raw", "tactile"),
    "craft_visible": ("handmade", "craft", "artisan", "bespoke", "custom", "atelier", "artisanal", "hand-bound"),
    "permanence": ("permanent", "archival", "long-term", "record", "history", "ledger", "statute", "evergreen", "canonical"),
    "hierarchy_by_light": ("light", "shadow", "tonal", "dim", "dark", "luminous", "illuminat", "chiaroscuro", "glow-less"),
    "hierarchy_by_scale": ("typographic", "editorial", "magazine", "headline", "poster", "type scale", "typesetting"),
    "imperfection": ("organic", "imperfect", "wabi", "textured", "irregular", "hand-drawn", "sketch", "lived-in"),
    "trust": ("trust", "secure", "compliance", "audit", "bank", "finance", "payment", "insurance", "regulated", "hipaa", "soc2", "kyc", "attest"),
    "novelty": ("novel", "unique", "distinctive", "original", "unconventional", "bold", "avant", "unexpected"),
    "intimacy": ("intimate", "personal", "private", "journal", "diary", "one-on-one", "small group", "confessional"),
    "authority": ("authoritative", "official", "government", "enterprise", "expert", "research", "academic", "scientific", "peer-reviewed"),
    "energy": ("energetic", "dynamic", "vibrant", "loud", "sport", "fitness", "music", "festival", "high-tempo"),
}

#: stakes -> trigger keywords.  CRITICAL wins over HIGH wins over MEDIUM.
STAKES_TRIGGERS: dict[Stakes, tuple[str, ...]] = {
    Stakes.CRITICAL: (
        "medical", "healthcare", "patient", "dosage", "dose", "surgery", "surgical",
        "aviation", "flight deck", "nuclear", "radiation", "life support", "life-support",
        "safety-critical", "safety critical", "emergency", "fire", "police", "child",
        "children", "minor", "prescription", "clinical", "diagnos", "insulin",
        "pacemaker", "defibrillat", "air traffic", "hazard",
    ),
    Stakes.HIGH: (
        "financial", "finance", "payment", "banking", "trading", "audit", "compliance",
        "legal", "contract", "tax", "insurance", "security", "credential", "password",
        "authentication", "authorization", "gdpr", "hipaa", "pci", "access control",
        "payroll", "invoice", "billing", "pension", "mortgage", "identity", "kyc",
    ),
    Stakes.LOW: (
        "landing page", "marketing", "portfolio", "blog", "brochure", "splash",
        "teaser", "waitlist", "newsletter", "personal site", "about page",
    ),
}

DOMAIN_TRIGGERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("healthcare", ("medical", "patient", "clinical", "hospital", "health", "diagnos")),
    ("finance", ("bank", "finance", "payment", "trading", "invoice", "accounting", "ledger", "tax")),
    ("devtools", ("developer", "api", "sdk", "cli", "terminal", "logs", "deploy", "observability")),
    ("ecommerce", ("shop", "store", "cart", "checkout", "product page", "catalog")),
    ("education", ("course", "student", "lesson", "curriculum", "classroom", "learning")),
    ("logistics", ("shipment", "fleet", "warehouse", "route", "dispatch", "delivery")),
    ("legal", ("law firm", "case", "statute", "contract review", "litigation")),
    ("industrial", ("factory", "machine", "scada", "plc", "manufactur", "plant", "sensor")),
    ("editorial", ("magazine", "article", "essay", "publication", "news")),
)

_ILLAH_LOOKUP: dict[str, str] = {
    attr.replace("_", " "): attr for attr in ILLAH_TRIGGERS
}


# ---------------------------------------------------------------------------
# Schema handed to the model
# ---------------------------------------------------------------------------

DECOMPOSITION_SCHEMA: Mapping[str, Any] = {
    "type": "object",
    "required": ["essence", "accidents"],
    "additionalProperties": False,
    "properties": {
        "essence": {
            "type": "object",
            "required": [
                "statement",
                "functional_constraints",
                "emotional_tone",
                "target_domain",
                "stakes",
                "illah",
            ],
            "additionalProperties": False,
            "properties": {
                "statement": {"type": "string"},
                "functional_constraints": {"type": "array", "items": {"type": "string"}},
                "emotional_tone": {"type": "array", "items": {"type": "string"}},
                "target_domain": {"type": "string"},
                "audience": {"type": ["string", "null"]},
                "stakes": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                "illah": {"type": "array", "items": {"type": "string"}},
                "forbidden": {"type": "array", "items": {"type": "string"}},
                # Narrow, explicit permissions.  A model must not smuggle a
                # generic violet gradient in by calling it "medical".
                "allow_symmetry": {"type": "boolean"},
                "allowed_hue_ranges": {
                    "type": "array",
                    "items": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 2,
                        "maxItems": 2,
                    },
                },
                "domain_tags": {"type": "array", "items": {"type": "string"}},
            },
        },
        "accidents": {
            "type": "object",
            "required": ["surface_cliches", "banned_fonts", "banned_layouts"],
            "additionalProperties": False,
            "properties": {
                "surface_cliches": {"type": "array", "items": {"type": "string"}},
                "banned_fonts": {"type": "array", "items": {"type": "string"}},
                "banned_layouts": {"type": "array", "items": {"type": "string"}},
                "banned_pattern_ids": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
}

_SYSTEM_PROMPT = """\
You are the essence/accident decomposer inside a UI governance layer.

Your job is to separate what a request REQUIRES from what a request merely
suggests, so that the surface suggestions can be banned.

ESSENCE (E) -- non-negotiable. Extract:
  - statement: one sentence, the request restated without any style words
  - functional_constraints: what the interface must let a person DO. Verbs.
  - emotional_tone: how it should feel, in plain adjectives
  - target_domain: the industry or activity
  - audience: who uses it, or null
  - stakes: "low" | "medium" | "high" | "critical" -- the cost of getting it
    wrong. Medical, aviation, and money-moving interfaces are high or critical.
    A marketing page is low.
  - illah: the EFFECTIVE CAUSES. Choose ONLY from this vocabulary:
{illah}
    Pick the 3-6 attributes that actually explain why this interface must be
    shaped the way it must. Do not pick attributes that merely sound nice.
  - forbidden: anything the requester explicitly ruled out
  - allow_symmetry: true only if the requester explicitly asked for a
    symmetric/centred layout. Symmetry is otherwise a catalogue cliche.
  - allowed_hue_ranges: hue windows in degrees the requester explicitly
    asked for (e.g. [[100, 140]] for a green palette). Never infer these.
  - domain_tags: domain names that explain required shape, from
    "medical", "banking", "dashboard". A domain tag does NOT permit a hue.

ACCIDENTS (A) -- disposable surface, to be blacklisted:
  - surface_cliches: the specific generic things this request would produce
    if nobody intervened (name them concretely, e.g. "violet gradient hero")
  - banned_fonts: typefaces that would make this generic
  - banned_layouts: layout shapes that would be wrong here
  - banned_pattern_ids: ids from the catalogue below that apply

CATALOGUE OF KNOWN CLICHES:
{catalogue}

Return ONLY a JSON object matching this schema. No prose, no fences.
{schema}
"""

_USER_PROMPT = """\
REQUEST:
{prompt}

{extra}
Decompose it."""


@dataclass(frozen=True, slots=True)
class Decomposition:
    """The pair returned by ``decompose``, plus provenance."""

    essence: Essence
    accidents: Accidents
    path: str  # "llm" | "heuristic"
    warnings: tuple[str, ...] = ()
    raw: Mapping[str, Any] | None = None

    def __iter__(self):
        # Allows `essence, accidents = decomposer.decompose(prompt)`
        yield self.essence
        yield self.accidents


class EssenceAccidentDecomposer:
    """``Phi_Sina``."""

    def __init__(
        self,
        adapter: BaseLLMAdapter | None = None,
        *,
        temperature: float = 0.1,
        max_tokens: int = 2000,
        strict: bool = False,
        extra_accidents: Accidents | None = None,
    ) -> None:
        self.adapter = adapter
        self.temperature = temperature
        self.max_tokens = max_tokens
        #: When True, an adapter failure raises instead of degrading.
        self.strict = strict
        self.extra_accidents = extra_accidents

    # -- public API -------------------------------------------------------
    def decompose(self, prompt: str) -> Decomposition:
        """Return ``(Essence, Accidents)`` for a raw UI prompt."""
        if not prompt or not prompt.strip():
            raise ValueError("prompt must be non-empty")

        warnings: list[str] = []

        if self.adapter is not None and self.adapter.is_available():
            try:
                return self._decompose_with_llm(prompt, warnings)
            except (AdapterError, ValueError, KeyError, TypeError) as exc:
                if self.strict:
                    raise
                warnings.append(f"llm decomposition failed ({type(exc).__name__}: {exc}); fell back")
        elif self.adapter is not None:
            warnings.append("adapter unavailable; used deterministic decomposition")

        return self._decompose_heuristically(prompt, warnings)

    # -- LLM path ---------------------------------------------------------
    def _decompose_with_llm(self, prompt: str, warnings: list[str]) -> Decomposition:
        assert self.adapter is not None
        request = CompletionRequest(
            messages=(
                Message("system", self._system_prompt()),
                Message("user", _USER_PROMPT.format(prompt=prompt, extra="")),
            ),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            json_schema=DECOMPOSITION_SCHEMA,
        )
        result = self.adapter.complete(request)
        payload = result.json()

        if not isinstance(payload, dict):
            raise ValueError("decomposition payload was not an object")

        essence = self._parse_essence(payload.get("essence", {}), prompt, warnings)
        accidents = self._parse_accidents(payload.get("accidents", {}), warnings)

        # Cross-check: the model's stakes guess never overrides an explicit
        # signal in the prompt.  Under-stating stakes is the expensive error.
        inferred = infer_stakes(prompt)
        if inferred > essence.stakes:
            warnings.append(
                f"prompt implies stakes={inferred.label}, model said {essence.stakes.label}; "
                f"escalated to {inferred.label}"
            )
            essence = replace(essence, stakes=inferred)

        return Decomposition(
            essence=essence,
            accidents=accidents,
            path="llm",
            warnings=tuple(warnings),
            raw=payload,
        )

    def _system_prompt(self) -> str:
        catalogue = "\n".join(
            f"  - {p.pattern_id}: {p.label} ({p.category})" for p in BASELINE_ACCIDENTS.banned_patterns
        )
        return _SYSTEM_PROMPT.format(
            illah="\n".join(f"    {a}" for a in sorted(ILLAH_TRIGGERS)),
            catalogue=catalogue,
            schema=json.dumps(DECOMPOSITION_SCHEMA, indent=2),
        )

    def _parse_essence(
        self, raw: Mapping[str, Any], prompt: str, warnings: list[str]
    ) -> Essence:
        statement = str(raw.get("statement") or "").strip()
        if not statement:
            statement = _first_sentence(prompt)
            warnings.append("essence.statement missing; used first sentence of prompt")

        constraints = _as_str_tuple(raw.get("functional_constraints"))
        tone = _as_str_tuple(raw.get("emotional_tone"))
        domain = str(raw.get("target_domain") or "").strip() or infer_domain(prompt)
        audience = raw.get("audience")
        audience = str(audience).strip() if audience else None
        forbidden = _as_str_tuple(raw.get("forbidden"))

        stakes_raw = str(raw.get("stakes") or "").strip().lower()
        try:
            stakes = Stakes[stakes_raw.upper()] if stakes_raw else infer_stakes(prompt)
        except KeyError:
            warnings.append(f"unknown stakes {stakes_raw!r}; inferred instead")
            stakes = infer_stakes(prompt)

        attributes = _normalise_illah(raw.get("illah"))
        if not attributes:
            warnings.append("essence.illah missing or empty; inferred from prompt")
            attributes = infer_illah(prompt).attributes
        if not attributes:
            warnings.append("no illah attribute could be inferred; using restraint+functional_clarity")
            attributes = frozenset({"restraint", "functional_clarity"})

        allowed_ranges: list[tuple[float, float]] = []
        for pair in raw.get("allowed_hue_ranges") or ():
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                try:
                    allowed_ranges.append((float(pair[0]), float(pair[1])))
                except (TypeError, ValueError):
                    warnings.append(f"ignored malformed hue range {pair!r}")

        return Essence(
            statement=statement,
            functional_constraints=constraints,
            emotional_tone=tone,
            target_domain=domain,
            stakes=stakes,
            illah=Illah(frozenset(attributes), rationale="model-declared effective causes"),
            audience=audience,
            forbidden=forbidden,
            allow_symmetry=bool(raw.get("allow_symmetry", False)),
            allowed_hue_ranges=tuple(allowed_ranges),
            domain_tags=_as_str_tuple(raw.get("domain_tags")),
            source="llm",
            confidence=0.85,
        )

    def _parse_accidents(self, raw: Mapping[str, Any], warnings: list[str]) -> Accidents:
        pattern_ids = {str(p) for p in raw.get("banned_pattern_ids", []) or []}
        known = {p.pattern_id: p for p in BASELINE_ACCIDENTS.banned_patterns}

        extra_patterns: list[BannedPattern] = []
        for pid in pattern_ids:
            if pid in known:
                extra_patterns.append(known[pid])
            else:
                warnings.append(f"model named unknown pattern id {pid!r}; ignored")

        proposed = Accidents(
            surface_cliches=_as_str_tuple(raw.get("surface_cliches")),
            banned_patterns=tuple(extra_patterns),
            banned_fonts=_as_str_tuple(raw.get("banned_fonts")),
            banned_layouts=_as_str_tuple(raw.get("banned_layouts")),
        )
        return self._merge(proposed)

    # -- deterministic path ----------------------------------------------
    def _decompose_heuristically(self, prompt: str, warnings: list[str]) -> Decomposition:
        essence = Essence(
            statement=_first_sentence(prompt),
            functional_constraints=_extract_constraints(prompt),
            emotional_tone=_extract_tone(prompt),
            target_domain=infer_domain(prompt),
            stakes=infer_stakes(prompt),
            illah=infer_illah(prompt),
            audience=_extract_audience(prompt),
            forbidden=_extract_forbidden(prompt),
            allow_symmetry=_infer_allows_symmetry(prompt),
            allowed_hue_ranges=_infer_allowed_hue_ranges(prompt),
            domain_tags=_infer_domain_tags(prompt),
            source="heuristic",
            confidence=0.45,
        )
        if not essence.functional_constraints:
            warnings.append("no functional constraint detected in prompt")

        return Decomposition(
            essence=essence,
            accidents=self._merge(Accidents()),
            path="heuristic",
            warnings=tuple(warnings),
        )

    # -- shared -----------------------------------------------------------
    def _merge(self, proposed: Accidents) -> Accidents:
        merged = proposed + BASELINE_ACCIDENTS
        if self.extra_accidents is not None:
            merged = merged + self.extra_accidents
        return merged


# ---------------------------------------------------------------------------
# Free functions used by both paths and by the engine
# ---------------------------------------------------------------------------


def infer_stakes(prompt: str) -> Stakes:
    """``stakes(G)`` from the prompt alone.

    Under-stating stakes is the failure mode that actually hurts, so ties and
    near-misses resolve upward.
    """
    lowered = prompt.lower()
    for stakes in (Stakes.CRITICAL, Stakes.HIGH):
        if any(k in lowered for k in STAKES_TRIGGERS[stakes]):
            return stakes
    if any(k in lowered for k in STAKES_TRIGGERS[Stakes.LOW]):
        return Stakes.LOW
    return Stakes.MEDIUM


def infer_illah(prompt: str) -> Illah:
    """Map free text onto the canonical cause vocabulary."""
    lowered = prompt.lower()
    hits: list[str] = []
    for attr, keywords in ILLAH_TRIGGERS.items():
        if any(k in lowered for k in keywords):
            hits.append(attr)
    if not hits:
        # A prompt with no signal at all is still a request for clarity.
        hits = ["functional_clarity", "restraint"]
    return Illah(frozenset(hits), rationale="inferred from prompt keywords")


def infer_domain(prompt: str) -> str:
    lowered = prompt.lower()
    for domain, keywords in DOMAIN_TRIGGERS:
        if any(k in lowered for k in keywords):
            return domain
    return "generic"


#: Tags that explain a required *shape* and therefore permit symmetry rules.
#: They never permit a hue -- a domain is not a palette.
_DOMAIN_TAG_TRIGGERS: dict[str, tuple[str, ...]] = {
    "medical": ("medical", "clinical", "patient", "healthcare", "health"),
    "banking": ("banking", "bank", "finance", "payment", "ledger", "trading"),
    "dashboard": ("dashboard", "control panel", "workbench", "ops console"),
}

_SYMMETRY_TRIGGERS = (
    "symmetric",
    "symmetry",
    "centered layout",
    "centred layout",
    "balanced layout",
)

#: Explicit colour requests, mapped to approximate hue windows in degrees.
_HUE_TRIGGERS: dict[str, tuple[float, float]] = {
    "red": (0.0, 20.0),
    "orange": (20.0, 45.0),
    "amber": (35.0, 60.0),
    "yellow": (45.0, 70.0),
    "green": (100.0, 140.0),
    "emerald": (140.0, 170.0),
    "teal": (170.0, 200.0),
    "blue": (200.0, 250.0),
    "violet": (250.0, 290.0),
    "purple": (270.0, 300.0),
    "fuchsia": (290.0, 330.0),
}


def _infer_domain_tags(prompt: str) -> tuple[str, ...]:
    lowered = prompt.lower()
    return tuple(
        tag
        for tag, keywords in _DOMAIN_TAG_TRIGGERS.items()
        if any(keyword in lowered for keyword in keywords)
    )


def _infer_allows_symmetry(prompt: str) -> bool:
    lowered = prompt.lower()
    return any(keyword in lowered for keyword in _SYMMETRY_TRIGGERS)


def _infer_allowed_hue_ranges(prompt: str) -> tuple[tuple[float, float], ...]:
    lowered = prompt.lower()
    ranges: list[tuple[float, float]] = []
    for word, window in _HUE_TRIGGERS.items():
        if re.search(rf"\b{word}\b", lowered) and window not in ranges:
            ranges.append(window)
    return tuple(ranges)


def _as_str_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    if isinstance(value, (list, tuple)):
        return tuple(str(v).strip() for v in value if str(v).strip())
    return ()


def _normalise_illah(value: Any) -> frozenset[str]:
    from .types import ILLAH_SET

    out: set[str] = set()
    for item in _as_str_tuple(value):
        key = item.strip().lower().replace("-", "_").replace(" ", "_")
        if key in ILLAH_SET:
            out.add(key)
        elif key in _ILLAH_LOOKUP:
            out.add(_ILLAH_LOOKUP[key])
    return frozenset(out)


def _first_sentence(prompt: str) -> str:
    cleaned = re.sub(r"\s+", " ", prompt.strip())
    match = re.match(r"(.+?[.!?])(?:\s|$)", cleaned)
    sentence = match.group(1) if match else cleaned
    return sentence[:240]


_CONSTRAINT_VERBS = (
    "must", "should", "needs to", "need to", "has to", "have to", "require",
    "allow", "let", "enable", "show", "display", "list", "filter", "sort",
    "search", "edit", "create", "delete", "approve", "sign", "upload",
    "download", "export", "import", "compare", "track", "monitor", "alert",
    "notify", "assign", "review", "submit", "confirm", "cancel", "schedule",
)


def _extract_constraints(prompt: str) -> tuple[str, ...]:
    """Pull verb phrases that read as obligations.

    Splits on sentence and clause boundaries, then keeps clauses that carry a
    requirement verb.  Crude, and honestly labelled as heuristic upstream.
    """
    clauses = re.split(r"[.;\n]|,\s*(?:and|but|then)\s+", prompt)
    found: list[str] = []
    for clause in clauses:
        text = clause.strip(" -\t")
        if not text:
            continue
        low = text.lower()
        if any(v in low for v in _CONSTRAINT_VERBS):
            found.append(text[:160])
    # Deduplicate, preserve order.
    seen: dict[str, None] = {}
    for item in found:
        seen.setdefault(item, None)
    return tuple(seen)


_TONE_WORDS = (
    "calm", "serious", "playful", "warm", "clinical", "authoritative",
    "friendly", "minimal", "bold", "quiet", "dense", "airy", "urgent",
    "elegant", "industrial", "editorial", "institutional", "intimate",
    "energetic", "restrained", "dignified", "technical", "approachable",
)


def _extract_tone(prompt: str) -> tuple[str, ...]:
    lowered = prompt.lower()
    return tuple(w for w in _TONE_WORDS if w in lowered)


def _extract_audience(prompt: str) -> str | None:
    match = re.search(
        r"\bfor\s+([a-z][a-z\s\-]{2,40}?)(?:\s+(?:who|that|which)\b|[.,;]|$)",
        prompt,
        re.IGNORECASE,
    )
    if match:
        candidate = match.group(1).strip()
        if candidate.lower() not in {"the", "a", "an", "me", "us"}:
            return candidate
    return None


def _extract_forbidden(prompt: str) -> tuple[str, ...]:
    matches = re.findall(
        r"\b(?:no|not|never|avoid|without|don'?t use|do not use)\s+([a-z0-9\s\-']{2,40})",
        prompt,
        re.IGNORECASE,
    )
    return tuple(m.strip() for m in matches if m.strip())
