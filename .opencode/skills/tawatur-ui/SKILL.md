---
name: tawatur-ui
description: Use when creating, editing, reviewing, or generating any HTML, CSS, frontend component, landing page, dashboard, or UI artifact — including tiny tweaks, color changes, bug fixes, and previews. Must run System 2 Deep Craft, the computational-aesthetics gate, and verify before presenting any UI result.
---

# Tawatur UI Governance — System 2 Deep Craft + Aesthetics

## Overview

`tawatur` is the cognitive UI quality layer. It separates what a UI *is for*
(Essence) from how it happens to look (Accidents), pulls design causes from
non-web disciplines (qiyas), and refuses to call an artifact good without a
graded proof. Since **v0.3.0** there are **three independent judgements**:

- **Safety** — can this artifact be trusted? Contrast, layout, semantics,
  tap targets, catastrophe checks, and runtime proof when CSS is external.
- **Craft** — was this artifact deliberately *made*? Custom geometry, kinetic
  motion, typographic hierarchy, and zero generic repetition.
- **Aesthetics** — is it visually *composed*? Birkhoff `M = O / C`, visual
  richness, whitespace balance, and typographic hierarchy.

`Grade.Y` is awarded only when **all three** pass. A safe but generic or
visually sterile page earns `Z`; an unsafe page still earns `⊥` or `BOT`. The
package is installed editable; the CLI is `python -m tawatur`.

**This skill is mandatory.** For every UI/Frontend/HTML/CSS task, invoke it
before touching code and do not present a final result until Step E passes.

## Scope — what counts as a UI task

Any of: writing or editing `.html`, `.css`, `.tsx`, `.jsx`, `.vue`, `.swiftui`,
or templates; generating a page, component, email, slide, dashboard, or preview;
changing a color, font, spacing, breakpoint, or animation; fixing a layout bug;
reviewing UI code. "It is only a small change" is not an exemption — small
changes are exactly where slop sneaks in.

## Mandatory pipeline — A → B → C → D → E

### Step A — Decompose the request into Essence and Accidents

Use `tawatur.abstractor.EssenceAccidentDecomposer`, never your own guess:

```bash
python -c "from tawatur.abstractor import EssenceAccidentDecomposer as D; d=D().decompose('THE USER REQUEST'); print(d.essence.statement); print(sorted(d.essence.illah.attributes)); print(sorted(d.accidents.pattern_ids))"
```

- `Essence` = stakes, cause vocabulary (`Illah`), audience, functional constraints.
- `Accidents` = the ban list. Treat it as binding, not advisory.
- The layer, not the model, decides stakes. Do not override them.

### Step B — Derive a *novel* non-web direction

Use `tawatur.qiyas_memory.find_cross_domain_analogy` with a `NoveltyState` so
the new artifact cannot repeat the immediately previous direction:

```bash
python -c "
from tawatur.engine import TawaturEngine
from tawatur.qiyas_memory import VisualFingerprint
engine = TawaturEngine()  # keep this object for the whole session
e = engine.decomposer.decompose('THE USER REQUEST').essence
q = engine.store.find_cross_domain_analogy(e, novelty_state=engine.novelty)
print(q.reference_name if q else 'no analogy')
print(q.tokens.to_dict() if q else {})
if q: engine.novelty.record(VisualFingerprint.from_reference(q))
"
```

`engine.novelty` is the `TawaturEngine().novelty` state: construct the engine
**once** and reuse that object across tasks. Running a fresh `python -c`
process for every UI task resets the state and defeats the novelty rule — put
the helper in a module and import the same engine instead.

A `VisualFingerprint` has three axes: **movement**, **color temperature**, and
**font pairing**. Qiyas must not pick the same value on *any* axis twice in a
row. When several candidate directions are generated,
`orthogonal_directions(..., novelty_state=engine.novelty)` also keeps them
mutually distinct. Always record the chosen direction before rendering.

