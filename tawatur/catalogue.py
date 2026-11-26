"""The named accidents.

A cliché you cannot name is a cliché you cannot ban.  This module is the
canonical list: every entry has an id, a regex, a weight, and a reason.  The
abstractor seeds it into every decomposition; the verifier scores against it.

Weights are calibrated so that the canonical "AI startup landing page" stack
-- violet gradient, Inter, centred card on a full-viewport flex, glass blur,
three-column feature grid, generic marketing copy -- crosses the catastrophe
threshold on its own, while a single stray rounded corner does not.
"""

from __future__ import annotations

from .types import Accidents, BannedPattern, Essence

__all__ = [
    "BASELINE_PATTERNS",
    "BASELINE_ACCIDENTS",
    "BANNED_FONTS",
    "BANNED_HUE_RANGES",
    "SLOP_CATASTROPHE_THRESHOLD",
    "essence_exempted_slop_ids",
]

#: Aggregate slop score at or above which an artifact is catastrophic
#: (``Cat(a)``) regardless of everything else.
SLOP_CATASTROPHE_THRESHOLD = 0.75

#: Typefaces whose ubiquity is itself the tell.  A single one of these is not
#: a crime; using one of them *as the entire typographic system* is.
BANNED_FONTS: tuple[str, ...] = (
    "Inter",
    "Roboto",
    "Poppins",
    "Montserrat",
    "Open Sans",
    "Lato",
    "Nunito",
    "Raleway",
    "DM Sans",
    "Manrope",
    "Plus Jakarta Sans",
    "Oswald",
    "Playfair Display",
    "Source Sans Pro",
    "Work Sans",
)

#: Hue windows (degrees) that read as "generic SaaS": violet through fuchsia.
BANNED_HUE_RANGES: tuple[tuple[float, float], ...] = ((250.0, 300.0), (300.0, 330.0))

#: Rules a domain may explicitly require.  IDs match ``triggered_ids``: raw
#: pattern ids for catalogue regexes, un-prefixed ids for programmatic checks.
_HUE_STYLE_IDS = frozenset(
    {"violet-saas-hex", "gradient-hue", "neon-glow"}
)
_SYMMETRY_STYLE_IDS = frozenset(
    {"centered-card", "card-trio", "three-column-feature-grid"}
)
#: A domain tag explains *shape*, not palette.  A medical dashboard may need
#: a symmetric grid; it does not thereby ask for violet or neon.
_DOMAIN_STYLE_EXEMPTIONS: dict[str, frozenset[str]] = {
    "medical": _SYMMETRY_STYLE_IDS,
    "banking": _SYMMETRY_STYLE_IDS,
    "dashboard": _SYMMETRY_STYLE_IDS,
}


def essence_exempted_slop_ids(
    essence: Essence | None,
    *,
    banned_hue_ranges: tuple[tuple[float, float], ...] = BANNED_HUE_RANGES,
) -> frozenset[str]:
    """Slop rule ids an essence explicitly permits.

    An exemption is narrow: it logs the hit as ``info`` and removes it from the
    active slop score.  It never exempts a proof, only an accident catalogue
    rule whose style the requester actually asked for.

    A hue permission is range-aware.  Allowing green (100-140 degrees) must
    not silently permit the violet/fuchsia windows (250-330 degrees).  The
    allowed window has to overlap a banned window before a hue rule is
    excused.
    """
    if essence is None:
        return frozenset()

    exempted: set[str] = set()
    if essence.allow_symmetry:
        exempted |= _SYMMETRY_STYLE_IDS
    if any(
        max(low, banned_low) <= min(high, banned_high)
        for low, high in essence.allowed_hue_ranges
        for banned_low, banned_high in banned_hue_ranges
    ):
        exempted |= _HUE_STYLE_IDS
    for tag in essence.domain_tags:
        exempted |= _DOMAIN_STYLE_EXEMPTIONS.get(tag.strip().lower(), frozenset())
    return frozenset(exempted)


