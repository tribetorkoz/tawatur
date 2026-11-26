# 2026-11-26 — Design record: tawatur control layer

**Status:** accepted, implemented, tested.
**Decision:** build a code-level cognitive middleware layer above any base LLM, not a prompt wrapper.

---

## 1. Problem

An LLM can produce plausible UI code that is still a bad artifact. Asking the model, in the prompt, to avoid cliches does not create a guarantee: the same model that writes the code grades its own work.

The requirement was a layer that makes the rejection **deterministic and auditable**:

- the model proposes;
- code measures;
- a lattice supplies grades;
- a controller decides;
- the decision has a written ledger.

The founder's plain-language framing: *"The model is not trusted. It is used. The layer is trusted because you can read it."*

---

## 2. What was built

A Python package, `tawatur`, with a standard-library core and an optional Playwright backend.

```text
prompt
  -> EssenceAccidentDecomposer   facts vs disposable surface
  -> IsnadMemoryStore            non-web reference -> tokens
  -> TokenTemplateGenerator / LLMGenerator
  -> BurhanVerifier              grade + rho_lcb + Cat(a)
  -> MujahidUIController         select / explore / fallback / ask
  -> RunResult.report()          human-readable ledger
```

`BaseLLMAdapter` is the seam under the layer. OpenAI, Anthropic, and Scripted adapters are included. With no adapter, the deterministic renderer runs, so the entire control loop is testable offline.

---

## 3. The equation, in plain words

```text
a* = argmin J(a)                         if F is non-empty
   = argmax EVOI(e)                      if F is empty and EVOI* > 0
   = a_fb                                otherwise
```

`F` is not "whatever the model likes." A design enters `F` only if:

1. its grade is at least `g_min(stakes)`;
2. its `rho_lcb` clears `epsilon`;
3. it is either not catastrophic, or safe by construction (required at CRITICAL stakes).

`J(a)` trades cost against complexity loss. `EVOI(e)` buys a new design direction only when the expected gain is larger than its cost. If neither works, the layer emits the minimal safe page -- or asks a question when high stakes meet an under-specified request.

The controller never relaxes a constraint to fill `F`. That was a deliberate design decision: an empty feasible set is information, not an error.

---

## 4. Calibration decisions

### 4.1 Lattice

```text
BOT < QY < Z < Y
```

`BOT` is contradiction, `QY` is a mere claim, `Z` is supported, `Y` is verified. `compute_lfp_grade()` propagates grades by least fixed point; `check_mutawatir()` checks recursive soundness of a claim chain. The verifier's grade is authoritative. The controller does not invent a `QY` from a passing test.

### 4.2 Statistical bound

`rho_lcb` is a Clopper-Pearson lower bound with Bonferroni-corrected alpha, implemented by hand so the core has no dependencies. The incomplete beta function uses a Lentz continued fraction.

At `n=35`, the highest achievable LCB is about **0.918**. The first epsilon setting had HIGH at 0.92 and CRITICAL above that, which meant even a perfect design was inadmissible. Epsilon was recalibrated to:

| Stakes | epsilon |
|---|---:|
| LOW | 0.55 |
| MEDIUM | 0.70 |
| HIGH | 0.82 |
| CRITICAL | 0.90 |

`max_achievable_lcb()` and `assertions_needed()` now expose this. `VerifyResult.epsilon_reachable` reports an unreachable policy as **"policy error"** instead of silently rejecting every design.

### 4.3 Measured vs constructed

The verifier keeps two kinds of evidence visibly separate:

- **measured** -- a real browser ran the assertions (optional);
- **proven by construction** -- the CSS structure makes the assertion true by inspection.

Structural proof is accepted as `Y`. Without that decision the offline core would always fail a layout or contrast gate, and the layer would need a browser to make any judgement. The browser backend raises confidence; it is not a dependency for correctness.

### 4.4 Anti-slop threshold

`SLOP_CATASTROPHE_THRESHOLD = 0.75`. The canonical violet-gradient / Inter / centred-card / glass / three-column-grid stack crosses it without needing an LLM to explain why it is bad. Individual cliches have small weights; the aggregate crosses the line only when the familiar stack is present.

Fixes made during calibration, each with a regression test:

- numeric HTML entities (`&#128640;`) are decoded before slop regexes run;
- the reduced-motion guard requires `prefers-reduced-motion: reduce`, not merely the feature name;
- the structural layout proof requires a **width-based** media query, not `@media print`;
- the focus-ring check is rule-level and rejects `outline: none` unless the same rule supplies a replacement;
- `font-family: var(--x)` is not counted as a banned font family;
- `repeat(3,` grids and `!important >= 4` are counted as slop signals.

### 4.5 Qiyas memory

Twelve non-web aesthetic references are seeded in `tawatur/data/isnad.json`. Palettes keep the 0.60 / 0.30 / 0.10 dominant / supporting / accent ratio.

`find_cross_domain_analogy()` applies a 0.20 threshold. A one-cause essence yields `None`; two causes give roughly 0.35; three to four give 0.46-0.71. This is intentional: a single cause is not enough structure to derive a safe analogy. The engine uses `orthogonal_directions(threshold=0.0)` for exploration so it always has a direction to try, while the public analogy helper stays strict.

`Candidate.analogy_similarity` is the final tie-break after `J` and `rho_lcb`, never before safety.

---

## 5. Failure handling

- Empty `F` + positive EVOI -> explore up to `max_rounds`.
- Empty `F` + no affordable direction -> safe fallback.
- High/CRITICAL stakes + ambiguity >= 0.5 -> ask a question, not a guess.
- Credits, billing, and persistence are out of scope for this layer.

The fallback page is itself verified as `Y` and safe by construction. It is not an unchecked escape hatch.

---

## 6. Tests

**216 tests pass** with `python -m pytest`.

- `test_lattice.py`, `test_numerics.py` -- grades, fixed point, statistical bound.
- `test_abstractor.py`, `test_qiyas.py` -- essence/accident split, analogy thresholds.
- `test_verifier.py` -- central rejection/approval proof, including each calibration fix.
- `test_controller.py` -- feasibility, argmin J, EVOI, fallback, question gate.
- `test_integration.py` -- slop never selected; template design selected; full run and CLI.

`python -m tawatur --prompt "..."` verified with exit code 0 and `decision.kind = "select"`.

---

## 7. Deliberately not built

- No web UI, server, or database.
- No live accounting/payroll APIs, no write-back, no certification, no allowability verdict.
- No training on user prompts or generated code.
- No browser requirement for the core suite.
- No claim that the anti-slop catalogue is complete. It is named and editable precisely because it is not.
