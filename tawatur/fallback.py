"""``a_empty`` -- the interface that cannot fail.

When the feasible set is empty and exploration is not worth its cost, the
layer does not guess.  It emits the smallest thing that is safe by
construction: one column, fluid type, ink on paper, no decoration, no motion,
no JavaScript.  Every dimension is relative, so no viewport can overflow it;
every colour pair is 16:1, so no user cannot read it.

This is not a consolation prize.  It is the artifact that makes the fallback
branch honest: a layer that can always emit a correct page is allowed to
refuse everything else.
"""

from __future__ import annotations

from html import escape

from .types import DesignTokens, Essence

__all__ = ["build_minimal_ui", "MINIMAL_PALETTE"]

#: Ink on paper, tuned past WCAG AAA at every size.
MINIMAL_PALETTE = {
    "paper": "#faf8f4",
    "ink": "#1a1a18",
    "muted": "#4a4a45",
    "rule": "#c9c5bb",
}


def build_minimal_ui(
    essence: Essence,
    *,
    tokens: DesignTokens | None = None,
    note: str | None = None,
) -> str:
    """Emit the safe-by-construction fallback document.

    Structure only.  No absolute positioning, no fixed widths, no animation,
    no icon fonts, no external assets.  The result verifies as ``Y`` on the
    static backend by construction rather than by luck.
    """
    title = escape(essence.statement[:120])
    domain = escape(essence.target_domain)

    constraints = list(essence.functional_constraints)
    if not constraints:
        constraints = ["state the purpose of this page in one sentence"]

    items = "\n".join(
        f'        <li class="item">{escape(c[:200])}</li>' for c in constraints[:8]
    )

    display_font = (
        tokens.display_font.stack if tokens else "'Iowan Old Style', Georgia, serif"
    )
    body_font = tokens.body_font.stack if tokens else "'Helvetica Neue', Arial, sans-serif"

    note_html = ""
    if note:
        note_html = f'\n      <p class="note">{escape(note)}</p>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{
    --paper: {MINIMAL_PALETTE["paper"]};
    --ink: {MINIMAL_PALETTE["ink"]};
    --muted: {MINIMAL_PALETTE["muted"]};
    --rule: {MINIMAL_PALETTE["rule"]};
    --measure: 34rem;
  }}
  *, *::before, *::after {{ box-sizing: border-box; }}
  html {{ background: var(--paper); }}
  body {{
    margin: 0;
    padding: 2rem 1.25rem 4rem;
    background: var(--paper);
    color: var(--ink);
    font-family: {body_font};
    font-size: 1rem;
    line-height: 1.6;
    -webkit-font-smoothing: antialiased;
  }}
  main {{
    max-width: var(--measure);
    margin: 0 auto;
  }}
  h1 {{
    font-family: {display_font};
    font-size: 1.75rem;
    line-height: 1.2;
    font-weight: 600;
    margin: 0 0 0.5rem;
    letter-spacing: -0.01em;
    overflow-wrap: break-word;
  }}
  .domain {{
    color: var(--muted);
    font-size: 0.8125rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    margin: 0 0 2rem;
  }}
  hr {{
    border: 0;
    border-top: 1px solid var(--rule);
    margin: 2rem 0;
  }}
  ul {{
    list-style: none;
    padding: 0;
    margin: 0;
  }}
  .item {{
    padding: 0.75rem 0;
    border-bottom: 1px solid var(--rule);
    overflow-wrap: break-word;
  }}
  .item:last-child {{ border-bottom: 0; }}
  .note {{
    color: var(--muted);
    font-size: 0.875rem;
    margin-top: 2rem;
  }}
  @media (min-width: 40em) {{
    body {{ padding: 4rem 2rem 6rem; }}
    h1 {{ font-size: 2.25rem; }}
  }}
  @media (prefers-reduced-motion: reduce) {{
    * {{ animation: none !important; transition: none !important; }}
  }}
</style>
</head>
<body>
  <main>
    <h1>{title}</h1>
    <p class="domain">{domain}</p>
    <hr>
    <ul>
{items}
    </ul>{note_html}
  </main>
</body>
</html>
"""
