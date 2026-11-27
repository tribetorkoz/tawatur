# AETHER-OS — Flagship SaaS Landing Page (design doc v1)

Status: **awaiting partner approval** · Date: 2026-11-27 · Artifact: `saas_showcase.html`

## 1. Request, restated without style words

Build one self-contained HTML page that presents **AETHER-OS**, an autonomous orbital
and deep-tech infrastructure telemetry platform, well enough to serve as the public
proof of what `tawatur` + deliberate AI craft can produce. The page must contain a
live telemetry hero, an architecture/capabilities grid, a monthly/annual price
toggle, and a technical footer, and it must earn `Grade: Y` from the real verifier.

## 2. Φ_Sina — Essence / Accident decomposition

Computed with `tawatur.abstractor.EssenceAccidentDecomposer` (deterministic path),
not guessed:

- **Stakes:** LOW (the layer decides; a landing page is a landing page)
- **Illah:** `focus, glanceability, hierarchy_by_scale, precision, restraint, rhythm, urgency`
- **Tone found in request:** quiet, editorial, technical
- **Allowed hue window:** amber `35–60°` (explicitly requested; does **not** overlap the banned violet/fuchsia windows)

Plain-language essence: *an instrument panel that a flight controller would trust —
numbers first, ornament never, one signal colour used only where a decision is made.*

**Binding blacklist:** violet/blue SaaS gradients, gradient text, glow, glass blur,
Inter/Roboto/Poppins as the type system, centred three-card hero, repeating
`card/feature/tile/panel` classes, emoji icons, placeholder hosts, lorem ipsum,
generic marketing verbs, `transition: all`, `outline: none`, pill radius everywhere,
shadow on every surface, unmodular font-size soup.

## 3. Qiyas — cross-domain source

`find_cross_domain_analogy` with a live `NoveltyState` selected:

> **Müller-Brockmann — *Grid Systems in Graphic Design* (1981)**, print, `Sim_cause = 0.5513`

Shared causes: `glanceability, hierarchy_by_scale, precision, restraint, rhythm`.
Borrowed **causes**, not costume:

- a grid is an argument about what relates to what → asymmetric 12-column field, ratio 1.5
- one signal colour, used once → amber appears only at decision/state boundaries
- zero radius, hard rules, dense but ruled information → no pills, no floating cards
- 160 ms `cubic-bezier(0.4, 0, 0.2, 1)` as the base motion signature

Deliberate transposition: uncoated stock → carbon/obsidian; signal red → aerospace
amber; Swiss print poster → cybernetic aerospace telemetry. The fingerprint was
recorded before rendering so a later UI task cannot repeat this direction.

## 4. OKLCH colour science

Perceptual tokens (OKLCH) with hex aliases where the static verifier needs a
resolvable contrast pair. Saturation lives almost entirely in the single amber role.

| Role | OKLCH | Hex alias | Use |
|---|---|---|---|
| void | `oklch(0.13 0.006 255)` | `#101114` | page canvas |
| carbon | `oklch(0.175 0.008 255)` | `#191b1f` | raised fields |
| graphite | `oklch(0.23 0.010 255)` | `#24272c` | rules / wells |
| bone | `oklch(0.965 0.008 85)` | `#F2EEE3` | primary type |
| bone-dim | `oklch(0.78 0.010 85)` | `#C6C1B5` | secondary type |
| bone-mute | `oklch(0.58 0.010 85)` | `#918D84` | labels (still ≥ 4.5:1 on void) |
| signal | `oklch(0.79 0.155 62)` | `#E8A33D` | the one decision colour |
| signal-hot | `oklch(0.88 0.15 70)` | `#F5C46A` | active state only |

No gradients. Depth comes from rules, density, and negative space.

## 5. Type system

- **Display/editorial:** `Instrument Serif` (regular + italic) — the italic is used for exactly one word, never decoration.
- **Technical:** `IBM Plex Mono` — every label, number, unit, and control.
- Fonts loaded through `@font-face` inside the local `<style>` (no `<link rel="stylesheet">`, no `@import`) so the static gate remains the source of truth.
- Modular scale `--type-step: 1.25`; dramatic bounded `clamp()` display size; `font-variant-numeric: tabular-nums`.

## 6. Choreographed motion

GSAP + ScrollTrigger + SplitText and Lenis are loaded from CDN but **called inline**
(`gsap.from`, `ScrollTrigger.create`, `new Lenis`) so they are real, not decorative
references. The hero dynamically imports Three.js and runs a WebGL wireframe orbital
body in a `requestAnimationFrame` loop with pointer parallax, sweep, and live
readouts; if the import or WebGL context fails, a Canvas 2D orbital renderer and a
static inline SVG mark keep the viewport populated. Inline SVG diagrams use CSS
`stroke-dashoffset` tracing. A real `@media (prefers-reduced-motion: reduce)` guard
stops all of it.

## 7. Page architecture (asymmetric, never three equal cards)

1. **Masthead** — wordmark, status line `TELEMETRY NOMINAL`, section index, access control.
2. **Hero** — unequal columns; left editorial statement + two tactile CTAs; right live Three.js WebGL orbital viewport with bracketed corners, 2D/SVG fallback, and numeric readout; simulated-telemetry label.
3. **01 / Architecture** — bento field of unequal modules, bespoke SVG signal-path diagrams, pointer-reactive crosshair state.
4. **02 / Capabilities** — sticky index + ruled specification rows with real units and edge cases.
5. **03 / Configuration** — Monthly/Annual ledger toggle with animated numeric transition, not three price cards.
6. **Closing signal** — one full-width declarative panel, single action.
7. **Technical footer** — coordinates, build hash, status, boundaries.

## 8. Verification contract (non-negotiable)

Target command:

```
python -m tawatur verify saas_showcase.html --prompt "<approved prompt>" --json
```

Required result: `grade Y`, `is_catastrophic false`, `slop_score 0.0`,
`safety.passed true`, `craft.passed true` (4/4 checks), `aesthetics.passed true`
(`M` in 0.8–3.0, `C >= 0.35`, hierarchy ≥ 2.0, whitespace 0.08–0.55), zero failed
invariants. Fix the artifact, never the gate.

## 9. Build approaches — decision

**Approved on 2026-11-27: B — Three.js Orbital Instrument.** The founder chose spectacle
over the lower-risk canvas-only path. The hero therefore uses a real WebGL wireframe
orbital body with a Canvas 2D / inline-SVG fallback, while keeping the static `tawatur`
proof identical to approach A.

- A — Mission Console: Canvas 2D orbital telemetry; minimum runtime risk. Not selected.
- **B — Three.js Orbital Instrument (SELECTED):** WebGL wireframe body, shader-grade trails, GSAP/Lenis storytelling; heavier dependency with a tested fallback.
- C — Printed Telemetry Dossier: SVG/CSS-only, calmer but weaker on live pointer reactivity. Not selected.

## 10. Out of scope

No commit, push, deployment, external posting, or irreversible action. No live API
integration. No invented customer testimonials. Telemetry values are explicitly
labelled simulated.
