"""Candidate generation.

Two generators, same interface:

* :class:`TokenTemplateGenerator` -- deterministic, offline, and good enough
  to be *approved*.  This matters more than it looks: a governance layer that
  can only ever reject has not been tested, it has only been pointed at bad
  input.  The suite needs a design that earns ``Y`` without a model in the
  loop.
* :class:`LLMGenerator` -- hands the tokens and the banned list to a model and
  asks for one file back.

Both return the same :class:`GeneratedArtifact`, so the verifier does not
know or care which produced it.  Provenance is recorded, never assumed.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from html import escape
from typing import Mapping, Sequence

from .abstractor import Decomposition
from .checks.contrast import contrast_ratio, hex_to_rgb, rgb_to_hex
from .llm_adapter import AdapterError, BaseLLMAdapter, CompletionRequest, Message
from .types import Accidents, DesignTokens, Essence

__all__ = [
    "GeneratedArtifact",
    "BaseGenerator",
    "TokenTemplateGenerator",
    "LLMGenerator",
    "blend",
]


def blend(a_hex: str, b_hex: str, t: float) -> str:
    """Linear blend in sRGB.  ``t=0`` returns ``a``, ``t=1`` returns ``b``."""
    ar, ag, ab = hex_to_rgb(a_hex)
    br, bg, bb = hex_to_rgb(b_hex)
    return rgb_to_hex(
        ar + (br - ar) * t,
        ag + (bg - ag) * t,
        ab + (bb - ab) * t,
    )


@dataclass(frozen=True, slots=True)
class GeneratedArtifact:
    code: str
    generator: str
    model_id: str = "none"
    cost: float = 0.0
    latency_ms: float = 0.0
    notes: tuple[str, ...] = ()

    @property
    def looks_like_html(self) -> bool:
        lowered = self.code.lower()
        return "<html" in lowered or "<!doctype" in lowered or "<body" in lowered


class BaseGenerator(ABC):
    """Produce one candidate artifact."""

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    def generate(
        self,
        essence: Essence,
        accidents: Accidents,
        tokens: DesignTokens | None,
        *,
        direction_label: str | None = None,
    ) -> GeneratedArtifact:
        ...


# ---------------------------------------------------------------------------
# Deterministic, token-driven generator
# ---------------------------------------------------------------------------


class TokenTemplateGenerator(BaseGenerator):
    """Build a real page from a reference's tokens, with no model.

    The output is deliberately quiet: one asymmetric grid, one type scale, one
    accent used once.  It is the control condition for the whole system.
    """

    name = "token-template"

    def __init__(self, *, variant: int = 0) -> None:
        self.variant = variant

    def generate(
        self,
        essence: Essence,
        accidents: Accidents,
        tokens: DesignTokens | None,
        *,
        direction_label: str | None = None,
    ) -> GeneratedArtifact:
        if tokens is None:
            raise ValueError("TokenTemplateGenerator needs design tokens")
        return GeneratedArtifact(
            code=_render_page(essence, tokens, direction_label),
            generator=self.name,
            model_id="deterministic",
            cost=0.0,
        )


def _render_page(essence: Essence, tokens: DesignTokens, direction_label: str | None) -> str:
    roles = tokens.by_role
    paper = roles.get("dominant")
    ink = roles.get("secondary")
    accent = roles.get("accent")
    if paper is None or ink is None or accent is None:
        raise ValueError("tokens must define dominant, secondary and accent")

    # A rule colour, blended so it reads as structure rather than text.
    rule = blend(paper.hex, ink.hex, 0.18)
    # The accent must be legible if it is ever used for a mark.
    accent_ink, _ = _safe_accent(accent.hex, paper.hex, 3.0)

    scale = tokens.type_scale
    sizes = [round(1.0 * (scale**i), 4) for i in range(5)]
    steps = tokens.spacing_scale
    pad_y = steps[min(4, len(steps) - 1)]
    gap = tokens.gutter_px

    title = escape(essence.statement[:160])
    domain = escape(essence.target_domain)
    audience = escape(essence.audience or "the people who use this every day")
    tone = ", ".join(essence.emotional_tone[:4]) or "plain"

    constraints = list(essence.functional_constraints) or [
        "state the purpose of this surface",
        "make the next action obvious",
    ]
    entries = "\n".join(
        f'          <li class="entry"><span class="entry__index">{i:02d}</span>'
        f'<span class="entry__text">{escape(c[:180])}</span></li>'
        for i, c in enumerate(constraints[:7], start=1)
    )

    label = escape(direction_label or f"{tokens.reference_name}")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{
    --paper: {paper.hex};
    --ink: {ink.hex};
    --accent: {accent_ink};
    --rule: {rule};
    --measure: 62rem;
    --gutter: {gap}px;
    --type-step: {max(scale, 1.25):g};
  }}
  *, *::before, *::after {{ box-sizing: border-box; }}
  html {{ background: var(--paper); }}
  body {{
    margin: 0;
    background: var(--paper);
    color: var(--ink);
    font-family: {tokens.body_font.stack};
    font-size: {sizes[0]}rem;
    line-height: 1.6;
    -webkit-font-smoothing: antialiased;
    text-rendering: optimizeLegibility;
  }}
  .sheet {{
    max-width: var(--measure);
    margin: 0 auto;
    padding: {pad_y}px 1.5rem {pad_y * 2}px;
  }}
  .masthead {{
    display: grid;
    gap: {steps[min(1, len(steps) - 1)]}px;
    padding-bottom: {steps[min(2, len(steps) - 1)]}px;
    border-bottom: 2px solid var(--accent);
  }}
  .eyebrow {{
    margin: 0;
    font-size: {sizes[0]}rem;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--ink);
    opacity: 0.72;
  }}
  h1 {{
    margin: 0;
    font-family: {tokens.display_font.stack};
    font-size: clamp(2.1rem, 7vw, 5.4rem);
    line-height: 1.08;
    letter-spacing: -0.015em;
    font-weight: 600;
    overflow-wrap: break-word;
    max-width: 22ch;
  }}
  .rule-mark {{
    display: block;
    width: 100%;
    height: auto;
    margin-top: {steps[min(2, len(steps) - 1)]}px;
    color: var(--accent);
  }}
  .rule-mark path {{
    fill: none;
    stroke: currentColor;
    stroke-width: 1.5;
    stroke-dasharray: 72;
    animation: trace 900ms ease-out both;
  }}
  @keyframes trace {{
    from {{ stroke-dashoffset: 72; }}
    to {{ stroke-dashoffset: 0; }}
  }}
  .lede {{
    margin: 0;
    max-width: 46ch;
    font-size: {sizes[1]}rem;
    line-height: 1.5;
  }}
  .ledger {{
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: {gap}px;
    margin-top: {steps[min(3, len(steps) - 1)]}px;
  }}
  .entries {{
    margin: 0;
    padding: 0;
    list-style: none;
    border-top: 1px solid var(--rule);
  }}
  .entry {{
    display: grid;
    grid-template-columns: 3rem minmax(0, 1fr);
    gap: 1rem;
    align-items: baseline;
    padding: {steps[min(1, len(steps) - 1)]}px 0;
    border-bottom: 1px solid var(--rule);
  }}
  .entry__index {{
    font-family: {tokens.body_font.stack};
    font-variant-numeric: tabular-nums;
    font-size: {sizes[0]}rem;
    color: var(--ink);
    opacity: 0.55;
  }}
  .entry__text {{
    font-size: {sizes[1]}rem;
    overflow-wrap: break-word;
  }}
  .margin {{
    font-size: {sizes[0]}rem;
    line-height: 1.7;
  }}
  .margin dt {{
    margin-top: {steps[min(1, len(steps) - 1)]}px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    font-size: {sizes[0]}rem;
    opacity: 0.62;
  }}
  .margin dd {{
    margin: 0.25rem 0 0;
    font-size: {sizes[1]}rem;
  }}
  .colophon {{
    margin-top: {steps[min(3, len(steps) - 1)]}px;
    padding-top: {steps[min(1, len(steps) - 1)]}px;
    border-top: 1px solid var(--rule);
    font-size: {sizes[0]}rem;
    opacity: 0.62;
  }}
  @media (min-width: 52em) {{
    .sheet {{ padding: {pad_y}px 2.5rem {pad_y * 2}px; }}
    h1 {{ font-size: {sizes[4]}rem; }}
    .ledger {{
      grid-template-columns: minmax(0, {tokens.asymmetry_ratio:.3f}fr) minmax(0, 1fr);
      gap: {gap * 2}px;
    }}
  }}
  @media (prefers-reduced-motion: reduce) {{
    * {{ animation: none !important; transition: none !important; }}
  }}
</style>
</head>
<body>
  <div class="sheet">
    <header class="masthead">
      <p class="eyebrow">{domain} &middot; {label}</p>
      <h1>{title}</h1>
      <p class="lede">Prepared for {audience}. Tone: {tone}.</p>
      <svg class="rule-mark" viewBox="0 0 72 18" role="img" aria-label="A measured rule resolving into one line">
        <path d="M1 15 L18 3 L34 15 L50 3 L71 9" />
      </svg>
    </header>
    <main class="ledger">
      <section aria-labelledby="requirements">
        <h2 id="requirements" class="eyebrow">Requirements</h2>
        <ol class="entries">
{entries}
        </ol>
      </section>
      <aside class="margin" aria-label="Design provenance">
        <dl>
          <dt>Reference</dt>
          <dd>{escape(tokens.reference_name)}</dd>
          <dt>Domain</dt>
          <dd>{escape(tokens.domain)}</dd>
          <dt>Density</dt>
          <dd>{escape(tokens.density)}</dd>
          <dt>Causes</dt>
          <dd>{escape(", ".join(sorted(tokens.illah.attributes)))}</dd>
        </dl>
      </aside>
    </main>
    <p class="colophon">
      Generated by tawatur from a {escape(tokens.domain)} reference.
      {escape(tokens.rationale)}
    </p>
  </div>
</body>
</html>
"""


