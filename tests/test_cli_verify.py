"""CLI surface for verifying an existing UI file.

The skill documented in `.opencode/skills/tawatur-ui` calls this command, so
the command itself has to be real: it reads a file, decomposes the request,
runs the verifier, and reports the grade with a delivery-shaped exit code.
"""

from __future__ import annotations

import json

import pytest

from tawatur.cli import main

from conftest import SLOP_HTML
from test_aesthetics import STERILE_HTML

PROMPT = "a calm dashboard for on-call engineers"


def _write(tmp_path, html: str):
    path = tmp_path / "page.html"
    path.write_text(html, encoding="utf-8")
    return path


def test_verify_subcommand_reports_a_passing_grade(tmp_path, capsys, clean_html) -> None:
    path = _write(tmp_path, clean_html)

    code = main(["verify", str(path), "--prompt", PROMPT, "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["file"] == str(path)
    assert payload["prompt"] == PROMPT
    assert payload["grade"] in {"Y", "Z"}
    assert payload["is_catastrophic"] is False
    assert payload["assertions_total"] > 0
    assert payload["safety"]["passed"] is True
    assert payload["safety"]["hard_failures"] == []
    assert payload["craft"]["passed"] is True
    assert payload["craft"]["checks"]["custom_graphic"] is True


def test_verify_json_exposes_aesthetics(tmp_path, capsys, clean_html) -> None:
    path = _write(tmp_path, clean_html)

    code = main(["verify", str(path), "--prompt", PROMPT, "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert set(payload["aesthetics"]) == {
        "passed",
        "m",
        "order",
        "complexity",
        "whitespace_ratio",
        "hierarchy_ratio",
        "checks",
        "findings",
    }


def test_verify_json_exposes_the_exact_sterile_finding(tmp_path, capsys) -> None:
    path = _write(tmp_path, STERILE_HTML)

    code = main(["verify", str(path), "--prompt", PROMPT, "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["grade"] == "Z"
    assert (
        "Safe but visually sterile: increase visual richness (SVG/Canvas/kinetic hierarchy)"
        in payload["aesthetics"]["findings"]
    )


def test_verify_subcommand_fails_a_catastrophic_artifact(tmp_path, capsys) -> None:
    path = _write(tmp_path, SLOP_HTML)

    code = main(["verify", str(path), "--prompt", PROMPT, "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 2
    assert payload["grade"] == "⊥"
    assert payload["is_catastrophic"] is True
    assert payload["failed_invariants"]


def test_verify_help_lists_the_subcommand(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "verify" in capsys.readouterr().out


def test_legacy_prompt_mode_still_delivers(capsys) -> None:
    code = main(["--prompt", PROMPT, "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert "decision" in payload
