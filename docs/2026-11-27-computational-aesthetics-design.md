# 2026-11-27 — Design record: computational aesthetics gate

**Status:** approved and implemented in v0.3.0.
**Approach:** static-first deterministic measurement; browser data may refine but is never required; VLM stays an external hook.

---

## 1. Decision

`tawatur` currently answers two separate questions:

- **Safety** — can the artifact be trusted?
- **Craft** — was it deliberately made?

This change adds a third, equally separate judgement:

- **Aesthetics** — is the artifact visually *composed*: ordered, rich, balanced, and hierarchically legible?

`Grade.Y` requires all three. A safe but visually sterile page stays `Grade.Z` and emits the exact finding:

```text
Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)
```

This is not a claim that software can taste. It is a deterministic lower bar: enough order to read as deliberate, enough complexity to avoid a blank form, enough whitespace to avoid a wall of text, and enough type contrast to navigate.

---

## 2. Public contract

```python
from tawatur.checks.aesthetics import analyse_aesthetics, AestheticsAnalysis

analysis = analyse_aesthetics(html_code, browser_measurements=None)
```

`AestheticsAnalysis` exposes:

| Field | Meaning |
|---|---|
| `order` | `O`, normalized 0–1 |
| `complexity` | `C`, normalized 0–1 |
| `m` | Birkhoff measure, `M = O / max(C, 0.05)` |
| `whitespace_ratio` | static spacing proxy, 0–1 |
| `hierarchy_ratio` | representative `h1` size / representative `body` size |
| `checks` | named booleans for every gate condition |
| `findings` | `FindingSet`; sterile pages carry the exact mandated detail |
| `passed` | all required aesthetics checks hold |

The verifier adds `AestheticsVerdict` beside `SafetyVerdict` and `CraftVerdict`. `VerifyResult.aesthetics` and `VerifyResult.summary()` report it; `python -m tawatur verify --json` adds an `aesthetics` object.

---

## 3. Metric definitions

### 3.1 Birkhoff measure

```text
M = O / max(C, 0.05)
```

Accepted range: `0.8 <= M <= 3.0`.

A very high `M` is *not* a triumph: it usually means `C` is tiny. That is why a complexity floor is mandatory:

```text
C >= 0.35
```

### 3.2 Order, `O`

`O` is the mean of three deterministic sub-scores:

1. **Alignment consistency** — fraction of non-zero `padding`, `margin`, and `gap` values that land on a canonical spacing ladder expressed in rem:
   `{0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4, 5, 6, 8}`.
2. **Modular scale adherence** — ratio deviations for `h1/body` and, when present, `h2/body` (or the nearest intermediate text size) against integer powers of the declared `--type-step`, accepting `1.25`, `1.333`, `1.5`, `1.618`, and `2.0` when no custom step is declared. Tolerance: 10% of the target ratio.
3. **Spacing rhythm** — ladder hit rate, damped when more than eight distinct spacing values are used.

```text
O = 0.35 * alignment + 0.35 * modular_scale + 0.30 * rhythm
```

### 3.3 Complexity, `C`

```text
C = 0.30 * semantic_regions
  + 0.25 * custom_graphic
  + 0.20 * accent_palette
  + 0.25 * kinetic_hierarchy
```

- **semantic_regions**: capped count of `header`, `main`, `section`, `article`, `aside`, `nav`, `footer`, `ul`, `ol`, `svg`, and `canvas` (three regions score full marks).
- **custom_graphic**: inline `<svg>` or `<canvas>` only; external images and CDN scripts do not count.
- **accent_palette**: one to four distinct non-neutral CSS colours; more than four scores half.
- **kinetic_hierarchy**: real `animation`/`transition` usage plus a live `prefers-reduced-motion: reduce` guard. The existing craft helpers are reused, so a commented-out guard or a CDN-only GSAP tag cannot inflate `C`.

A flat page with one heading, a paragraph, and no graphic, accent, or motion scores `C ≈ 0` and is rejected even if its spacing is tidy.

### 3.4 Visual balance and whitespace

```text
spacing_px = sum(min(spacing_value_px, 96) for non-zero padding/margin/gap)
whitespace_ratio = spacing_px / (spacing_px + 2 * visible_text_chars)
```

Two checks:

- **not_cramped**: `whitespace_ratio >= 0.08` and no visible text block exceeds 600 characters.
- **not_empty**: `whitespace_ratio <= 0.55` and at least 80 visible text characters.

This rejects both a dense text wall (tiny ratio) and a huge empty box (ratio near 1).

