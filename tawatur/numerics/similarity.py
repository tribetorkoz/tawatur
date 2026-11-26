"""Cause similarity for qiyas.

``Sim_cause(Illah(E_t), Illah(e))`` compares *effective causes*, not
surfaces.  Two references can look nothing alike and still share a cause
(both exist to make a number legible at a glance); two can look identical
and share none.

Similarity is weighted Jaccard over the cause attribute sets, where the
weight of an attribute grows with its rarity across the reference store
(an inverse-document-frequency term).  Rarity matters because "calm" appears
in most of the store and therefore discriminates little, while
"hierarchy_by_light" appears in one entry and discriminates a lot.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Iterable, Mapping, Sequence

__all__ = ["jaccard", "weighted_jaccard", "cosine", "inverse_document_frequency", "cause_similarity"]

DEFAULT_ATTRIBUTE_WEIGHT = 1.0


def jaccard(a: frozenset[str] | set[str], b: frozenset[str] | set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    if not union:
        return 1.0
    return len(a & b) / len(union)


def weighted_jaccard(
    a: Iterable[str],
    b: Iterable[str],
    weights: Mapping[str, float] | None = None,
) -> float:
    """``sum(w over intersection) / sum(w over union)``."""
    weights = weights or {}
    set_a, set_b = set(a), set(b)
    union = set_a | set_b
    if not union:
        return 1.0
    denom = sum(weights.get(x, DEFAULT_ATTRIBUTE_WEIGHT) for x in union)
    if denom <= 0:
        return 0.0
    numer = sum(weights.get(x, DEFAULT_ATTRIBUTE_WEIGHT) for x in (set_a & set_b))
    return numer / denom


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vectors must be the same length")
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def inverse_document_frequency(
    documents: Iterable[Iterable[str]],
    *,
    floor: float = 1.0,
) -> dict[str, float]:
    """Smoothed IDF over a corpus of attribute sets.

    ``idf(x) = log((N + 1) / (df(x) + 1)) + 1``, floored so that a ubiquitous
    attribute still counts for something rather than vanishing.
    """
    docs = [set(d) for d in documents]
    n = len(docs)
    df: Counter[str] = Counter()
    for d in docs:
        df.update(d)
    return {
        attr: max(floor, math.log((n + 1) / (count + 1)) + 1.0)
        for attr, count in df.items()
    }


def cause_similarity(
    target: Iterable[str],
    candidate: Iterable[str],
    *,
    attribute_weights: Mapping[str, float] | None = None,
) -> float:
    """``Sim_cause`` -- weighted Jaccard over cause attributes."""
    return weighted_jaccard(target, candidate, attribute_weights)
