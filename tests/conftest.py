"""Shared fixtures.

The two HTML documents here are the spine of the whole suite:

* ``SLOP_HTML`` -- the canonical "AI startup landing page" stack.  If this
  ever stops grading as catastrophic, the layer has lost its reason to exist.
* ``clean_html()`` -- produced by the real generator, not hand-written, so it
  cannot drift away from what the pipeline actually emits.
"""

from __future__ import annotations

import pytest

from tawatur.abstractor import EssenceAccidentDecomposer
from tawatur.generator import TokenTemplateGenerator
from tawatur.qiyas_memory import load_default_store
from tawatur.types import Essence, Illah, Stakes
from tawatur.verifier import BurhanVerifier

# ---------------------------------------------------------------------------
# The slop artifact
# ---------------------------------------------------------------------------

SLOP_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Empower Your Workflow</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;700&display=swap" rel="stylesheet">
<style>
  * { margin: 0; padding: 0; }
  body {
    min-height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, #8b5cf6 0%, #d946ef 100%);
    font-family: Inter, sans-serif;
  }
  .card {
    background: rgba(255, 255, 255, 0.15);
    backdrop-filter: blur(20px);
    border-radius: 9999px;
    box-shadow: 0 20px 40px rgba(0, 0, 0, 0.15);
    padding: 48px;
    text-align: center;
  }
  h1 {
    background-clip: text;
    -webkit-background-clip: text;
    color: transparent;
    font-size: 48px;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 24px;
  }
  .btn { transition: all 0.3s; outline: none; }
</style>
</head>
<body>
  <div class="card">
    <h1>Empower Your Workflow</h1>
    <p>Seamless, AI-powered, cutting-edge tools that unleash your potential.</p>
    <p>Lorem ipsum dolor sit amet.</p>
    <div class="grid">
      <div class="feature-card"><span>&#128640;</span><h3>Fast</h3><p>Blazing.</p></div>
      <div class="feature-card"><span>&#10024;</span><h3>Smart</h3><p>Clever.</p></div>
      <div class="feature-card"><span>&#128293;</span><h3>Bold</h3><p>Loud.</p></div>
    </div>
    <button class="btn">Get Started</button>
  </div>
</body>
</html>
"""


def slop_without_viewport_meta() -> str:
    """The same slop, with the viewport meta removed."""
    return SLOP_HTML.replace(
        '<meta name="viewport" content="width=device-width, initial-scale=1">', ""
    )


# ---------------------------------------------------------------------------
# Essences
# ---------------------------------------------------------------------------


def make_essence(
    *,
    statement: str = "a calm dashboard for on-call engineers",
    domain: str = "devtools",
    stakes: Stakes = Stakes.MEDIUM,
    causes: frozenset[str] | set[str] | None = None,
    constraints: tuple[str, ...] = ("show the current incident", "page the on-call engineer"),
    tone: tuple[str, ...] = ("calm",),
    audience: str | None = "on-call engineers",
) -> Essence:
    return Essence(
        statement=statement,
        functional_constraints=constraints,
        emotional_tone=tone,
        target_domain=domain,
        stakes=stakes,
        illah=Illah(frozenset(causes or {"calm", "glanceability", "functional_clarity"})),
        audience=audience,
    )


@pytest.fixture
def essence() -> Essence:
    return make_essence()


@pytest.fixture
def high_stakes_essence() -> Essence:
    return make_essence(stakes=Stakes.HIGH, domain="finance")


@pytest.fixture
def critical_essence() -> Essence:
    return make_essence(stakes=Stakes.CRITICAL, domain="healthcare")


@pytest.fixture
def low_stakes_essence() -> Essence:
    return make_essence(stakes=Stakes.LOW, domain="editorial")


# ---------------------------------------------------------------------------
# Real artifacts
# ---------------------------------------------------------------------------


@pytest.fixture
def store():
    return load_default_store()


@pytest.fixture
def verifier() -> BurhanVerifier:
    return BurhanVerifier()


@pytest.fixture
def clean_html(essence: Essence, store) -> str:
    """A design the pipeline actually produces -- not a hand-written ideal."""
    from tawatur.catalogue import BASELINE_ACCIDENTS

    qiyas = store.orthogonal_directions(essence, k=1)[0]
    artifact = TokenTemplateGenerator().generate(
        essence, BASELINE_ACCIDENTS, qiyas.tokens
    )
    return artifact.code


@pytest.fixture
def decomposer() -> EssenceAccidentDecomposer:
    return EssenceAccidentDecomposer()
