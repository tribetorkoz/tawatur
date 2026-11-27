"""Release-level consistency checks for the v3 aesthetics upgrade."""

from __future__ import annotations

from pathlib import Path

import tawatur
from tawatur.checks.aesthetics import (
    C_MIN,
    HIERARCHY_MIN,
    M_MAX,
    M_MIN,
    WHITESPACE_MAX,
    WHITESPACE_MIN,
)

ROOT = Path(__file__).resolve().parents[1]


def _pyproject_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.strip().startswith("version ="):
            return line.split("=", 1)[1].strip().strip('"')
    raise AssertionError("pyproject.toml has no version")


def test_public_version_matches_package_metadata():
    assert tawatur.__version__ == _pyproject_version() == "0.3.0"


def test_aesthetic_constants_are_pinned():
    assert (
        M_MIN,
        M_MAX,
        C_MIN,
        HIERARCHY_MIN,
        WHITESPACE_MIN,
        WHITESPACE_MAX,
    ) == (0.8, 3.0, 0.35, 2.0, 0.08, 0.55)


def test_docs_state_the_release_and_the_persistent_novelty_rule():
    skill = (ROOT / ".opencode/skills/tawatur-ui/SKILL.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "v0.3.0" in skill
    assert "v0.3.0" in readme
    assert "TawaturEngine().novelty" in skill
