# AETHER-OS Flagship Landing Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce `saas_showcase.html`, a self-contained Awwwards-grade landing page for AETHER-OS that earns `Grade: Y` with zero slop and no failed invariants.

**Architecture:** One standalone HTML file with all CSS in a local `<style>` block and all behaviour in inline scripts. A Three.js WebGL wireframe orbital body anchors the hero, with a Canvas 2D fallback if the dynamic module import fails; GSAP/ScrollTrigger/SplitText and Lenis are referenced from CDN but genuinely called inline. The deterministic `tawatur` CLI is the delivery gate after every task.

**Tech Stack:** HTML5, CSS custom properties + OKLCH, Three.js (ES module, dynamic import), Canvas 2D, GSAP 3 + ScrollTrigger + SplitText, Lenis, fluid `clamp()` type, native `prefers-reduced-motion`.

**Spec:** `docs/superpowers/specs/2026-11-27-aether-os-flagship.md` (approved 2026-11-27, approach B — Three.js Orbital Instrument).

## Global Constraints

- Artifact path is exactly `saas_showcase.html` in the workspace root.
- Verification command is exactly `python -m tawatur verify saas_showcase.html --prompt "<approved prompt>" --json`.
- Required result: `grade Y`, `is_catastrophic false`, `slop_score 0.0`, `safety.passed true`, `craft.passed true` (4/4), `aesthetics.passed true`, zero failed invariants.
- Aesthetic constants are fixed and must not be edited: `M_MIN=0.8`, `M_MAX=3.0`, `C_MIN=0.35`, `HIERARCHY_MIN=2.0`, `WHITESPACE_MIN=0.08`, `WHITESPACE_MAX=0.55`.
- Sterile finding text is fixed: `Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)`.
- Never use a stylesheet `<link>`, `@import`, or CDN utility CSS: `uses_external_css()` would force browser-primary safety.
- Never use Inter/Roboto/Poppins/Montserrat/Open Sans/Lato/Nunito/Raleway/DM Sans/Manrope/Plus Jakarta Sans/Oswald/Playfair Display/Source Sans Pro/Work Sans.
- Never use violet/fuchsia hues, gradients, gradient text, glow, glass blur, emoji, placeholder hosts, lorem ipsum, generic marketing verbs, `transition: all`, `outline: none`, `border-radius: 9999px`, or `z-index: 9999`.
- Keep `position: absolute` to fewer than four CSS rules (group selectors if needed).
- Keep class names free of `card`, `feature`, `tile`, `panel`, `box` (three siblings trigger `card-trio`).
- Keep hex colours with saturation ≥ 0.15 to at most four distinct values so `_accent_score()` returns 1.0.
- Use only spacing values on the rem ladder `(0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4, 5, 6, 8)` or their px equivalents for anything parsed as padding/margin/gap.
- Include `<meta name="viewport">`, `lang="en"`, one `<title>`, one `<h1>`, a width-based media query, `box-sizing: border-box`, and a real active `prefers-reduced-motion: reduce` guard.
- No commit, push, deployment, network write, or external posting.

## Review Focus

- **Blocked font CDN** → the page must still render a deliberate serif/mono pair from fallback stacks; Task 1 verifies two declared families and `font_pairing: true`.
- **Three.js module import failure** → the hero must not become an empty box; Task 2 verifies a Canvas 2D fallback path and an inline SVG static mark in the same viewport.
- **Amber on carbon contrast** → every declared text colour must clear 4.5:1 (or 3:1 for large); Task 1 and Task 5 check `contrast-body` and `contrast-large` invariants.
- **Spacing rhythm vs. whitespace band** → decorative big paddings can push `whitespace_ratio` above 0.55; Task 5 checks the exact numeric field.
- **Accidental trio / absolute-layout drift** → bento and pricing must not collapse into three equal repeated classes or four absolute rules; Task 3 and Task 4 check `card-trio` and `absolute-layout` findings.

---

### Task 1: Document skeleton, OKLCH tokens, type system, semantic scaffold

**Files:**
- Create: `saas_showcase.html`

**Interfaces:**
- Produces: `:root` custom properties (`--void`, `--carbon`, `--graphite`, `--bone`, `--bone-dim`, `--bone-mute`, `--signal`, `--signal-hot`, `--type-step`, `--space-*`), the single `<style>` block, `<html lang="en">`, viewport meta, `<title>`, one `<h1>`, `<header>/<main>/<section>/<footer>` skeleton.

- [x] **Step 1: Write the skeleton and run the gate to record the baseline**

Write the HTML head, `<style>` block with `@font-face` declarations for Instrument Serif and IBM Plex Mono using remote `fonts.gstatic.com` URLs (no `@import`, no stylesheet link), the OKLCH token table with hex aliases, the reset, the fluid `clamp()` `h1`, `--type-step: 1.25`, a width media query, and the reduced-motion guard. Include empty semantic section landmarks.

- [x] **Step 2: Verify structural invariants**

Run: `python -m tawatur verify saas_showcase.html --prompt "An extraordinary Awwwards-grade flagship SaaS landing page for AETHER-OS, an autonomous orbital and deep-tech infrastructure telemetry platform. Precision aerospace telemetry, brutalist clarity, quiet authority, zero fluff. Amber signal accent on deep carbon surfaces; editorial display type paired with technical monospace; asymmetric hero with live canvas telemetry, GSAP scroll storytelling, bento architecture, live pricing toggle, technical footer." --json`

