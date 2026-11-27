"""Novelty: the same visual idea must not dominate two tasks in a row.

Safety and craft are necessary but not sufficient. A layer that always reaches
for the same Bauhaus grid or the same warm paper palette has not understood
``qiyas``; it has merely memorised one answer. These tests pin down the
cross-task fingerprint memory and the radically diversified isnad store.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from tawatur.engine import TawaturEngine
from tawatur.qiyas_memory import (
    NoveltyState,
    VisualFingerprint,
    load_default_store,
)

from conftest import make_essence


REQUIRED_MOVEMENTS = {
    "Swiss Bauhaus",
    "Cybernetic HUD / Dark Telemetry",
    "Editorial Brutalism",
    "Tactile Braun Hardware",
    "Japanese Wabi-Sabi Paper",
    "Kinetic Glassmorphism",
    "Art Deco Geometric",
    "Organic Biomorphic",
}

AXES = ("movement", "color_temperature", "font_pairing")


def _shares_an_axis(a: VisualFingerprint, b: VisualFingerprint) -> bool:
    return any(getattr(a, axis) == getattr(b, axis) for axis in AXES)


def _fingerprint(store, result):
    return VisualFingerprint.from_reference(store.get(result.reference_id))


# ---------------------------------------------------------------------------
# The store is radically diverse
# ---------------------------------------------------------------------------


def test_store_has_twelve_radically_distinct_movements(store):
    movements = [ref.movement for ref in store]
    assert len(movements) >= 12
    assert len(set(movements)) == len(movements)
    assert REQUIRED_MOVEMENTS <= set(movements)


def test_every_reference_carries_a_complete_fingerprint(store):
    for ref in store:
        fp = VisualFingerprint.from_reference(ref)
        assert fp.reference_id == ref.reference_id
        for axis in AXES:
            assert getattr(fp, axis).strip()
    assert len({ref.color_temperature for ref in store}) == len(store)
    assert len({ref.font_pairing for ref in store}) == len(store)


def test_orthogonal_directions_do_not_repeat_a_fingerprint_axis(store):
    directions = store.orthogonal_directions(
        make_essence(causes={"calm", "restraint", "focus"}), k=6
    )
    fingerprints = [_fingerprint(store, d) for d in directions]
    assert len(fingerprints) == 6
    for axis in AXES:
        values = [getattr(fp, axis) for fp in fingerprints]
        assert len(set(values)) == len(values), axis


# ---------------------------------------------------------------------------
# Fingerprint memory
# ---------------------------------------------------------------------------


def test_novelty_state_rejects_any_repeated_axis():
    original = VisualFingerprint(
        movement="Swiss Bauhaus",
        color_temperature="neutral",
        font_pairing="Helvetica + Times",
        reference_id="a",
    )
    state = NoveltyState()
    assert state.permits(original)
    state.record(original)
    assert state.last == original

    repeats = (
        replace(original, reference_id="b"),
        replace(original, movement="Art Deco Geometric", reference_id="c"),
        replace(original, color_temperature="warm", reference_id="d"),
        replace(original, font_pairing="Bodoni + Archivo", reference_id="e"),
    )
    for candidate in repeats:
        assert not state.permits(candidate), candidate


def test_novelty_state_permits_a_fully_fresh_fingerprint():
    state = NoveltyState()
    state.record(
        VisualFingerprint("Swiss Bauhaus", "neutral", "Helvetica + Times", "a")
    )
    fresh = VisualFingerprint(
        "Cybernetic HUD / Dark Telemetry", "dark cyan", "IBM Plex Mono + Archivo", "b"
    )
    assert state.permits(fresh)
    state.record(fresh)
    assert state.last == fresh
    assert len(state.history) == 2


# ---------------------------------------------------------------------------
# Qiyas applies the memory
# ---------------------------------------------------------------------------


def test_consecutive_qiyas_calls_never_repeat_an_axis(store):
    state = NoveltyState()
    essence = make_essence(causes={"calm", "restraint", "focus"})
    first = store.find_cross_domain_analogy(essence, novelty_state=state)
    second = store.find_cross_domain_analogy(essence, novelty_state=state)
    assert first is not None
    assert second is not None
    assert not _shares_an_axis(
        _fingerprint(store, first), _fingerprint(store, second)
    )


def test_orthogonal_directions_respect_an_existing_memory(store):
    state = NoveltyState()
    first = store.find_cross_domain_analogy(
        make_essence(causes={"calm", "restraint", "focus"}), novelty_state=state
    )
    assert first is not None
    previous = _fingerprint(store, first)

    directions = store.orthogonal_directions(
        make_essence(causes={"calm", "restraint", "focus"}), k=3, novelty_state=state
    )
    for direction in directions:
        assert not _shares_an_axis(previous, _fingerprint(store, direction))


def test_engine_keeps_novelty_between_runs():
    engine = TawaturEngine()
    first = engine.run("a calm dashboard for on-call engineers")
    second = engine.run("a calm dashboard for on-call engineers")
    assert first.qiyas is not None
    assert second.qiyas is not None
    assert not _shares_an_axis(
        VisualFingerprint.from_reference(engine.store.get(first.qiyas.reference_id)),
        VisualFingerprint.from_reference(engine.store.get(second.qiyas.reference_id)),
    )


def test_find_cross_domain_analogy_without_memory_stays_stateless(store):
    """The default API must remain pure; novelty is opt-in at the call site."""
    essence = make_essence(causes={"calm", "restraint", "focus"})
    a = store.find_cross_domain_analogy(essence)
    b = store.find_cross_domain_analogy(essence)
    assert a is not None and b is not None
    assert a.reference_id == b.reference_id
