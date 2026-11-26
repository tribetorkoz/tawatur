# tawatur — build plan

Approved decisions (founder, 2026-11-26):
- Language: **Python** (3.10+)
- Verifier: **static core, zero runtime deps** + **optional Playwright** backend for real measurement
- Package name: `tawatur` (Arabic root of *Mutawātir*)

## Deliverables (spec-mandated)

| # | File | Contract |
|---|------|----------|
| 1 | `tawatur/lattice.py` | `Grade(BOT<QY<Z<Y)`, `compute_lfp_grade()`, `check_mutawatir()` |
| 2 | `tawatur/abstractor.py` | `EssenceAccidentDecomposer.decompose(prompt) -> (Essence, Accidents)` |
| 3 | `tawatur/qiyas_memory.py` | `IsnadMemoryStore`, `find_cross_domain_analogy(essence) -> DesignTokens \| None` (single-cause essence returns `None` by design) |
| 4 | `tawatur/verifier.py` | `BurhanVerifier.verify(ui_code, essence) -> VerifyResult(rho_lcb, is_catastrophic, grade)` |
| 5 | `tawatur/controller.py` | `MujtahidUIController.decide(state) -> Decision`, `compute_evoi()`, `safe_fallback()` |
| 6 | `tawatur/llm_adapter.py` | `BaseLLMAdapter` ABC + OpenAI / Anthropic / Scripted adapters |
| 7 | `tests/` | Slop design → `BOT` rejected; original design → `Y` approved |

## Support modules

- `tawatur/numerics/stats.py` — dependency-free Clopper–Pearson LCB (incomplete beta via Lentz continued fraction), Bonferroni alpha
- `tawatur/numerics/similarity.py` — weighted Jaccard + IDF for `Sim_cause`
- `tawatur/types.py` — `Stakes`, `Essence`, `Accidents`, `DesignTokens`, `Color`
- `tawatur/checks/` — `contrast.py` (WCAG 2.1), `css.py` (mini parser), `slop.py` (catalogue), `layout.py` (overflow), `a11y.py`, `browser.py` (optional)
- `tawatur/engine.py` — the actual middleware run loop
- `tawatur/cli.py` — `python -m tawatur --prompt "..."`
- `tawatur/data/isnad.json` — 12 non-web aesthetic references

## Ordered tasks

- [x] 1. Scaffold: pyproject, README, design doc
- [x] 2. `lattice.py` + numerics
- [x] 3. `types.py` + `llm_adapter.py`
- [x] 4. `abstractor.py`
- [x] 5. `qiyas_memory.py` + `isnad.json`
- [x] 6. `checks/*` + `verifier.py`
- [x] 7. `controller.py`
- [x] 8. `engine.py` + `cli.py`
- [x] 9. Tests (unit + the two integration proofs)
- [x] 10. Run full suite, report

## Non-goals for v1

- No web UI, no server, no DB
- No allowability-style verdicts outside the graded lattice
- No training on user data
- Browser backend never required for the core suite to pass