### 3.5 Typographic hierarchy and anti-monotony

- `hierarchy_ratio = h1_px / body_px >= 2.0`.
- Representative size is the largest declared size for the matching tag/class/id selector; `clamp()` uses its largest bounded length and whitelisted `calc()` expressions (`+`, `-`, `* number`, `/ number`, `var()`) are evaluated. Default body size is 16px. An absent or unresolved `h1` yields ratio `0` and fails the check.
- **font_pairing**: at least two distinct `font-family` stacks across heading/body rules.
- **modular_scale**: the scale check defined in §3.2 must pass.

When `browser_measurements` is supplied, computed font sizes and families from `viewport_styles` may refine hierarchy and pairing. They never become a dependency: with no browser, the static result stands.

---

## 4. Verifier integration

1. Parse `sheet` and `elements` once, as today; pass them to `analyse_aesthetics` with optional measurements.
2. Build `AestheticsVerdict.from_analysis(analysis)`.
3. Do **not** merge aesthetics into the safety `Invariant` list. Safety and aesthetics stay visibly separate; a sterile page must not be reported as unsafe.
4. Add findings with severity `fail` (never `catastrophe`, so `Grade.BOT` is untouched):
   - complexity below floor → `aesthetics-sterile` with detail exactly the mandated sterile string;
   - each other failed check → one `aesthetics-<check>` finding, exposed in CLI JSON as `aesthetics.findings`.
5. Grade logic:

```text
Y iff grade_from_proofs == Y
     and safety.passed
     and craft.passed
     and aesthetics.passed
else Z
```

6. Add metrics: `aesthetic_m`, `aesthetic_order`, `aesthetic_complexity`, `aesthetic_whitespace_ratio`, `aesthetic_hierarchy_ratio`.
7. Bump package version to `0.3.0` and document the third gate in `README.md` and `.opencode/skills/tawatur-ui/SKILL.md`.

---

## 5. Optional VLM hook

`BrowserVerifier.capture_screenshot(html_code, out_path)`:

- raises `BrowserUnavailable` when Playwright is absent, matching `measure()`;
- creates the parent directory when needed;
- uses `page.set_content(html_code, wait_until="load", timeout=self.timeout_ms)` and the same timeout for `page.screenshot()`;
- writes a full-page screenshot to `out_path` and returns the path.

`tawatur` does **not** call a VLM, send screenshots anywhere, or let a model alter a grade. The hook exists so an operator can add an external originality/anti-slop judge without inventing a second browser path.

---

## 6. Tests

New `tests/test_aesthetics.py`:

1. A safe, flat, sterile HTML document is downgraded to `Grade.Z`, `aesthetics.passed is False`, and its findings contain the exact mandated string.
2. A rich, balanced, well-proportioned document (semantic regions, inline SVG, one accent, real motion with reduced-motion guard, `h1/body >= 2`, modular `h2` step, two font stacks) earns `Grade.Y`.

Additional coverage:

- generated template and minimal fallback still earn `Y`;
- CDN-only libraries and commented motion guards do not raise `C`;
- cramped and empty documents fail the balance checks;
- CLI `--json` exposes the `aesthetics` object;
- screenshot hook degrades to `BrowserUnavailable` without Playwright.

Definition of done: `PYTHONPATH=. pytest -q` passes 100%, then the exact CLI proof reports grade `Y`, `is_catastrophic: false`, all three verdicts `true`, and exit code 0.

---

## 7. Non-goals and risks

- No network calls, API keys, or model calls in the core gate.
- No rendered geometry requirement; static density is an explicit proxy, documented as such.
- No claim that Birkhoff's ratio is a theory of taste. It is an auditable anti-sterility filter.
- No lowering of safety or craft standards to accommodate the new gate. If existing generated artifacts fail calibration, the generator/fallback hierarchy is corrected rather than the threshold being relaxed.
- Playwright remains optional; VLM judging remains outside the package.

---

## 8. Files expected to change

- `tawatur/checks/aesthetics.py` — new analyser and data model.
- `tawatur/verifier.py` — third verdict, findings, metrics, grade rule, summary.
- `tawatur/cli.py` — JSON surface.
- `tawatur/checks/browser.py` — screenshot hook.
- `tawatur/generator.py`, `tawatur/fallback.py` — only if calibration shows their type hierarchy needs correction.
- `tests/test_aesthetics.py`, `tests/test_cli_verify.py`, `tests/test_deep_craft.py` — tests.
- `README.md`, `.opencode/skills/tawatur-ui/SKILL.md`, `pyproject.toml` — documentation and version.
