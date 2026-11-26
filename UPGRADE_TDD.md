# TDD checklist: three production failure modes

- [x] FIX 1 RED: `beta_binomial_lower` small-sample tests + verifier interval-method tests.
- [x] FIX 2 RED: external CSS detection / browser promotion / Y→Z downgrade tests.
- [x] FIX 3 RED: essence-aware slop exemptions log info, do not trigger `Cat(a)`.
- [x] GREEN: minimal code in `stats.py`, `verifier.py`, `browser.py`, `slop.py`, `types.py`, `catalogue.py`.
- [x] REFACTOR: keep public API stable and canonical slop rejection intact.
- [x] Verify: `PYTHONPATH=. pytest -q` => 229 passed, 0 failed.
- [x] Verify: CLI smoke check exit 0.

## Independent review regressions

13 RED tests in `tests/test_review_regressions.py` covered one Critical, six
Important and four Minor findings. All were watched failing before the fixes.

- [x] Bayesian ceiling/inversion use the full posterior for non-unit Beta priors.
- [x] Browser-primary contrast now uses measured text pairs for `contrast-body`
  / `contrast-large` and for `metrics["worst_contrast"]`; a low rendered
  contrast is `bot` even when the static stylesheet is clean.
- [x] Computed styles (`color`, `backgroundColor`, `fontFamily`, `fontSize`,
  `backgroundImage`) are captured per viewport at 375px and 1280px.
- [x] Removed the always-true `measured:font-family:*` assertion.
- [x] Tailwind utility cliches (`from-violet-600`, `bg-gradient-to-r`,
  `min-h-screen flex items-center justify-center`, `shadow-xl`) are scored
  under the catalogue ids, so essence exemptions stay consistent.
- [x] Essence hue permissions are range-aware; domain tags permit shape, not
  palette. Green permission no longer excuses a violet gradient.
- [x] `allow_symmetry`, `allowed_hue_ranges`, `domain_tags` now reach the LLM
  schema, the LLM parse path and the heuristic path.
- [x] External CSS detection covers `rel=preload as=style`, `@import url(...)`
  and commented-out `<style>` tags.
- [x] `interval_method` is validated in `BurhanVerifier.__init__`.

- [x] Verify: 13/13 review regressions green.
- [x] Verify: `PYTHONPATH=. pytest -q` => 242 passed, 0 failed.
- [x] Verify: `pytest -o addopts='' -q` => 242 passed in 92.43s.
- [x] Verify: CLI smoke check exit 0.
