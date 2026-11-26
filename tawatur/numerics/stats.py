"""Exact binomial lower bounds, stdlib only.

The controller needs

    LCB_{1 - delta/(|A+| * T_max)} ( rho_t(a) ) >= epsilon

which is a lower bound at a Bonferroni-corrected tail probability.  High
stakes use the Clopper-Pearson bound; ordinary UIs use a Bayesian beta bound
that does not over-punish a small assertion count.  Both require the inverse
regularised incomplete beta function.  Implementing it here (Lentz continued
fraction + bisection) keeps the package import-free, and it is exact enough to
be auditable by hand.
"""

from __future__ import annotations

import math
from typing import Literal

IntervalMethod = Literal["clopper_pearson", "bayesian_beta"]

__all__ = [
    "regularized_incomplete_beta",
    "beta_ppf",
    "clopper_pearson_lower",
    "clopper_pearson_upper",
    "beta_binomial_lower",
    "wilson_lower",
    "bonferroni_alpha",
    "max_achievable_lcb",
    "assertions_needed",
    "IntervalMethod",
]

_TINY = 1e-300


def _betacf(a: float, b: float, x: float, *, max_iter: int = 400, eps: float = 3e-16) -> float:
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0

    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _TINY:
        d = _TINY
    d = 1.0 / d
    h = d

    for m in range(1, max_iter + 1):
        m2 = 2 * m

        # Even step.
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _TINY:
            d = _TINY
        c = 1.0 + aa / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        h *= d * c

        # Odd step.
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _TINY:
            d = _TINY
        c = 1.0 + aa / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        delta = d * c
        h *= delta

        if abs(delta - 1.0) < eps:
            break

    return h


def regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    """``I_x(a, b)`` -- the CDF of Beta(a, b) evaluated at ``x``."""
    if a <= 0 or b <= 0:
        raise ValueError("a and b must be positive")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0

    log_beta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(log_beta + a * math.log(x) + b * math.log1p(-x))

    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def beta_ppf(q: float, a: float, b: float, *, tol: float = 1e-12, max_iter: int = 300) -> float:
    """Quantile function of Beta(a, b), by bisection on the CDF."""
    if not 0.0 <= q <= 1.0:
        raise ValueError("q must be in [0, 1]")
    if q == 0.0:
        return 0.0
    if q == 1.0:
        return 1.0

    lo, hi = 0.0, 1.0
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        if regularized_incomplete_beta(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return 0.5 * (lo + hi)


def clopper_pearson_lower(successes: float, trials: float, alpha: float) -> float:
    """One-sided ``1 - alpha`` lower confidence bound on a proportion.

    ``successes`` and ``trials`` may be fractional, which lets callers use
    weighted evidence while keeping the bound conservative in the usual way.
    """
    if trials <= 0:
        return 0.0
    if successes <= 0:
        return 0.0
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if successes >= trials:
        # Beta(n, 1) CDF is x^n, so the quantile is alpha ** (1/n).
        return alpha ** (1.0 / trials)
    return beta_ppf(alpha, successes, trials - successes + 1.0)


def clopper_pearson_upper(successes: float, trials: float, alpha: float) -> float:
    if trials <= 0:
        return 1.0
    if successes >= trials:
        return 1.0
    if successes <= 0:
        return 1.0 - alpha ** (1.0 / trials)
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    return beta_ppf(1.0 - alpha, successes + 1.0, trials - successes)


def beta_binomial_lower(
    passed: float,
    total: float,
    alpha: float,
    prior_alpha: float = 1.0,
    prior_beta: float = 1.0,
) -> float:
    """One-sided ``1 - alpha`` Bayesian lower bound on a proportion.

    With a ``Beta(prior_alpha, prior_beta)`` prior, ``passed`` successes out of
    ``total`` trials gives a ``Beta(passed + prior_alpha,
    total - passed + prior_beta)`` posterior.  The returned value is its
    ``alpha`` quantile.  The default ``Beta(1, 1)`` prior is uniform; a
    Jeffreys prior is ``(0.5, 0.5)``.

    Unlike Clopper-Pearson, this is a credible bound rather than a frequentist
    guarantee.  That is the right trade for small, low-stakes UI assertion
    counts, where ``6/6`` under Clopper-Pearson is only ``0.61`` and rejects a
    design that is in fact sound.  High-stakes gates must use
    :func:`clopper_pearson_lower`.
    """
    if total <= 0 or passed <= 0:
        return 0.0
    if passed > total:
        raise ValueError("passed cannot exceed total")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if prior_alpha <= 0 or prior_beta <= 0:
        raise ValueError("prior_alpha and prior_beta must be positive")
    return beta_ppf(alpha, passed + prior_alpha, total - passed + prior_beta)


def wilson_lower(successes: float, trials: float, z: float = 1.959963984540054) -> float:
    """Wilson score lower bound -- cheaper, slightly less conservative."""
    if trials <= 0:
        return 0.0
    p = successes / trials
    z2 = z * z
    denom = 1.0 + z2 / trials
    centre = p + z2 / (2.0 * trials)
    margin = z * math.sqrt(p * (1.0 - p) / trials + z2 / (4.0 * trials * trials))
    return max(0.0, (centre - margin) / denom)


def bonferroni_alpha(delta: float, num_actions: int, t_max: int) -> float:
    """``delta / (|A+| * T_max)`` -- the per-comparison tail probability.

    Splitting the error budget across every candidate action and every step
    of the horizon is what turns a per-artifact bound into a bound that holds
    for the whole decision procedure.
    """
    if not 0.0 < delta < 1.0:
        raise ValueError("delta must be in (0, 1)")
    denom = max(1, num_actions) * max(1, t_max)
    return min(1.0 - 1e-15, delta / denom)


def max_achievable_lcb(
    trials: float,
    alpha: float,
    *,
    method: IntervalMethod = "clopper_pearson",
    prior_alpha: float = 1.0,
    prior_beta: float = 1.0,
) -> float:
    """The best lower bound obtainable from ``trials`` assertions.

    With every assertion passing, the Clopper-Pearson bound is
    ``alpha ** (1 / trials)``.  For a Bayesian bound the all-pass posterior is
    ``Beta(trials + prior_alpha, prior_beta)``, so the ceiling is its ``alpha``
    quantile.  The common uniform-prior case has ``prior_beta = 1`` and reduces
    to ``alpha ** (1 / (trials + prior_alpha))``; the general case needs the
    full quantile, otherwise a prior such as ``Beta(2, 2)`` reports a ceiling
    that no perfect artifact can reach.

    That is a hard ceiling for the selected method.  If a caller sets
    ``epsilon`` above it, then *no artifact whatsoever* can clear the gate --
    not even a perfect one.  Exposing the ceiling lets the verifier say "this
    epsilon is unreachable at this assertion count" instead of silently
    rejecting everything.
    """
    if trials <= 0:
        return 0.0
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if method == "clopper_pearson":
        return alpha ** (1.0 / trials)
    if method == "bayesian_beta":
        if prior_alpha <= 0 or prior_beta <= 0:
            raise ValueError("prior_alpha and prior_beta must be positive")
        return beta_ppf(alpha, trials + prior_alpha, prior_beta)
    raise ValueError(f"unknown interval method: {method}")


def assertions_needed(
    epsilon: float,
    alpha: float,
    *,
    method: IntervalMethod = "clopper_pearson",
    prior_alpha: float = 1.0,
    prior_beta: float = 1.0,
) -> float:
    """Minimum assertion count for ``epsilon`` to be reachable at all.

    Inverts :func:`max_achievable_lcb`.  Clopper-Pearson and the uniform-prior
    Bayesian bound have closed forms; a general Beta prior is inverted by
    bisection on the monotone ceiling, which keeps the reachability diagnostic
    honest for ``prior_beta != 1`` too.
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if not 0.0 < epsilon < 1.0:
        raise ValueError("epsilon must be in (0, 1)")
    base = math.log(alpha) / math.log(epsilon)
    if method == "clopper_pearson":
        return base
    if method == "bayesian_beta":
        if prior_alpha <= 0 or prior_beta <= 0:
            raise ValueError("prior_alpha and prior_beta must be positive")
        if prior_beta == 1.0:
            return max(0.0, base - prior_alpha)

        def ceiling(n: float) -> float:
            return max_achievable_lcb(
                n,
                alpha,
                method="bayesian_beta",
                prior_alpha=prior_alpha,
                prior_beta=prior_beta,
            )

        lo, hi = 0.0, max(1.0, base)
        while ceiling(hi) < epsilon:
            hi *= 2.0
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if ceiling(mid) >= epsilon:
                hi = mid
            else:
                lo = mid
        return hi
    raise ValueError(f"unknown interval method: {method}")
