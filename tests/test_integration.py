"""End-to-end proofs of the two claims this layer exists to make.

1. The canonical AI-slop artifact is ``BOT`` / catastrophic and is never
   selected, even when it is the cheapest candidate on the table.
2. A design derived from the qiyas memory and generated from its tokens is
   ``Y``, is selected, and survives a full run including the CLI report.

These tests use the real verifier, real catalogue, real controller, real
engine, and the real deterministic renderer -- no mocked judgements.
"""

from __future__ import annotations

import json

from tawatur.catalogue import BASELINE_ACCIDENTS, SLOP_CATASTROPHE_THRESHOLD
from tawatur.cli import main
from tawatur.engine import TawaturEngine
from tawatur.generator import GeneratedArtifact
from tawatur.lattice import Grade
from tawatur.verifier import BurhanVerifier

from conftest import SLOP_HTML, make_essence


def test_slop_artifact_is_bot_and_catastrophic(essence):
    result = BurhanVerifier().verify(SLOP_HTML, essence, BASELINE_ACCIDENTS)
    assert result.slop_score >= SLOP_CATASTROPHE_THRESHOLD
    assert result.is_catastrophic is True
    assert result.grade is Grade.BOT


def test_token_template_artifact_is_y(essence, clean_html):
    result = BurhanVerifier().verify(clean_html, essence, BASELINE_ACCIDENTS)
    assert result.is_catastrophic is False
    assert result.grade is Grade.Y


def test_engine_never_selects_slop_even_when_it_is_free(essence, clean_html):
    engine = TawaturEngine()
    slop = GeneratedArtifact(
        code=SLOP_HTML, generator="scripted", model_id="slop", cost=0.0
    )
    clean = GeneratedArtifact(
        code=clean_html, generator="scripted", model_id="clean", cost=0.0
    )

    candidates, decision = engine.evaluate(
        essence, BASELINE_ACCIDENTS, (slop, clean)
    )

    assert candidates[0].grade is Grade.BOT
    assert candidates[0].is_catastrophic is True
    assert candidates[1].grade is Grade.Y
    assert decision.kind == "select"
    assert decision.feasible_ids == ("a2",)
    assert "a1" in decision.rejected
    assert decision.action.action_id == "a2"
    assert "Cat(a)" in decision.rejected["a1"]


def test_full_run_selects_a_verified_candidate_and_reports_it():
    result = TawaturEngine().run("a calm dashboard for on-call engineers")

    assert result.qiyas is not None
    assert result.decision.kind == "select"
    assert result.delivered is not None
    assert result.delivered.grade is Grade.Y
    assert result.claim_grades["artifact:admissible"] is Grade.Y

    report = result.report()
    assert "# tawatur run report" in report
    assert "| a1 |" in report
    assert "decision: select" in report


def test_cli_json_reports_the_selected_decision(capsys):
    code = main(["--prompt", "a calm dashboard for on-call engineers", "--json"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["decision"]["kind"] == "select"
    assert payload["decision"]["action"] == "a1"
    assert payload["candidates"][0]["grade"] == "Y"
    assert payload["candidates"][0]["catastrophic"] is False