def _safe_accent(accent_hex: str, paper_hex: str, floor: float) -> tuple[str, float]:
    from .checks.contrast import adjust_for_contrast

    ratio = contrast_ratio(accent_hex, paper_hex)
    if ratio >= floor:
        return accent_hex, ratio
    return adjust_for_contrast(accent_hex, paper_hex, floor)


# ---------------------------------------------------------------------------
# Model-backed generator
# ---------------------------------------------------------------------------

_LLM_SYSTEM = """\
You are the renderer inside a governed UI pipeline. The design decisions have
already been made for you. Your job is to express them in one HTML file.

NON-NEGOTIABLE:
1. Output ONE complete HTML document with an inline <style> block. No prose.
2. Use exactly the CSS custom properties given. Do not invent colours.
3. Every horizontal dimension must be relative (%/fr/rem/ch) or bounded by a
   max-width. Never a fixed px width.
4. Include <meta name="viewport" content="width=device-width, initial-scale=1">.
5. Include at least one @media width query and one prefers-reduced-motion block.
6. Set box-sizing: border-box on *, *::before, *::after.
7. Body text contrast must be at least {contrast}:1 against its background.
8. Every control needs an accessible name. No emoji. No lorem ipsum.
9. No absolute positioning for layout. No backdrop-filter. No gradient text.

FORBIDDEN SURFACE PATTERNS (these are the accidents we are removing):
{forbidden}

The reference this design derives from is {reference} ({domain}). It is not a
web reference; do not imitate its literal appearance, inherit its causes.
"""

