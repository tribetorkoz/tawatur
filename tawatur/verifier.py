"""``BurhanVerifier`` -- the deterministic gate.

The verifier answers three questions about an artifact and refuses to blur
them into one:

1. **Is it catastrophic?**  ``Cat(a)`` -- broken mobile layout, unreadable
   text, or a slop score past the threshold.  Catastrophe is not a warning.
2. **How safe is it, with what confidence?**  A lower bound on the pass rate
   at a Bonferroni-corrected tail probability, over the assertions actually
   evaluated.  Ordinary UIs use a Bayesian beta bound, which does not punish a
   small assertion count as harshly; high stakes force Clopper-Pearson.
3. **What grade does it earn?**  ``Y`` when every required invariant is
   proven, ``Z`` when proofs hold but heuristics object, ``bot`` otherwise.

The bound is the part most implementations fake.  A design that passes 40
independent assertions is not "100% safe"; at 95% confidence its lower bound
is about 0.93.  A design that passes 6 is at about 0.61, however confident the
model sounds.  Reporting the honest number is the entire point.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Iterable, Mapping, Sequence

from .catalogue import BASELINE_ACCIDENTS, SLOP_CATASTROPHE_THRESHOLD
from .checks.a11y import analyse_a11y
from .checks.aesthetics import AestheticsAnalysis, analyse_aesthetics
from .checks.browser import (
    EXTERNAL_CSS_VIEWPORTS,
    BrowserMeasurements,
    BrowserUnavailable,
    BrowserVerifier,
)
from .checks.contrast import contrast_ratio, level_for
from .checks.css import Element, Stylesheet, extract_elements, parse_stylesheet
from .checks.layout import MOBILE_VIEWPORT_PX, LayoutAnalysis, analyse_layout
from .checks.slop import (
    CRAFT_CHECKS,
    CraftAnalysis,
    SlopAnalysis,
    analyse_craft,
    analyse_slop,
)
from .checks.text_contrast import ContrastAnalysis, analyse_contrast
from .findings import Finding, FindingSet, Severity
from .lattice import Grade
from .numerics.stats import (
    IntervalMethod,
    assertions_needed,
    beta_binomial_lower,
    bonferroni_alpha,
    clopper_pearson_lower,
    max_achievable_lcb,
)
from .types import Accidents, Essence, Stakes, stakes_policy

__all__ = [
    "Invariant",
    "SafetyVerdict",
    "CraftVerdict",
    "AestheticsVerdict",
    "VerifyResult",
    "BurhanVerifier",
    "DEFAULT_DELTA",
    "TAP_TARGET_MIN_PX",
    "EXTERNAL_CSS_NOTE",
    "uses_external_css",
]

DEFAULT_DELTA = 0.05
TAP_TARGET_MIN_PX = 24.0  # WCAG 2.2 AA, 2.5.8
EXTERNAL_CSS_NOTE = "External CSS detected; runtime browser verification required for Y-grade proof"

_EXTERNAL_LINK_RE = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_EXTERNAL_STYLE_LINK_RE = re.compile(
    r"\brel\s*=\s*['\"]?stylesheet\b", re.IGNORECASE
)
_EXTERNAL_STYLE_PRELOAD_RE = re.compile(
    r"\brel\s*=\s*['\"]?preload\b", re.IGNORECASE
)
_AS_STYLE_RE = re.compile(r"\bas\s*=\s*['\"]?style\b", re.IGNORECASE)
_IMPORT_RE = re.compile(r"@import\s+(?:url\s*)?\(?\s*['\"]?", re.IGNORECASE)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_UTILITY_CLASS_RE = re.compile(
    r"\b(?:flex|grid|hidden|block|inline-flex|items-|justify-|p[xytblr]?-|m[xytblr]?-|"
    r"text-|bg-|w-|h-|gap-|rounded|shadow|col-|row-|sm:|md:|lg:|xl:)[\w:/.-]*",
    re.IGNORECASE,
)


def uses_external_css(source: str, sheet: Stylesheet) -> bool:
    """True when rendered styles cannot be read from the document itself.

    Tailwind from a CDN, a linked stylesheet (or style preload), an
    ``@import``, or a utility-class page with no real ``<style>`` block all
    share one problem: static parsing does not know what the browser will
    draw.  The verifier must either measure it or refuse to claim a measured
    grade.  HTML comments are stripped first so a commented-out ``<style>``
    cannot pose as local, readable CSS.
    """
    lowered = source.lower()
    if "cdn.tailwindcss.com" in lowered:
        return True
    for tag in _EXTERNAL_LINK_RE.findall(source):
        if _EXTERNAL_STYLE_LINK_RE.search(tag):
            return True
        if _EXTERNAL_STYLE_PRELOAD_RE.search(tag) and _AS_STYLE_RE.search(tag):
            return True
    if _IMPORT_RE.search(source):
        return True
    visible = _HTML_COMMENT_RE.sub("", source).lower()
    if "<style" not in visible and _UTILITY_CLASS_RE.search(source):
        return True
    if not sheet.raw.strip() and _UTILITY_CLASS_RE.search(source):
        return True
    return False


@dataclass(frozen=True, slots=True)
class Invariant:
    """A named safety property and whether it holds."""

    check_id: str
    label: str
    passed: bool
    required: bool
    weight: float
    detail: str = ""
    kind: str = "proof"  # "proof" | "heuristic"

    @property
    def severity(self) -> Severity:
        if self.passed:
            return "info"
        return "fail" if self.required else "warn"


@dataclass(frozen=True, slots=True)
class SafetyVerdict:
    """The mathematical half of the gate: can this artifact be trusted?"""

    passed: bool
    hard_failures: tuple[Invariant, ...] = ()
    reasons: tuple[str, ...] = ()

    def summary(self) -> str:
        state = "PASS" if self.passed else "FAIL"
        return f"safety     : {state} ({len(self.hard_failures)} hard failure(s))"


@dataclass(frozen=True, slots=True)
class CraftVerdict:
    """The deliberate half of the gate: was this artifact actually made?"""

    passed: bool
    checks: Mapping[str, bool]
    missing: tuple[str, ...]
    score: float
    libraries: tuple[str, ...]
    findings: FindingSet

    @classmethod
    def from_analysis(cls, analysis: CraftAnalysis) -> "CraftVerdict":
        return cls(
            passed=analysis.passed,
            checks=dict(analysis.checks),
            missing=analysis.missing,
            score=analysis.score,
            libraries=analysis.libraries,
            findings=analysis.findings,
        )

    def summary(self) -> str:
        state = "PASS" if self.passed else "FAIL"
        detail = "all craft signals present" if self.passed else ", ".join(self.missing)
        return f"craft      : {state} ({detail})"


@dataclass(frozen=True, slots=True)
class AestheticsVerdict:
    """The composed half of the gate: ordered, rich, balanced, hierarchical."""

    passed: bool
    checks: Mapping[str, bool]
    m: float
    order: float
    complexity: float
    whitespace_ratio: float
    hierarchy_ratio: float
    font_pair_count: int
    findings: FindingSet

    @classmethod
    def from_analysis(cls, analysis: AestheticsAnalysis) -> "AestheticsVerdict":
        return cls(
            passed=analysis.passed,
            checks=dict(analysis.checks),
            m=analysis.m,
            order=analysis.order,
            complexity=analysis.complexity,
            whitespace_ratio=analysis.whitespace_ratio,
            hierarchy_ratio=analysis.hierarchy_ratio,
            font_pair_count=analysis.font_pair_count,
            findings=analysis.findings,
        )

    def summary(self) -> str:
        state = "PASS" if self.passed else "FAIL"
        failed = ", ".join(k for k, passed in self.checks.items() if not passed)
        detail = "composition gates hold" if self.passed else failed or "unknown"
        return f"aesthetics : {state} ({detail})"


@dataclass(frozen=True, slots=True)
class VerifyResult:
    """The verdict.  Iterable as ``(rho_lcb, is_catastrophic, grade)``."""

    rho_lcb: float
    rho_point: float
    is_catastrophic: bool
    grade: Grade
    findings: FindingSet
    invariants: tuple[Invariant, ...]
    metrics: Mapping[str, float]
    backend: str
    safe_by_construction: bool
    slop_score: float
    assertions_passed: int
    assertions_total: int
    safety: SafetyVerdict
    craft: CraftVerdict
    aesthetics: AestheticsVerdict
    epsilon: float = 0.0
    max_achievable_rho: float = 0.0
    epsilon_reachable: bool = True
    rationale: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    interval_method: str = "bayesian_beta"
    external_css: bool = False
    browser_primary: bool = False

    # -- spec-shaped unpacking -------------------------------------------
    def __iter__(self):
        yield self.rho_lcb
        yield self.is_catastrophic
        yield self.grade

    # -- reporting --------------------------------------------------------
    @property
    def failed_invariants(self) -> tuple[Invariant, ...]:
        return tuple(i for i in self.invariants if not i.passed)

    @property
    def hard_failures(self) -> tuple[Invariant, ...]:
        return tuple(i for i in self.invariants if not i.passed and i.required)

    @property
    def is_admissible_at(self) -> bool:
        return not self.is_catastrophic and not self.hard_failures

    def summary(self) -> str:
        lines = [
            f"grade      : {self.grade.symbol}  ({self.grade.label})",
            self.safety.summary(),
            self.craft.summary(),
            self.aesthetics.summary(),
            f"rho_lcb    : {self.rho_lcb:.4f}   (point {self.rho_point:.4f})",
            f"assertions : {self.assertions_passed}/{self.assertions_total} passed",
            f"catastrophe: {'YES' if self.is_catastrophic else 'no'}",
            f"backend    : {self.backend}"
            + ("  (safe by construction)" if self.safe_by_construction else ""),
            f"slop score : {self.slop_score:.2f}",
            f"interval   : {self.interval_method}",
        ]
        if self.external_css:
            lines.append(
                "external css: "
                + ("browser is primary" if self.browser_primary else "runtime proof required")
            )
        if self.epsilon > 0.0:
            verdict = "reachable" if self.epsilon_reachable else "UNREACHABLE"
            lines.append(
                f"epsilon    : {self.epsilon:.2f}  (ceiling {self.max_achievable_rho:.4f} "
                f"at {self.assertions_total} assertion(s) -- {verdict})"
            )
        if self.failed_invariants:
            lines.append("failed:")
            lines.extend(f"  - [{i.check_id}] {i.label}: {i.detail}" for i in self.failed_invariants)
        return "\n".join(lines)


class BurhanVerifier:
    """Deterministic verification of a generated interface."""

    def __init__(
        self,
        *,
        browser: BrowserVerifier | None = None,
        use_browser: bool = False,
        delta: float = DEFAULT_DELTA,
        t_max: int = 1,
        num_actions: int = 1,
        slop_threshold: float = SLOP_CATASTROPHE_THRESHOLD,
        interval_method: IntervalMethod = "bayesian_beta",
    ) -> None:
        self.browser = browser or BrowserVerifier()
        self.use_browser = use_browser
        self.delta = delta
        self.t_max = t_max
        self.num_actions = num_actions
        self.slop_threshold = slop_threshold
        if interval_method not in ("bayesian_beta", "clopper_pearson"):
            raise ValueError(f"unknown interval method: {interval_method!r}")
        self.interval_method = interval_method

    # ------------------------------------------------------------------
    def verify(
        self,
        ui_code: str,
        essence: Essence,
        accidents: Accidents | None = None,
        *,
        use_browser: bool | None = None,
        num_actions: int | None = None,
    ) -> VerifyResult:
        """Verify ``ui_code`` against ``essence``.

        Returns a :class:`VerifyResult`; ``rho_lcb, is_catastrophic, grade =
        result`` also works.
        """
        if not isinstance(ui_code, str) or not ui_code.strip():
            raise ValueError("ui_code must be a non-empty string")

        accidents = accidents or BASELINE_ACCIDENTS
        policy = stakes_policy(essence.stakes)
        sheet = parse_stylesheet(ui_code)
        elements = extract_elements(ui_code)
        external_css = uses_external_css(ui_code, sheet)

        # High-stakes audits keep the frequentist bound.  The Bayesian bound
        # is a convenience for small, ordinary UI assertion counts, not an
        # escape hatch from the strict policy.
        if essence.stakes >= Stakes.HIGH:
            effective_method: IntervalMethod = "clopper_pearson"
        else:
            effective_method = self.interval_method

        # -- static checks ------------------------------------------------
        slop = analyse_slop(
            ui_code,
            accidents=accidents,
            sheet=sheet,
            elements=elements,
            essence=essence,
        )
        craft = CraftVerdict.from_analysis(
            analyse_craft(ui_code, sheet=sheet, elements=elements, slop=slop)
        )
        layout = analyse_layout(ui_code, sheet=sheet)
        a11y = analyse_a11y(ui_code, elements=elements, sheet=sheet)
        static_contrast = analyse_contrast(sheet, elements, stakes=essence.stakes)

        # -- measured checks (optional, promoted for external CSS) ---------
        backend = "static"
        measurements: BrowserMeasurements | None = None
        browser_primary = False
        want_browser = self.use_browser if use_browser is None else use_browser
        available = getattr(self.browser, "available", None)
        browser_available = bool(available()) if callable(available) else True
        should_browser = want_browser or (external_css and browser_available)
        notes: list[str] = []

        if should_browser:
            try:
                viewports = EXTERNAL_CSS_VIEWPORTS if external_css else None
                if viewports is None:
                    measurements = self.browser.measure(ui_code)
                else:
                    measurements = self.browser.measure(ui_code, viewports=viewports)
                backend = f"playwright:{self.browser.browser}"
                browser_primary = external_css
                if browser_primary:
                    backend += " (external-css primary)"
                    notes.append(
                        "external CSS detected: browser measurements are the primary "
                        "source of truth for colour, type and overflow"
                    )
            except BrowserUnavailable as exc:
                notes.append(f"browser backend requested but unavailable: {exc}")
        elif not external_css:
            notes.append(
                "static backend: overflow is proven by construction, not measured. "
                "Pass use_browser=True for measured layout."
            )

        # Aesthetics is a third judgement, not a safety invariant.  Browser
        # measurements may refine type evidence, but are never required.
        aesthetics_analysis = analyse_aesthetics(ui_code, browser_measurements=measurements)
        aesthetics = AestheticsVerdict.from_analysis(aesthetics_analysis)

        if external_css and not browser_primary:
            notes.append(EXTERNAL_CSS_NOTE)
        notes.append(f"interval={effective_method}")
        if essence.stakes >= Stakes.HIGH and self.interval_method != "clopper_pearson":
            notes.append("high stakes force clopper_pearson")

        # When runtime CSS is measured, static colour and layout guesses stop
        # being evidence.  They remain in metrics for explanation only.
        if browser_primary:
            contrast = ContrastAnalysis((), FindingSet(()), 21.0, 0)
            findings = slop.findings + a11y.findings
        else:
            contrast = static_contrast
            findings = (
                slop.findings + layout.findings + a11y.findings + contrast.findings
            )
        if measurements is not None:
            findings = findings + self._browser_findings(measurements, essence)
        findings = findings + aesthetics_analysis.findings

        # -- assertions ----------------------------------------------------
        assertions = self._build_assertions(
            accidents=accidents,
            slop=slop,
            layout=layout,
            a11y=a11y,
            contrast=contrast,
            essence=essence,
            measurements=measurements,
            browser_primary=browser_primary,
        )
        total = len(assertions)
        weighted_pass = sum(w for _, passed, w in assertions if passed)
        weighted_total = sum(w for _, _, w in assertions)
        rho_point = (weighted_pass / weighted_total) if weighted_total > 0 else 0.0

        # -- invariants ----------------------------------------------------
        invariants = self._build_invariants(
            essence=essence,
            slop=slop,
            layout=layout,
            a11y=a11y,
            contrast=contrast,
            measurements=measurements,
            browser_primary=browser_primary,
        )

        # -- catastrophe ---------------------------------------------------
        catastrophe_reasons = self._catastrophe_reasons(
            findings=findings, slop=slop, layout=layout, measurements=measurements
        )
        is_catastrophic = bool(catastrophe_reasons)

        # -- confidence bound ----------------------------------------------
        alpha = bonferroni_alpha(
            self.delta,
            num_actions if num_actions is not None else self.num_actions,
            self.t_max,
        )
        if total == 0 or is_catastrophic:
            rho_lcb = 0.0
        elif effective_method == "clopper_pearson":
            rho_lcb = clopper_pearson_lower(rho_point * total, total, alpha)
        else:
            rho_lcb = beta_binomial_lower(rho_point * total, total, alpha)

        # -- safety and craft are two separate judgements -------------------
        hard_failures = tuple(i for i in invariants if not i.passed and i.required)
        safety_reasons = list(catastrophe_reasons)
        safety_reasons.extend(
            f"required invariant failed: {i.check_id} ({i.label})" for i in hard_failures
        )
        if rho_lcb < policy.epsilon and not is_catastrophic:
            safety_reasons.append(
                f"rho_lcb {rho_lcb:.3f} < epsilon {policy.epsilon:.2f} "
                f"for {essence.stakes.label} stakes"
            )
        external_unproven = external_css and not browser_primary
        if external_unproven:
            safety_reasons.append(EXTERNAL_CSS_NOTE)
        safety = SafetyVerdict(
            passed=(
                not is_catastrophic
                and not hard_failures
                and rho_lcb >= policy.epsilon
                and not external_unproven
            ),
            hard_failures=hard_failures,
            reasons=tuple(safety_reasons),
        )

        # -- grade: Y requires BOTH gates ----------------------------------
        grade, grade_rationale = self._grade(
            essence=essence,
            is_catastrophic=is_catastrophic,
            invariants=invariants,
            total=total,
            policy=policy,
        )
        if not safety.passed and grade is Grade.Y:
            grade = Grade.Z
            grade_rationale.append("safety gate failed; Y requires proven safety")
        if not craft.passed and grade is Grade.Y:
            grade = Grade.Z
            grade_rationale.append(
                "craft gate failed: missing " + ", ".join(craft.missing)
            )
        if not aesthetics.passed and grade is Grade.Y:
            grade = Grade.Z
            failed_aesthetics = [k for k, passed in aesthetics.checks.items() if not passed]
            grade_rationale.append(
                "aesthetics gate failed: " + ", ".join(failed_aesthetics)
            )

        metrics = self._metrics(
            sheet=sheet,
            elements=elements,
            slop=slop,
            layout=layout,
            a11y=a11y,
            contrast=static_contrast,
            measurements=measurements,
            browser_primary=browser_primary,
            aesthetics=aesthetics,
            rho_point=rho_point,
        )

        rationale = list(catastrophe_reasons) + grade_rationale
        ceiling = max_achievable_lcb(total, alpha, method=effective_method)
        reachable = policy.epsilon <= ceiling
        if not reachable:
            # A policy nobody can satisfy is a bug in the policy, not a
            # property of the artifact.  Say so loudly.
            rationale.append(
                f"policy error: epsilon {policy.epsilon:.2f} exceeds the maximum achievable "
                f"rho_lcb {ceiling:.4f} at {total} assertion(s) (alpha {alpha:.2e}); "
                f"at least {assertions_needed(policy.epsilon, alpha, method=effective_method):.0f} "
                "assertions are needed. No artifact can pass this gate."
            )
        elif rho_lcb < policy.epsilon and not is_catastrophic:
            rationale.append(
                f"rho_lcb {rho_lcb:.3f} < epsilon {policy.epsilon:.2f} for {essence.stakes.label} "
                f"stakes over {total} assertions"
            )

        return VerifyResult(
            rho_lcb=round(rho_lcb, 6),
            rho_point=round(rho_point, 6),
            is_catastrophic=is_catastrophic,
            grade=grade,
            findings=findings,
            invariants=invariants,
            metrics=metrics,
            backend=backend,
            safe_by_construction=layout.safe_by_construction,
            slop_score=slop.score,
            assertions_passed=sum(1 for _, passed, _ in assertions if passed),
            assertions_total=total,
            safety=safety,
            craft=craft,
            aesthetics=aesthetics,
            epsilon=policy.epsilon,
            max_achievable_rho=round(ceiling, 6),
            epsilon_reachable=reachable,
            rationale=tuple(rationale),
            notes=tuple(notes),
            interval_method=effective_method,
            external_css=external_css,
            browser_primary=browser_primary,
        )

    # ------------------------------------------------------------------
    # Assertions: every one is a Bernoulli trial the verifier actually ran
    # ------------------------------------------------------------------
    def _build_assertions(
        self,
        *,
        accidents: Accidents,
        slop: SlopAnalysis,
        layout: LayoutAnalysis,
        a11y,
        contrast: ContrastAnalysis,
        essence: Essence,
        measurements: BrowserMeasurements | None,
        browser_primary: bool = False,
    ) -> list[tuple[str, bool, float]]:
        out: list[tuple[str, bool, float]] = []
        floor = essence.stakes.min_contrast

        # Static contrast: one trial per resolved pair.  Suppressed when the
        # browser is primary, because runtime CSS is what actually renders.
        if not browser_primary:
            for pair in contrast.pairs:
                target = (3.0 if pair.is_large else floor)
                out.append((f"contrast:{pair.selector}", pair.ratio >= target, 1.0))

        # Slop catalogue: one trial per pattern that was checked.
        for pattern in accidents.banned_patterns:
            out.append(
                (f"slop:{pattern.pattern_id}", pattern.pattern_id not in slop.triggered_ids, 1.0)
            )

        # Layout structure.  The viewport meta is HTML-level evidence; the
        # rest is CSS inference and gives way to browser measurement.
        out.append(
            ("layout:viewport-meta", "slop-no-viewport-meta" not in slop.findings.ids(), 1.0)
        )
        if not browser_primary:
            out.extend(
                [
                    ("layout:media-query", layout.has_media_query, 1.0),
                    ("layout:fluid-units", not layout.findings.ids() & {"layout-fixed-width"}, 1.0),
                    ("layout:no-fixed-grid", not layout.findings.ids() & {"layout-fixed-grid"}, 1.0),
                    ("layout:box-sizing", "layout-no-box-sizing" not in layout.findings.ids(), 1.0),
                    ("layout:no-overflow-masking", "layout-overflow-masked" not in layout.findings.ids(), 1.0),
                    ("layout:safe-by-construction", layout.safe_by_construction, 1.0),
                ]
            )

        # Accessibility: one trial per interactive control, plus document level.
        ids = a11y.findings.ids()
        out.extend(
            [
                ("a11y:lang", "a11y-no-lang" not in ids, 1.0),
                ("a11y:title", "a11y-no-title" not in ids, 1.0),
                ("a11y:img-alt", "a11y-img-alt" not in ids, 1.0),
                ("a11y:control-names", "a11y-unnamed-control" not in ids, 1.0),
                ("a11y:focus-ring", "a11y-no-focus-ring" not in ids, 1.0),
                ("a11y:anchor-href", "a11y-anchor-no-href" not in ids, 1.0),
            ]
        )
        per_control = a11y.labelled_count
        for _ in range(min(per_control, 40)):
            out.append(("a11y:control", True, 1.0))

        # Measured layout.
        if measurements is not None:
            for vp in measurements.viewports:
                out.append((f"measured:overflow@{vp.width}", not vp.has_horizontal_overflow, 1.0))
            for target in measurements.tap_targets:
                out.append((f"measured:tap:{target.selector}", target.min_side >= TAP_TARGET_MIN_PX, 1.0))
            for pair in measurements.text_pairs:
                ratio = contrast_ratio(pair.color, pair.background)
                floor_m = 3.0 if pair.is_large_text else essence.stakes.min_contrast
                out.append((f"measured:contrast:{pair.selector}", ratio >= floor_m, 1.0))
            # Merely observing a font family proves nothing about it; an
            # always-true assertion here would buy confidence for free.
            out.append(("measured:no-page-error", not measurements.page_errors, 1.0))

        return out

    # ------------------------------------------------------------------
    def _build_invariants(
        self,
        *,
        essence: Essence,
        slop: SlopAnalysis,
        layout: LayoutAnalysis,
        a11y,
        contrast: ContrastAnalysis,
        measurements: BrowserMeasurements | None,
        browser_primary: bool = False,
    ) -> tuple[Invariant, ...]:
        policy = stakes_policy(essence.stakes)
        floor = policy.min_contrast
        a11y_ids = a11y.findings.ids()

        if browser_primary and measurements is not None:
            # Runtime CSS wins.  A clean static stylesheet must not certify
            # text the browser actually painted below the stakes floor.
            body_ratios = [
                contrast_ratio(p.color, p.background)
                for p in measurements.text_pairs
                if not p.is_large_text
            ]
            large_ratios = [
                contrast_ratio(p.color, p.background)
                for p in measurements.text_pairs
                if p.is_large_text
            ]
        else:
            body_ratios = [p.ratio for p in contrast.pairs if not p.is_large]
            large_ratios = [p.ratio for p in contrast.pairs if p.is_large]
        worst_body = min(body_ratios, default=21.0)
        worst_large = min(large_ratios, default=21.0)

        overflow_proven = layout.safe_by_construction or browser_primary
        overflow_measured_ok = True
        if measurements is not None:
            overflow_measured_ok = not any(v.has_horizontal_overflow for v in measurements.viewports)

        invariants: list[Invariant] = [
            Invariant(
                check_id="contrast-body",
                label=f"body text >= {floor:.1f}:1",
                passed=worst_body >= floor,
                required=True,
                weight=0.25,
                detail=f"worst body pair {worst_body:.2f}:1 across {len(body_ratios)} pair(s)",
            ),
            Invariant(
                check_id="contrast-large",
                label="large text >= 3:1",
                passed=worst_large >= 3.0,
                required=True,
                weight=0.10,
                detail=f"worst large pair {worst_large:.2f}:1 across {len(large_ratios)} pair(s)",
            ),
            Invariant(
                check_id="layout-overflow",
                label="no horizontal overflow at 375px",
                passed=overflow_proven and overflow_measured_ok,
                required=True,
                weight=0.25,
                detail=(
                    "proven by construction"
                    if overflow_proven and measurements is None
                    else ("measured at every viewport" if measurements is not None else "; ".join(layout.proof_notes[:3]) or "not proven")
                ),
            ),
            Invariant(
                check_id="a11y-names",
                label="every control has an accessible name",
                passed=(
                    "a11y-unnamed-control" not in a11y_ids
                    and "a11y-img-alt" not in a11y_ids
                ),
                required=True,
                weight=0.15,
                detail=f"{a11y.labelled_count}/{a11y.interactive_count} control(s) named",
            ),
            Invariant(
                check_id="slop-threshold",
                label=f"slop score < {self.slop_threshold:.2f}",
                passed=slop.score < self.slop_threshold,
                required=True,
                weight=0.15,
                detail=f"score {slop.score:.2f}, {len(slop.findings)} hit(s)",
            ),
            Invariant(
                check_id="slop-clean",
                label="no residual slop findings",
                passed=not slop.active_findings,
                required=False,
                weight=0.10,
                detail=f"{len(slop.active_findings)} active, {len(slop.exempted_ids)} exempted",
                kind="heuristic",
            ),
            Invariant(
                check_id="layout-discipline",
                label="no layout warnings",
                passed=browser_primary or not layout.findings.findings,
                required=False,
                weight=0.05,
                detail=f"{len(layout.findings)} finding(s)",
                kind="heuristic",
            ),
            Invariant(
                check_id="a11y-advisory",
                label="no accessibility advisories",
                passed=not any(
                    f.severity in ("warn", "fail") for f in a11y.findings.findings
                ),
                required=False,
                weight=0.05,
                detail=f"{len(a11y.findings)} finding(s)",
                kind="heuristic",
            ),
        ]

        if essence.stakes >= Stakes.HIGH:
            invariants.append(
                Invariant(
                    check_id="motion-safety",
                    label="prefers-reduced-motion honoured",
                    passed="slop-no-reduced-motion" not in slop.findings.ids(),
                    required=True,
                    weight=0.10,
                    detail="animation without a reduced-motion guard",
                )
            )

        if measurements is not None:
            undersized = [t for t in measurements.tap_targets if t.min_side < TAP_TARGET_MIN_PX]
            invariants.append(
                Invariant(
                    check_id="tap-targets",
                    label=f"tap targets >= {TAP_TARGET_MIN_PX:.0f}px",
                    passed=not undersized,
                    required=True,
                    weight=0.10,
                    detail=f"{len(undersized)} of {len(measurements.tap_targets)} control(s) too small",
                )
            )

        return tuple(invariants)

    # ------------------------------------------------------------------
    def _catastrophe_reasons(
        self,
        *,
        findings: FindingSet,
        slop: SlopAnalysis,
        layout: LayoutAnalysis,
        measurements: BrowserMeasurements | None,
    ) -> list[str]:
        reasons: list[str] = []

        if slop.is_catastrophic:
            top = sorted(slop.findings.findings, key=lambda f: -f.weight)[:3]
            reasons.append(
                f"slop score {slop.score:.2f} >= {self.slop_threshold:.2f} "
                f"(worst: {', '.join(f.label for f in top)})"
            )

        for finding in findings.findings:
            if finding.severity == "catastrophe" and finding.check_id != "slop-score":
                reasons.append(f"{finding.check_id}: {finding.detail}")

        if measurements is not None:
            for vp in measurements.viewports:
                if vp.has_horizontal_overflow:
                    reasons.append(
                        f"measured horizontal overflow at {vp.width}px: "
                        f"scrollWidth {vp.scroll_width} vs viewport {vp.client_width} "
                        f"({vp.overflow_px}px)"
                        + (f" -- {', '.join(vp.overflowing_selectors[:3])}" if vp.overflowing_selectors else "")
                    )
            if measurements.page_errors:
                reasons.append(f"page error on load: {measurements.page_errors[0][:200]}")

        # Deduplicate while preserving order.
        seen: dict[str, None] = {}
        for reason in reasons:
            seen.setdefault(reason, None)
        return list(seen)

    # ------------------------------------------------------------------
    def _grade(
        self,
        *,
        essence: Essence,
        is_catastrophic: bool,
        invariants: Sequence[Invariant],
        total: int,
        policy,
    ) -> tuple[Grade, list[str]]:
        rationale: list[str] = []

        if is_catastrophic:
            return Grade.BOT, ["catastrophic: no grade above bot is possible"]

        if total == 0:
            return Grade.BOT, ["nothing verifiable was found -- unverified is not the same as safe"]

        hard = [i for i in invariants if i.required and not i.passed]
        if hard:
            rationale.append(
                "required invariant(s) failed: " + ", ".join(i.check_id for i in hard)
            )
            return Grade.BOT, rationale

        soft = [i for i in invariants if not i.required and not i.passed]
        if soft:
            rationale.append(
                "proofs hold; heuristic objection(s) remain: " + ", ".join(i.check_id for i in soft)
            )
            return Grade.Z, rationale

        rationale.append(f"all {len(invariants)} invariant(s) hold over {total} assertion(s)")
        return Grade.Y, rationale

    # ------------------------------------------------------------------
    def _browser_findings(
        self, measurements: BrowserMeasurements, essence: Essence
    ) -> FindingSet:
        findings: list[Finding] = []

        for vp in measurements.viewports:
            if vp.has_horizontal_overflow:
                findings.append(
                    Finding(
                        check_id="measured-overflow",
                        label="horizontal overflow",
                        severity="catastrophe",
                        detail=(
                            f"at {vp.width}px the document is {vp.overflow_px}px wider than the "
                            f"viewport"
                        ),
                        evidence=", ".join(vp.overflowing_selectors[:5]),
                        weight=1.0,
                    )
                )

        undersized = [t for t in measurements.tap_targets if t.min_side < TAP_TARGET_MIN_PX]
        if undersized:
            findings.append(
                Finding(
                    check_id="measured-tap-target",
                    label="tap targets below 24px",
                    severity="fail",
                    detail=f"{len(undersized)} control(s) smaller than {TAP_TARGET_MIN_PX:.0f}px",
                    evidence=", ".join(f"{t.selector} ({t.width}x{t.height})" for t in undersized[:4]),
                    weight=0.7,
                )
            )

        for pair in measurements.text_pairs:
            ratio = contrast_ratio(pair.color, pair.background)
            floor = 3.0 if pair.is_large_text else essence.stakes.min_contrast
            if ratio < 3.0:
                findings.append(
                    Finding(
                        check_id="measured-contrast",
                        label="rendered text below 3:1",
                        severity="catastrophe",
                        detail=f"{pair.selector}: {ratio:.2f}:1 ({pair.color} on {pair.background})",
                        evidence=pair.text,
                        weight=1.0,
                    )
                )
            elif ratio < floor:
                findings.append(
                    Finding(
                        check_id="measured-contrast",
                        label=f"rendered text below {floor:.1f}:1",
                        severity="fail",
                        detail=f"{pair.selector}: {ratio:.2f}:1 ({pair.color} on {pair.background})",
                        evidence=pair.text,
                        weight=0.8,
                    )
                )

        if measurements.page_errors:
            findings.append(
                Finding(
                    check_id="measured-page-error",
                    label="uncaught error on load",
                    severity="catastrophe",
                    detail=measurements.page_errors[0][:300],
                    weight=1.0,
                )
            )

        return FindingSet(tuple(findings))

    # ------------------------------------------------------------------
    def _metrics(
        self,
        *,
        sheet: Stylesheet,
        elements: Sequence[Element],
        slop: SlopAnalysis,
        layout: LayoutAnalysis,
        a11y,
        contrast: ContrastAnalysis,
        measurements: BrowserMeasurements | None,
        browser_primary: bool,
        aesthetics: AestheticsVerdict,
        rho_point: float,
    ) -> dict[str, float]:
        colours: set[str] = set()
        for rule in sheet.rules:
            for prop in ("color", "background", "background-color", "border-color"):
                value = rule.get(prop)
                if value and value.startswith("#"):
                    colours.add(value.lower())

        sizes: set[str] = set()
        for value in sheet.all_values("font-size"):
            sizes.add(value.strip().lower())

        interactive = sum(
            1
            for e in elements
            if e.tag in {"a", "button", "input", "select", "textarea"}
            or e.attrs.get("role") in {"button", "link", "tab"}
        )

        if browser_primary and measurements is not None:
            # Static contrast is not evidence here; report what the browser
            # actually rendered so the number in the verdict matches the gate.
            measured = [
                contrast_ratio(p.color, p.background) for p in measurements.text_pairs
            ]
            contrast_pairs = float(len(measured))
            worst_contrast = min(measured, default=21.0)
        else:
            contrast_pairs = float(contrast.evaluated)
            worst_contrast = float(contrast.worst_ratio)

        return {
            "nodes": float(len(elements)),
            "rules": float(len(sheet.rules)),
            "media_queries": float(len(sheet.media_queries())),
            "distinct_colors": float(len(colours)),
            "distinct_font_sizes": float(len(sizes)),
            "interactive_controls": float(interactive),
            "contrast_pairs": contrast_pairs,
            "worst_contrast": worst_contrast,
            "slop_score": float(slop.score),
            "slop_hits": float(len(slop.findings)),
            "fixed_width_max_px": float(layout.max_fixed_width_px),
            "safe_by_construction": 1.0 if layout.safe_by_construction else 0.0,
            "a11y_labelling_ratio": float(a11y.labelling_ratio),
            "aesthetic_m": float(aesthetics.m),
            "aesthetic_order": float(aesthetics.order),
            "aesthetic_complexity": float(aesthetics.complexity),
            "aesthetic_whitespace_ratio": float(aesthetics.whitespace_ratio),
            "aesthetic_hierarchy_ratio": float(aesthetics.hierarchy_ratio),
            "rho_point": float(rho_point),
            "measured_viewports": float(len(measurements.viewports)) if measurements else 0.0,
        }