Use the returned tokens (palette, type, spacing, rhythm) as the design source.
If no analogy clears the threshold, say so and rely on the Essence — do not
invent a "vibe" to fill the gap. Domain tags permit shape, not palette. The
store includes radically different movements such as **Swiss Bauhaus**,
**Cybernetic HUD / Dark Telemetry**, **Editorial Brutalism**, **Tactile Braun
Hardware**, **Japanese Wabi-Sabi Paper**, **Kinetic Glassmorphism**, **Art Deco
Geometric**, and **Organic Biomorphic**. Borrow the *cause*, never the costume.

### Step C — Generate with System 2 Deep Craft

Write the final artifact to a real file. System 1 output — the first fluent
layout that comes to mind — is rejected. Before writing code, answer: what
structure is asymmetric, what is the deliberate overlap, where is the negative
space, what is the custom mark, and what moves when the user scrolls or focuses?

The delivered artifact must satisfy all four craft checks:

1. **Custom graphic** — inline `<svg>`, interactive `<canvas>`, or generated
   geometry that belongs to this page. No stock icons, no emoji tiles, no
   decorative blob copied from a template.
2. **Kinetic motion** — bounded `animation`/`transition` or a motion library,
   with a `prefers-reduced-motion: reduce` guard. Motion carries meaning
   (reveal, trace, state change), never confetti.
3. **Typographic hierarchy** — a modular scale (`--type-step: 1.25` or
   `1.333`, `1.414`/`1.5` also recognized) **and** a dramatic `clamp()` display
   size. A single flat font size is not hierarchy.
4. **Zero generic repetition** — no `Lorem ipsum`, no card trio, no repeated
   `card`/`feature`/`tile`/`panel`/`box` classes used as filler.

Also require:

- **Asymmetric architecture** — CSS Grid with unequal columns, editorial
  offsets, or subgrid; not a centred three-card row.
- **Overlapping editorial layers** — type, rule, mark, and data occupy
  different depths without obscuring meaning.
- **Deliberate negative space** — empty area is a component, not leftover.
- **Rich domain realism** — real field labels, real units, real records, real
  edge cases. Placeholder fluff is a craft failure even when it passes a11y.
- **2026 craft stack, when useful** — GSAP v3.13+ with `ScrollTrigger`,
  `SplitText`, `MorphSVGPlugin`, `DrawSVGPlugin`; Lenis smooth scrolling;
  Anime.js; Culori or native `oklch()`; Three.js/WebGL or interactive Canvas;
  fluid `clamp()` type; asymmetric CSS Grid/Subgrid. These are recognized
  cleanly by `detect_craft_libraries()`. They are **tools, not proof**: a CDN
  script alone never satisfies the four checks above.
- **Computational aesthetics** — `analyse_aesthetics()` requires
  `0.8 <= M <= 3.0`, `C >= 0.35`, `h1 / body >= 2.0`, and
  `0.08 <= whitespace_ratio <= 0.55`. A tidy but empty form fails on low `C`
  with the exact finding: `Safe but visually sterile: increase visual richness
  (SVG/Canvas/kinetic hierarchy)`. A high `M` does not excuse a small `C`.
- External CSS needs a runtime browser measurement for Safety. Browser proof
  fixes Safety only; it does **not** excuse missing Craft or Aesthetics.

Avoid every AI-slop pattern, notably:

- cliché violet/purple gradients or gradient text (`background-clip: text`);
- generic Inter-only card grids and glassmorphism pill cards;
- `backdrop-filter` blur, `border-radius: 9999px`, heavy box shadows;
- emoji feature tiles, `Lorem ipsum`, "Empower/Seamless/Cutting-edge" copy;
- `transition: all`, `outline: none`, `min-height: 100vh` centering.

Honor the Essence's stakes and the Accidents ban list. Accessibility is not
optional: semantic markup, labels, focus states, visible keyboard focus, and
contrast. A result that looks good but fails verification is not done.

### Step D — Verify the delivered file

Run the real CLI against **the exact file you will hand to the user**:

```bash
python -m tawatur verify <file.html> --prompt "<the user's original request>" --json
```

Without `--json` the human-readable summary prints all three verdicts. Exit codes:
`0` = graded and not catastrophic (`Y` is approved; `Z` still needs a human
decision), `2` = rejected (`⊥` or catastrophic), `1` = file/verification error.