_LLM_USER = """\
EFFECTIVE CAUSES: {causes}

TOKENS:
{css_vars}

WHAT THE PAGE MUST DO:
{constraints}

AUDIENCE: {audience}
TONE: {tone}
DENSITY: {density}
TYPE SCALE: {scale}
GRID: {columns} columns, {gutter}px gutter, asymmetry {asymmetry}

{direction}
Write the document.
"""


class LLMGenerator(BaseGenerator):
    """Ask a model for one file, constrained by tokens and a ban list."""

    name = "llm"

    def __init__(
        self,
        adapter: BaseLLMAdapter,
        *,
        temperature: float = 0.6,
        max_tokens: int = 6000,
    ) -> None:
        self.adapter = adapter
        self.temperature = temperature
        self.max_tokens = max_tokens

    def generate(
        self,
        essence: Essence,
        accidents: Accidents,
        tokens: DesignTokens | None,
        *,
        direction_label: str | None = None,
    ) -> GeneratedArtifact:
        if tokens is None:
            raise ValueError("LLMGenerator needs design tokens to constrain the model")

        forbidden = "\n".join(f"  - {c}" for c in accidents.surface_cliches[:12])
        css_vars = "\n".join(f"  {k}: {v};" for k, v in tokens.css_variables().items())
        constraints = "\n".join(f"  - {c}" for c in essence.functional_constraints) or "  - (unspecified)"

        contrast = "7.0" if essence.stakes.value >= 2 else "4.5"
        direction = (
            f"DIRECTION: {direction_label}\n" if direction_label else ""
        )

        request = CompletionRequest(
            messages=(
                Message(
                    "system",
                    _LLM_SYSTEM.format(
                        contrast=contrast,
                        forbidden=forbidden,
                        reference=tokens.reference_name,
                        domain=tokens.domain,
                    ),
                ),
                Message(
                    "user",
                    _LLM_USER.format(
                        causes=", ".join(sorted(essence.illah.attributes)),
                        css_vars=css_vars,
                        constraints=constraints,
                        audience=essence.audience or "unspecified",
                        tone=", ".join(essence.emotional_tone) or "plain",
                        density=tokens.density,
                        scale=tokens.type_scale,
                        columns=tokens.grid_columns,
                        gutter=tokens.gutter_px,
                        asymmetry=tokens.asymmetry_ratio,
                        direction=direction,
                    ),
                ),
            ),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

        result = self.adapter.complete(request)
        code = _extract_html(result.text)
        return GeneratedArtifact(
            code=code,
            generator=self.name,
            model_id=result.model_id,
            cost=result.cost if result.cost is not None else self.adapter._estimate_cost(result),
            latency_ms=result.latency_ms,
        )


def _extract_html(text: str) -> str:
    """Pull the document out of a fenced or prefixed completion."""
    stripped = text.strip()
    if stripped.startswith("```"):
        for chunk in stripped.split("```"):
            body = chunk.strip()
            if body.lower().startswith("html"):
                body = body[4:].strip()
            if body.lower().startswith("<!doctype") or body.lower().startswith("<html"):
                return body
    lowered = stripped.lower()
    for marker in ("<!doctype html", "<html"):
        idx = lowered.find(marker)
        if idx != -1:
            return stripped[idx:]
    return stripped
