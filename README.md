# tawatur

> **باختصار:** طبقة تحكّم فوق أي LLM. النموذج يقترح تصميم، لكن الكود هو الذي يقرّر هل يُسلَّم أم لا. لا يوجد "trusted model" هنا: النموذج مصدر اقتراحات فقط.

`tawatur` is a deterministic-probabilistic **cognitive middleware layer** for UI code. It sits above any base LLM and governs its output through the Al-Mujtahid mathematical control equation.

It is **not** a prompt wrapper. No system message is asked to "please avoid bad design." The judgement happens in code: a lattice grade, a statistical safety bound, an anti-slop catalogue, an evidence store, an objective function, a fallback gate, a **craft** gate (v0.2.0), and (since **v0.3.0**) a separate **computational-aesthetics** gate. `Y` requires Safety, Craft, and Aesthetics to pass.

The two claims it exists to prove:

1. The canonical AI-slop artifact (violet gradient + Inter + centred glass card + three-card grid) is graded `BOT`, marked catastrophic, and **never selected**.
2. A design derived from a non-web reference, rendered from its tokens, and carrying real craft signals is graded `Y`, **selected**, and still verifies when produced by the full run and the CLI.

---

## Install

Python 3.10+. The core is standard-library only.

```bash
pip install -e .
```

Optional real-browser measurement (never required for the tests):

```bash
pip install -e ".[browser]"
playwright install chromium
```

No API key is needed. Offline runs use the deterministic renderer.

---

## Quick start

```bash
python -m tawatur --prompt "a calm dashboard for on-call engineers"
python -m tawatur --prompt "a calm dashboard for on-call engineers" --json
python -m tawatur --prompt "..." --out report.md --save-code delivered.html
```

Or from Python:

```python
from tawatur.engine import TawaturEngine

result = TawaturEngine().run("a calm dashboard for on-call engineers")
print(result.decision.kind)          # select
print(result.delivered.grade.symbol) # Y
print(result.report())
```

`result.report()` prints the whole chain: essence, named accidents, qiyas reference, candidate table, decision ledger, and fixed-point claim grades.

---

## The pipeline

```text
prompt
  -> decompose     essence | accidents        (abstractor.py)
  -> qiyas         non-web reference -> tokens (qiyas_memory.py)
  -> generate      one artifact per direction  (generator.py)
  -> verify        safety + craft + aesthetics, rho_lcb, Cat(a) (verifier.py)
  -> decide        select | explore | fallback | ask (controller.py)
  -> report        human-readable ledger       (engine.py / cli.py)
```

The base LLM is pluggable through `BaseLLMAdapter`. `ScriptedAdapter`, `OpenAIAdapter`, and `AnthropicAdapter` ship in `llm_adapter.py`. If no adapter is available, the engine silently falls back to `TokenTemplateGenerator`, so the control layer can be tested without a network.

---

## The control equation

```text
a* = argmin J(a)                         if F is non-empty
   = argmax EVOI(e)                      if F is empty and EVOI* > 0
   = a_fb                                otherwise
```

- `F` = designs whose grade clears the stakes floor, whose safety lower bound clears `epsilon`, and which are either not catastrophic or safe by construction.
- `J(a)` = `cost / budget + gamma * complexity_loss(a)`.
- `EVOI(e)` = `p_feasible * expected_utility - cost(e)`.
- `a_fb` = the minimal safe page, or a clarifying question when stakes are high and the request is under-specified.

The controller **never relaxes a constraint** to make `F` non-empty. An empty `F` is information: buy a new direction or ask a question.

### Grades

```text
BOT < QY < Z < Y
```

`Y` is the only deliverable grade. `compute_lfp_grade()` evaluates claims by least fixed point; `check_mutawatir()` checks whether a claim chain is recursively sound. The verifier reports three independent verdicts:

- `result.safety` — contrast, layout, semantics, tap targets, catastrophe, and runtime proof when CSS is external.
- `result.craft` — custom graphic, kinetic motion, typographic hierarchy, and zero generic repetition.
- `result.aesthetics` — Birkhoff `M = O / C`, visual richness, whitespace balance, and typographic hierarchy.

A safe but generic artifact gets `Z`, not `Y`; so does a safe but visually sterile one. External CSS browser proof repairs Safety only; it never repairs Craft or Aesthetics. Any of the three gate failures downgrades `Y` to `Z`; safety catastrophes still reach `BOT`.

### Safety bound

`rho_lcb` is a Bayesian beta lower bound by default; high-stakes policies force a Clopper-Pearson lower bound with Bonferroni-corrected alpha. Both are computed in pure Python (`numerics/stats.py`). The verifier distinguishes:

- **measured** assertions (optional Playwright backend), and
- **proven-by-construction** assertions (structural CSS proof).

Structural proof counts as `Y`, which is why the offline core still works.

`epsilon` is stakes-dependent: LOW 0.55, MEDIUM 0.70, HIGH 0.82, CRITICAL 0.90. At `n=35`, the maximum achievable LCB is 0.918, so an unreachable policy is reported as a **configuration error**, not blamed on the design—even if the artifact was also downgraded for craft.

### System 2 Deep Craft

A page can be mathematically safe and still be generic. `analyse_craft()` requires all four of:

1. **Custom graphic** — inline SVG, interactive Canvas, or generated geometry.
2. **Kinetic motion** — meaningful motion with a `prefers-reduced-motion` guard.
3. **Typographic hierarchy** — a modular scale plus a dramatic `clamp()` display size.
4. **Zero generic repetition** — no `Lorem ipsum`, card trio, or repeated filler classes.