BASELINE_PATTERNS: tuple[BannedPattern, ...] = (
    # ---- palette ---------------------------------------------------------
    BannedPattern(
        pattern_id="violet-saas-hex",
        label="the violet SaaS accent",
        regex=r"#(?:7c3aed|8b5cf6|a855f7|6366f1|c084fc|d946ef|e879f9|9333ea)\b",
        weight=0.30,
        category="palette",
        rationale="The default accent of every generated landing page since 2023.",
    ),
    BannedPattern(
        pattern_id="gradient-text",
        label="gradient-filled headline text",
        regex=r"(?:-webkit-)?background-clip\s*:\s*text",
        weight=0.30,
        category="typography",
        rationale="Decorative treatment that trades legibility for novelty.",
    ),
    BannedPattern(
        pattern_id="neon-glow",
        label="neon glow / cyberpunk accent",
        regex=r"(?:text-shadow\s*:\s*0\s+0\s+\d+px|#0ff\b|#f0f\b|#00ffff\b|#ff00ff\b)",
        weight=0.25,
        category="palette",
        rationale="Glow reads as a 2010 game HUD, not as a working interface.",
    ),
    BannedPattern(
        pattern_id="pure-black-on-white",
        label="pure #000 on pure #fff with no tonal system",
        regex=(
            r"(?=[\s\S]*(?<![-\w])color\s*:\s*#000(?:000)?\b)"
            r"(?=[\s\S]*background(?:-color)?\s*:\s*#fff(?:fff)?\b)"
        ),
        weight=0.15,
        category="palette",
        rationale="Untoned extremes are a sign that no palette was designed.",
    ),
    # ---- texture ---------------------------------------------------------
    BannedPattern(
        pattern_id="glassmorphism",
        label="glassmorphism blur",
        regex=r"backdrop-filter\s*:\s*blur",
        weight=0.25,
        category="texture",
        rationale="Blur costs GPU, harms contrast, and signals 'template'.",
    ),
    BannedPattern(
        pattern_id="floating-card-shadow",
        label="uniform soft floating-card shadow",
        regex=r"box-shadow\s*:\s*0\s+(?:1[0-9]|[2-9][0-9]|[1-9][0-9]{2})px\s+(?:[2-9][0-9]|[1-9][0-9]{2})px\s+[^;]*rgba\(\s*0\s*,\s*0\s*,\s*0\s*,\s*0?\.(?:0[1-9]|1)",
        weight=0.20,
        category="texture",
        rationale="Every card lifted off the page equally is no hierarchy at all.",
    ),
    # ---- layout ----------------------------------------------------------
    BannedPattern(
        pattern_id="three-column-feature-grid",
        label="three-column icon-title-paragraph feature grid",
        regex=r"grid-template-columns\s*:\s*repeat\(\s*3\s*,",
        weight=0.20,
        category="layout",
        rationale="The shape of a page that was never asked what it needed to say.",
    ),
    BannedPattern(
        pattern_id="pill-radius-everywhere",
        label="fully-rounded pills on containers",
        regex=r"border-radius\s*:\s*(?:9999px|999px|999em)",
        weight=0.15,
        category="layout",
        rationale="A pill on everything erases the distinction between button and card.",
    ),
    BannedPattern(
        pattern_id="zindex-9999",
        label="z-index 9999",
        regex=r"z-index\s*:\s*(?:9999|99999)\b",
        weight=0.10,
        category="layout",
        rationale="Stacking solved by escalation rather than by structure.",
    ),
    BannedPattern(
        pattern_id="transition-all",
        label="transition: all",
        regex=r"transition\s*:\s*all\b",
        weight=0.10,
        category="motion",
        rationale="Animating everything animates the things that should not move.",
    ),
    BannedPattern(
        pattern_id="outline-none",
        label="outline: none (focus removed)",
        regex=r"outline\s*:\s*(?:none|0)\b",
        weight=0.25,
        category="layout",
        rationale="Removing the focus ring removes keyboard users.",
    ),
    # ---- copy ------------------------------------------------------------
    BannedPattern(
        pattern_id="lorem-ipsum",
        label="lorem ipsum shipped as copy",
        regex=r"lorem\s+ipsum",
        weight=0.35,
        category="copy",
        rationale="Placeholder text in a deliverable is an unfinished deliverable.",
    ),
    BannedPattern(
        pattern_id="generic-marketing-copy",
        label="generic marketing verbs",
        regex=(
            r"\b(?:empower(?:ing)?|seamless(?:ly)?|revolutioni[sz]\w*|unlock(?:ing)?\s+your|"
            r"elevate\s+your|supercharg\w*|game[-\s]?chang\w*|cutting[-\s]edge|"
            r"next[-\s]gen(?:eration)?|transform\s+your|unleash\w*|effortless(?:ly)?|"
            r"state[-\s]of[-\s]the[-\s]art|reimagine|reinvent(?:ing)?|the\s+future\s+of)\b"
        ),
        weight=0.25,
        category="copy",
        rationale="Copy that could describe any product describes no product.",
    ),
    BannedPattern(
        pattern_id="ai-powered-badge",
        label="'AI-powered' as a value proposition",
        regex=r"\b(?:ai[-\s]powered|powered\s+by\s+ai|ai[-\s]driven)\b",
        weight=0.20,
        category="copy",
        rationale="Names the mechanism instead of the outcome.",
    ),
    # ---- iconography -----------------------------------------------------
    BannedPattern(
        pattern_id="emoji-as-icon",
        label="emoji standing in for iconography",
        regex=r"[\U0001F300-\U0001FAFF\u2600-\u27BF]",
        weight=0.20,
        category="iconography",
        rationale="Emoji render differently on every platform and carry no system.",
    ),
    BannedPattern(
        pattern_id="stock-photo-host",
        label="stock photo from a placeholder host",
        regex=(
            r"(?:unsplash\.com|placehold\.(?:it|co)|via\.placeholder\.com|"
            r"loremflickr\.com|picsum\.photos|dummyimage\.com)"
        ),
        weight=0.25,
        category="iconography",
        rationale="A hotlinked placeholder is not an asset and will 404 in production.",
    ),
    BannedPattern(
        pattern_id="random-avatar-service",
        label="random avatar service",
        regex=r"(?:pravatar\.cc|randomuser\.me|thispersondoesnotexist)",
        weight=0.15,
        category="iconography",
        rationale="Faces that belong to nobody, presented as customers.",
    ),
    # ---- typography ------------------------------------------------------
    BannedPattern(
        pattern_id="font-family-no-fallback",
        label="font-family with no fallback stack",
        regex=r"font-family\s*:\s*(?!.*,)(?!var\()[^;{}]{1,40};",
        weight=0.10,
        category="typography",
        rationale="No fallback means a blank page on a blocked font CDN.",
    ),
    BannedPattern(
        pattern_id="important-spam",
        label="!important used as a cascade strategy",
        regex=r"(?:!important[\s\S]*){4}",
        weight=0.15,
        category="typography",
        rationale="Four or more !important declarations is a specificity fight, not a stylesheet.",
    ),
)


BASELINE_ACCIDENTS = Accidents(
    surface_cliches=(
        "violet-to-fuchsia gradient",
        "centred hero card on a full-viewport flex container",
        "glassmorphism panels",
        "three identical feature cards in a row",
        "Inter (or Roboto / Poppins) as the entire type system",
        "emoji used as product iconography",
        "generic marketing verbs in the headline",
        "lorem ipsum left in place",
        "uniform drop shadows on every surface",
        "everything fully rounded",
    ),
    banned_patterns=BASELINE_PATTERNS,
    banned_fonts=BANNED_FONTS,
    banned_hue_ranges=BANNED_HUE_RANGES,
    banned_layouts=(
        "centred single card as the whole page",
        "three-column feature grid",
        "hero with two pill buttons side by side",
    ),
)
