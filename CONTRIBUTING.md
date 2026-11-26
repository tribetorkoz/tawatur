# Contributing

Thank you for helping keep the control layer honest.

## Ground rules

- This is a **code-level control layer**, not a prompt wrapper. Do not move judgements into system messages.
- Never relax a constraint just to make the feasible set non-empty.
- The verifier's grade is authoritative. Do not derive `Y` from a passing test alone.
- Structural proof and measured proof must stay visibly separate.
- No secrets, customer prompts, or generated customer code in commits, issues, or test fixtures.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
python -m pytest
```

Optional real-browser backend:

```bash
pip install -e ".[browser]"
playwright install chromium
```

## Workflow

1. Write a failing test first. Watch it fail for the expected reason.
2. Make the smallest change that turns it green.
3. Run the **full** suite: `python -m pytest`.
4. If you change a gate or a constant, explain the calibration in `docs/` and add the regression test that pins it.

## What to test

- Slop rejection (`BOT`, catastrophic, never selected).
- Verified approval (`Y`, selected, delivered).
- Empty feasible set: explore, ask, or emit the safe fallback -- never guess.
- Any new check must distinguish "measured" from "proven by construction".

## Style

- Idiomatic Python 3.10+, standard library first.
- Keep module contracts importable without optional dependencies.
- Plain names, short docstrings, no decorative abstractions.

## License

By contributing, you agree that your contribution is licensed under MIT.