The 2026 stack (GSAP 3.13+ with `ScrollTrigger`/`SplitText`/`MorphSVG`/`DrawSVG`, Lenis, Anime.js, Culori or `oklch()`, Three.js/WebGL or Canvas, CSS Grid/Subgrid) is recognized by `detect_craft_libraries()` but never credited on its own. Asymmetric architecture, overlapping editorial layers, deliberate negative space, and domain-real content are expected in the delivered artifact.

### Computational aesthetics (v0.3.0)

A page can be safe and crafted yet still be a sterile form. `analyse_aesthetics()` measures composition from HTML/CSS alone:

```text
M = O / max(C, 0.05)      accepted 0.8 <= M <= 3.0
C >= 0.35
h1 / body >= 2.0
0.08 <= whitespace_ratio <= 0.55
```

`O` rewards alignment and a modular spacing/type scale; `C` requires semantic regions, a custom SVG/Canvas mark, a restrained accent palette, and real motion with a reduced-motion guard. A page with almost no `C` fails even when `M` is high, with the exact finding:

```text
Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)
```

Aesthetics stays separate from Safety and Craft: it never creates a catastrophe and never changes a `BOT`. Browser measurements may refine type evidence; they are not required. `BrowserVerifier.capture_screenshot(html_code, out_path)` writes a full-page screenshot for an **external** visual judge. The package makes no VLM call, sends no image anywhere, and does not let a model alter a grade.

### Novelty memory

Each reference carries a `VisualFingerprint` on three axes: **movement**, **color temperature**, and **font pairing**. Passing a `NoveltyState` to `find_cross_domain_analogy()` or `orthogonal_directions()` prevents any axis from repeating consecutively. The built-in `isnad.json` holds 12 radically different directions, including Swiss Bauhaus, Cybernetic HUD / Dark Telemetry, Editorial Brutalism, Tactile Braun Hardware, Japanese Wabi-Sabi Paper, Kinetic Glassmorphism, Art Deco Geometric, and Organic Biomorphic.

---

## Deliverable contracts

| Module | Contract |
|---|---|
| `tawatur/lattice.py` | `Grade`, `compute_lfp_grade()`, `check_mutawatir()` |
| `tawatur/abstractor.py` | `EssenceAccidentDecomposer.decompose(prompt) -> (Essence, Accidents)` |
| `tawatur/qiyas_memory.py` | `IsnadMemoryStore`, `VisualFingerprint`, `NoveltyState`, novelty-aware `find_cross_domain_analogy(essence, novelty_state=...)` |
| `tawatur/checks/slop.py` | `analyse_craft(source)`, `detect_craft_libraries(source)`, `CRAFT_CHECKS` |
| `tawatur/checks/aesthetics.py` | `analyse_aesthetics(html_code, browser_measurements=None) -> AestheticsAnalysis` |
| `tawatur/verifier.py` | `BurhanVerifier.verify(ui_code, essence) -> VerifyResult(safety, craft, aesthetics, rho_lcb, is_catastrophic, grade)` |
| `tawatur/controller.py` | `MujtahidUIController.decide(state) -> Decision`, `compute_evoi()`, `safe_fallback()` |
| `tawatur/llm_adapter.py` | `BaseLLMAdapter` ABC + Scripted / OpenAI / Anthropic adapters |
| `tawatur/engine.py` | `TawaturEngine.run()` and `.evaluate()` |
| `tawatur/cli.py` | `python -m tawatur --prompt "..."` |

`VerifyResult` is still iterable as `rho_lcb, is_catastrophic, grade = verifier.verify(...)`, and now also exposes `.safety`, `.craft`, `.aesthetics`, their `passed` flags, and `craft.missing`. The CLI `--json` output includes all three verdict objects, including `aesthetics.m`, `order`, `complexity`, `whitespace_ratio`, `hierarchy_ratio`, and `checks`.

---

## Tests

```bash
python -m pytest
```

Current result: **290 passed**. The suite includes the two integration proofs in `tests/test_integration.py`, the v2 gates in `tests/test_deep_craft.py` / `tests/test_novelty.py`, the aesthetics gates in `tests/test_aesthetics.py` / `tests/test_browser_screenshot.py`, the CLI contract in `tests/test_cli_verify.py`, and the release-hardening checks in `tests/test_release_hardening.py`:

- `test_slop_artifact_is_bot_and_catastrophic`
- `test_engine_never_selects_slop_even_when_it_is_free`
- `test_full_run_selects_a_verified_candidate_and_reports_it`
- `test_cli_json_reports_the_selected_decision`

Run a single file with `python -m pytest tests/test_verifier.py`.

---

## Boundaries

- No live ERP/accounting integrations, no write-back, no certification, no allowability verdict. This layer governs *UI code quality*, not accounting or legal conclusions.
- The anti-slop catalogue is a named, editable list (`catalogue.py`), not a claim about every possible bad design.
- A single-cause essence returns `None` from `find_cross_domain_analogy()` by design: there is not enough cause structure to derive an analogy safely. Use three or more causes for a positive match.
- Customer prompts and generated code are not used to train any model.
- The screenshot hook is local-only: no VLM call, upload, or external network request happens inside `tawatur`.

See `docs/2026-11-26-tawatur-design.md` for the reasoning behind the constants and gates.
