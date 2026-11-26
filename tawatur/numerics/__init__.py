"""Dependency-free numerics.

Everything here is stdlib-only on purpose: the safety bound has to be
computable in a sandbox with no wheels, no network, and no model.
"""

from .stats import (
    assertions_needed,
    bonferroni_alpha,
    beta_ppf,
    clopper_pearson_lower,
    clopper_pearson_upper,
    max_achievable_lcb,
    regularized_incomplete_beta,
    wilson_lower,
)
from .similarity import cause_similarity, cosine, jaccard, weighted_jaccard

__all__ = [
    "assertions_needed",
    "bonferroni_alpha",
    "beta_ppf",
    "clopper_pearson_lower",
    "clopper_pearson_upper",
    "max_achievable_lcb",
    "regularized_incomplete_beta",
    "wilson_lower",
    "cause_similarity",
    "cosine",
    "jaccard",
    "weighted_jaccard",
]