`BurhanVerifier.verify()` with the same `Essence`/`Accidents` is an acceptable
equivalent only when no file exists; even then, write the code to a file and
run the CLI so the claim is reproducible.

Inspect these JSON fields, not just `grade`:

- `safety.passed`, `safety.hard_failures`, `safety.reasons`
- `craft.passed`, `craft.checks`, `craft.missing`, `craft.score`, `craft.libraries`
- `aesthetics.passed`, `aesthetics.checks`, `aesthetics.m`, `aesthetics.order`,
  `aesthetics.complexity`, `aesthetics.whitespace_ratio`,
  `aesthetics.hierarchy_ratio`, `aesthetics.findings` (includes the exact
  sterile finding when `C < 0.35`)
- `is_catastrophic`, `failed_invariants`, `notes` (external-CSS/browser notes)

### Step E — Fix and re-verify until clean

If `is_catastrophic == True` or `grade == ⊥` (or the CLI exits `2`):

1. Read every `failed_invariant` from the JSON output.
2. Fix the actual cause in the file — never weaken the threshold, never
   suppress the check, never swap in a different artifact.
3. Re-run Step D on the same path.
4. Repeat until `grade` is `Y` **and** `is_catastrophic == False`.

If `safety.passed` is true but `craft.passed` or `aesthetics.passed` is false,
the grade becomes `Z`. That is a useful diagnostic, **not** an approved
delivery: add the missing craft or composition signal and re-verify. `Y`
requires all three gates. External CSS browser proof may repair Safety; it
never repairs Craft or Aesthetics.

`BrowserVerifier.capture_screenshot(html_code, out_path)` can produce a local
screenshot for an external visual judge. The package makes no VLM call, sends
no image anywhere, and never lets a model change the grade.

## Delivery rule

Never finish a UI task without stating the verification result in the final
answer: command run, exit code, grade, catastrophic flag, and all three
verdicts. If the gate never reached `Y`, say the artifact is NOT approved — do
not imply success.

## Rationalizations to reject

- "It is a one-line CSS tweak" → still run A–E.
- "I will verify after the user replies" → verification is before delivery.
- "The grade is probably Z" → only the CLI output counts, and `Z` is not `Y`.
- "I relaxed the threshold to make it pass" → forbidden; fix the artifact.
- "The SVG stroke is a graphic, so contrast does not matter" → it still needs
  3:1 non-text contrast; only the 4.5:1 *text* floor is excluded.
- "I verified an earlier version" → verify the exact delivered file.
- "I added GSAP from a CDN, craft is done" → libraries are recognized, not
  credited; the four craft checks must still pass.
- "The page is safe and has an SVG, so it is done" → aesthetics still requires
  enough `C`, balanced whitespace, and a readable type hierarchy.
- "A high `M` proves it is beautiful" → a high `M` can mean `C` is nearly zero;
  the `C >= 0.35` floor is mandatory.
- "I sent the screenshot to a VLM and it liked it" → VLM judging is external;
  it does not change the deterministic grade inside `tawatur`.
- "This is a React/Mobile/email component, the CLI only reads HTML" → render or
  export it to HTML and verify that output.

## Reference

- Decomposer: `tawatur.abstractor.EssenceAccidentDecomposer`
- Novelty: `tawatur.qiyas_memory.VisualFingerprint`, `NoveltyState`
- Analogy: `tawatur.qiyas_memory.load_default_store().find_cross_domain_analogy`
- Craft: `tawatur.checks.slop.analyse_craft`, `detect_craft_libraries`
- Aesthetics: `tawatur.checks.aesthetics.analyse_aesthetics`
- Screenshots: `tawatur.checks.browser.BrowserVerifier.capture_screenshot`
- Verifier: `tawatur.verifier.BurhanVerifier.verify()`
- Grades: `Y` (safety, craft, **and** aesthetics proven), `Z` (safe but a gate
  failed), `Qy` (analogical), `⊥` (unverified), `BOT` (catastrophe)
