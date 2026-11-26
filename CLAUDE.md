# CLAUDE.md — repo brief for coding agents

## What this is

`tawatur` is a deterministic-probabilistic middleware layer above any base LLM. The model proposes UI code; code grades, verifies, and decides. It is not a prompt wrapper.

## Commands

```bash
pip install -e .                 # core, stdlib only
pip install -e ".[browser]"      # optional Playwright backend
python -m pytest                 # full suite (216 tests)
python -m tawatur --prompt "a calm dashboard for on-call engineers" --json
python -m compileall -q tawatur
```

## Architecture

```text
prompt -> abstractor -> qiyas_memory -> generator -> verifier -> controller -> engine/cli
```

Key files:

- `tawatur/lattice.py` — `Grade`, `compute_lfp_grade()`, `check_mutawatir()`
- `tawatur/abstractor.py` — `EssenceAccidentDecomposer.decompose(prompt)`
- `tawatur/qiyas_memory.py` — `IsnadMemoryStore`, non-web references
- `tawatur/verifier.py` — `BurhanVerifier.verify()`; authoritative grade
- `tawatur/controller.py` — feasibility, `argmin J`, EVOI, safe fallback
- `tawatur/engine.py` — `TawaturEngine.run()` / `.evaluate()`
- `tawatur/cli.py` — `python -m tawatur`
- `tests/test_integration.py` — the two core proofs

## Contracts to preserve

- `BOT < QY < Z < Y`; only `Y` is deliverable.
- `F` is never widened to force a decision.
- Structural proof counts as `Y` offline; measured proof is optional.
- `epsilon`: LOW 0.55 / MEDIUM 0.70 / HIGH 0.82 / CRITICAL 0.90.
- Slop catastrophe threshold: 0.75. Analogy threshold: 0.20.
- Palette ratio: 0.60 / 0.30 / 0.10.
- No training on user prompts or generated code.
- No accounting/certification/allowability verdicts.

## Before claiming done

Run `python -m pytest`, then `python -m tawatur --prompt "..."` and check exit code 0.
