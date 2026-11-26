"""Essence-aware slop: domain-required styles are logged, not banned."""

from __future__ import annotations

from dataclasses import replace

from tawatur.catalogue import BASELINE_ACCIDENTS
from tawatur.checks.slop import analyse_slop

from conftest import make_essence

DOMAIN_STYLE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Clinical dashboard</title>
<style>
  body {
    min-height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, #8b5cf6 0%, #d946ef 100%);
  }
  .data-grid { display: grid; grid-template-columns: repeat(3, 1fr); }
</style>
</head>
<body>
  <main>
    <h1>Patient overview</h1>
    <div class="data-grid">
      <div class="data-card">A</div>
      <div class="data-card">B</div>
      <div class="data-card">C</div>
    </div>
  </main>
</body>
</html>
"""

EXEMPTED_IDS = {
    "violet-saas-hex",
    "gradient-hue",
    "centered-card",
    "three-column-feature-grid",
    "card-trio",
}


def test_domain_style_is_catastrophic_without_essence_exemption():
    analysis = analyse_slop(DOMAIN_STYLE_HTML, accidents=BASELINE_ACCIDENTS)
    assert analysis.score >= 0.75
    assert analysis.is_catastrophic is True


def test_essence_exempted_domain_styles_do_not_trigger_catastrophe():
    essence = replace(
        make_essence(domain="medical"),
        allow_symmetry=True,
        allowed_hue_ranges=((0.0, 360.0),),
        domain_tags=("medical", "dashboard"),
    )
    analysis = analyse_slop(DOMAIN_STYLE_HTML, accidents=BASELINE_ACCIDENTS, essence=essence)

    assert EXEMPTED_IDS <= set(analysis.exempted_ids)
    assert not (set(analysis.exempted_ids) & set(analysis.triggered_ids))
    assert analysis.score == 0.0
    assert analysis.is_catastrophic is False

    exempted_findings = [
        f
        for f in analysis.findings.findings
        if f.check_id.removeprefix("slop-") in EXEMPTED_IDS
    ]
    assert exempted_findings
    assert all(f.severity == "info" for f in exempted_findings)


def test_hue_exemption_does_not_exempt_symmetry():
    essence = replace(
        make_essence(domain="banking"),
        allowed_hue_ranges=((0.0, 360.0),),
    )
    analysis = analyse_slop(DOMAIN_STYLE_HTML, accidents=BASELINE_ACCIDENTS, essence=essence)

    assert "gradient-hue" in analysis.exempted_ids
    assert "centered-card" in analysis.triggered_ids
    assert "centered-card" not in analysis.exempted_ids
    assert any(
        f.check_id == "slop-centered-card" and f.severity == "fail"
        for f in analysis.findings.findings
    )
