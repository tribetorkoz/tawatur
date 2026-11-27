"""Release-level consistency checks for the v2 craft upgrade."""

from __future__ import annotations

from pathlib import Path

import tawatur

ROOT = Path(__file__).resolve().parents[1]


def _pyproject_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.strip().startswith("version ="):
            return line.split("=", 1)[1].strip().strip('"')
    raise AssertionError("pyproject.toml has no version")


def test_public_version_matches_package_metadata():
    assert tawatur.__version__ == _pyproject_version() == "0.2.0"


def test_docs_state_the_release_and_the_persistent_novelty_rule():
    skill = (ROOT / ".opencode/skills/tawatur-ui/SKILL.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "v0.2.0" in skill
    assert "v0.2.0" in readme
    assert "TawaturEngine().novelty" in skill
