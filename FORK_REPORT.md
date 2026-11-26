# FORK_REPORT.md

**Source:** `C:\Users\Dell\Downloads\تواتر`
**Target:** `C:\Users\Dell\opensource-staging\tawatur`
**License:** MIT
**GitHub repo:** `tribetorkoz/tawatur` (public)
**Description:** Code-governed UI quality layer

## What was copied

The full Python package, tests, docs, and project configuration were copied from the source workspace.

## What was excluded

- `.git`, `.venv`, `__pycache__`, `.pytest_cache`, `.mypy_cache`
- `build`, `dist`, `htmlcov`, `.coverage`
- `*.pyc`, `*.egg-info`, `.DS_Store`
- `_inspect.html` (scratch generated artifact, removed after copy)

## What was added for public release

- `LICENSE` (MIT, copyright tribetorkoz)
- `CONTRIBUTING.md`
- `CLAUDE.md`
- `setup.sh`
- `.env.example` (no required variables)
- `.gitignore`
- `.github/ISSUE_TEMPLATE/bug_report.md`
- `.github/ISSUE_TEMPLATE/feature_request.md`
- `SANITIZATION_REPORT.md`
- `README.md` license section

## Verification

Sanitization verdict: **PASS**. See `SANITIZATION_REPORT.md` for the seven scan categories and the unreadable-file count (0).