Expected: no `slop-no-viewport-meta`, `a11y-no-lang`, `a11y-no-title`, `slop-no-reduced-motion`, `layout-no-media-query`, or `aesthetics-font_pairing` findings; `aesthetics.hierarchy_ratio >= 2.0`; `aesthetics.checks.modular_scale` true. Craft will still fail on custom graphic and kinetic motion — that is expected at this stage.

### Task 2: Hero with Three.js orbital viewport, fallback, and kinetic typography

**Files:**
- Modify: `saas_showcase.html` (hero markup, hero CSS, inline bootstrap script)

**Interfaces:**
- Consumes: tokens and landmarks from Task 1.
- Produces: `#orbit-viewport` with `.orbit-fallback` SVG, `#hero-readout`, inline `import('...three.module.js')` bootstrap with `new THREE.WebGLRenderer`, `requestAnimationFrame` loop, pointer parallax, `gsap.from(...)` hero reveal, `SplitText` line split, `new Lenis(...)` smooth scroll, and reduced-motion short-circuit.

- [x] **Step 1: Write the hero before adding motion**

Asymmetric grid ( unequal columns ), bracketed viewport with crosshair, live readout rows using real units (`ALT`, `VEL`, `LINK`, `PHASE`), two tactile CTAs with visible focus rings, and a `SIMULATED TELEMETRY` label. No gradient, no glow, no centred card.

- [x] **Step 2: Verify custom graphic is present but kinetic motion is still missing**

Run the Task 1 verification command.
Expected: `craft.checks.custom_graphic` true; `craft.checks.kinetic_motion` false.

- [x] **Step 3: Add Three.js dynamic import with Canvas 2D fallback and inline motion calls**

Use `import(/* webpackIgnore: true */ 'https://cdn.jsdelivr.net/npm/three@0.160.1/build/three.module.js')` inside `try/catch`; on failure call a local `startCanvasFallback()` that draws rings, sweep, and crosshair. Keep all `position: absolute` declarations inside one grouped CSS rule.

- [x] **Step 4: Verify craft becomes 4/4 except remaining sections**

Run the Task 1 verification command.
Expected: `craft.checks.kinetic_motion` true, `craft.checks.typographic_hierarchy` true, `craft.checks.no_generic_repetition` true, `craft.score` 1.0.

### Task 3: Architecture bento field and bespoke inline SVG diagrams

**Files:**
- Modify: `saas_showcase.html`

**Interfaces:**
- Consumes: `--space-*`, `--signal`, hero scroll context.
- Produces: `#architecture` with unequal grid areas and module classes named `module`, `bay`, `specimen`, `uplink` (never `card/panel/tile/feature/box`); inline `<svg>` diagrams with `stroke-dasharray` + `@keyframes trace`; pointer-reactive `--mx/--my` crosshair state; ScrollTrigger reveals.

- [x] **Step 1: Write the architecture section and verify no trio or absolute-layout finding**

Run the Task 1 verification command.
Expected: no `slop-card-trio`, no `slop-absolute-layout`, `craft.checks.no_generic_repetition` true.

- [x] **Step 2: Add SVG trace animations and verify aesthetics richness**

Run the Task 1 verification command.
Expected: `aesthetics.checks.sufficient_complexity` true and no `aesthetics-sterile` finding.

### Task 4: Capabilities ledger, live pricing toggle, closing panel, technical footer

**Files:**
- Modify: `saas_showcase.html`

**Interfaces:**
- Consumes: tokens, ScrollTrigger, reduced-motion guard.
- Produces: `#capabilities` ruled rows with real units; `#pricing` with `role="group"` monthly/annual toggle, `aria-pressed` state, and numeric tween on price elements; `#signal-close` single-action panel; `<footer>` with build metadata and boundaries.

- [x] **Step 1: Write sections and verify controls are named**

Run the Task 1 verification command.
Expected: no `a11y-unnamed-control`, no `a11y-anchor-no-href`, no `slop-generic-marketing-copy`, no `slop-card-trio`.

- [x] **Step 2: Add numeric transition and verify no `transition: all` or focus-ring regression**

Run the Task 1 verification command.
Expected: no `slop-transition-all`, no `a11y-no-focus-ring`, no `slop-important-spam`.

### Task 5: Burhani convergence to Grade Y and delivery proof

**Files:**
- Modify: `saas_showcase.html` only (fix real causes of findings)

**Interfaces:**
- Consumes: complete page from Tasks 1–4.

- [x] **Step 1: Run the exact gate and capture the full JSON**

Run the Task 1 verification command and save the output to `docs/superpowers/plans/2026-11-27-aether-os-verify.json`.

- [x] **Step 2: Fix every finding in the artifact**

For each failed invariant or finding, change the HTML/CSS/JS in `saas_showcase.html`. Never weaken a threshold, never edit `tawatur/`, never suppress a check, never substitute a different file.

- [x] **Step 3: Re-run until the exact target is reached**

Run the Task 1 verification command.
Expected: `grade: "Y"`, `is_catastrophic: false`, `slop_score: 0.0`, every gate `passed: true`, `failed_invariants: []`, exit code 0.

- [x] **Step 4: Report the proof**

State the command, exit code, grade, catastrophe flag, all three verdicts, and the aesthetics metrics in the final answer. Attach `saas_showcase.html` and the saved verification output.
