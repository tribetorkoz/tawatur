# SDD ledger — plan: docs/superpowers/plans/2026-11-27-computational-aesthetics.md

Setup: native execution selected by founder; TDD skill loaded before Task 1.
Setup: no git repository in the working directory, so the `sdd-workspace` script cannot derive a repo root. Ruling: use this plan-scoped scratch directory manually and leave commit/push to explicit approval — cost: no git isolation, but no destructive or external action.
Pre-flight: Task 1 produces `AestheticsAnalysis`/`analyse_aesthetics`; Task 2 consumes exactly those names — no conflict.
Pre-flight: Task 2 produces `VerifyResult.aesthetics`; Task 3 consumes exactly that field — no conflict.
Pre-flight: Task 4 produces `BrowserVerifier.capture_screenshot`; no later task consumes it — no conflict.
Pre-flight: Task 5 consumes all prior interfaces and the full suite — no conflict.
Task 1: complete (no git repo; tests: `pytest -q tests/test_aesthetics.py` → PASS 4/4; full suite `pytest -q` → PASS, exit 0)
Task 2: Ruling: responsive spacing overrides were being added to their base declarations, inflating fallback whitespace past the real rendered value — treat base/media alternatives as one representative declaration per selector+property — cost: slightly lower measured whitespace for responsive pages, which is correct.
Task 2: Ruling: the representative responsive spacing was the largest alternative and unused selectors still counted, which overstates a minimal document — take the smallest active alternative and ignore selectors absent from the DOM — cost: whitespace estimate is conservative on large viewports, which is safer than falsely calling a minimal page sterile.
Task 2: complete (`pytest -q tests/test_aesthetics.py` → PASS 7/7; full suite `pytest -q` → PASS, exit 0)
Task 3: complete (`pytest -q tests/test_cli_verify.py` → PASS 5/5; JSON now exposes all three verdicts)
Task 4: complete (`pytest -q tests/test_browser_screenshot.py` → PASS 2/2; full suite `pytest -q` → PASS, exit 0; no VLM/network call added)
Task 5: Ruling: version bump required updating `tests/test_release_hardening.py` and `tawatur.__version__` too; RED observed at `0.2.0`, GREEN after both fields became `0.3.0` — cost: none; docs now name the third gate.
Task 5: `python -m pytest -q` → PASS 283/283, exit 0.
Task 5: exact CLI proof → exit 0, grade `Y`, `is_catastrophic: false`, safety/craft/aesthetics all `true`, `35/35`, M=1.0, C=1.0, hierarchy=5.4.
Review: fresh code-reviewer reported one Critical (compound selectors unresolved + default 2.0 hierarchy), three Important (media-only spacing, calc(), weak CDN/commented-motion test), and six Minor findings. Ruling: fix the Critical and three Important findings with failing tests; also fix the low-cost Minor contracts (constants pin, CLI findings, doc wording, screenshot timeout, Z exit wording). No scope expansion into changing the existing Z exit-code contract.
Review reproduction: real h1/body=1.33 reported as 2.0 and graded Y; media-only padding raised whitespace 0.0→0.1385; `calc(1rem * 1.333)` resolved to 16px; real motion with guard scored kinetic=1 but sterile/CDN both scored 0 at C=0.0, so existing test was vacuous.

Review fixes:
- Critical: selector matching now tokenizes compound tag/class/id selectors; absent or unresolved `h1` yields hierarchy `0` instead of a synthetic `2.0`. RED first (`FFF` on compound/id/subthreshold tests), GREEN after the fix. The subthreshold fixture uses an explicit `1.5rem` heading so the real ratio is unambiguously below `2.0`; `Grade.Z` is asserted.
- Important: media-only declarations now get an implicit zero base alternative, and zero/invalid base declarations contribute an empty spacing option rather than a `0px` ladder member. This prevents desktop-only padding from inflating whitespace without penalising rhythm. RED `0.138528` → GREEN `0.0`.
- Important: whitelisted `calc()` evaluator supports `+`, `-`, `* number`, `/ number`, parentheses, and `var()` resolution; viewport-relative units remain unsupported deterministically. RED `16.0` → GREEN `21.328`/`24.0`.
- Important: weak motion test replaced with direct `_kinetic_score()`/`_accent_score()` assertions and a near-floor fixture whose `C` is `0.45` with real motion and `0.20` without it. External `<script src>` tags are excluded from active motion detection, so a CDN URL with a reduced-motion guard no longer scores as kinetic.
- Additional root cause found while reproducing the weak test: `_accent_score()` unpacked `colorsys.rgb_to_hls()` as `(lightness, saturation, _)` instead of `(_, lightness, saturation)`. Fixed; the rich proof still passes with `C=1.0`.
- Minor: constants pinned at `0.8/3.0/0.35/2.0/0.08/0.55`; CLI JSON exposes `aesthetics.findings` including the exact sterile string; design doc matches per-check finding IDs and screenshot timeout; README confidence wording corrected; screenshot hook passes `timeout_ms`; Z exit code documented as "graded, not catastrophic"; all 25 plan step boxes marked complete.

Final verification: `python -m pytest -q` → PASS 290/290, exit 0. Exact CLI proof → exit 0, grade `Y`, `is_catastrophic: false`, safety/craft/aesthetics all `true`, `35/35`, M=1.0, C=1.0, hierarchy=5.4, `aesthetics.findings=[]`. No commit, push, network call, or VLM invocation.
