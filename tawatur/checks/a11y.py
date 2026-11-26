"""Accessibility invariants that can be decided from source.

These are the ones with no layout dependency: a missing ``alt`` is missing
whether the viewport is 375px or 1440px.  Measured checks -- tap target size,
focus order after layout, overlap -- belong to the browser backend.
"""

from __future__ import annotations

import re
from typing import Sequence

from ..findings import Finding, FindingSet
from .css import Element, Stylesheet, extract_elements, parse_stylesheet

__all__ = ["analyse_a11y", "A11yAnalysis"]

_FOCUSABLE_TAGS = frozenset({"a", "button", "input", "select", "textarea", "summary"})
_HEADING_ORDER = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}


class A11yAnalysis:
    __slots__ = ("findings", "interactive_count", "labelled_count")

    def __init__(self, findings: FindingSet, interactive_count: int, labelled_count: int) -> None:
        self.findings = findings
        self.interactive_count = interactive_count
        self.labelled_count = labelled_count

    @property
    def labelling_ratio(self) -> float:
        if self.interactive_count == 0:
            return 1.0
        return self.labelled_count / self.interactive_count


def _has_accessible_name(el: Element, label_targets: set[str]) -> bool:
    if el.attrs.get("aria-label", "").strip():
        return True
    if el.attrs.get("aria-labelledby", "").strip():
        return True
    if el.attrs.get("title", "").strip():
        return True
    if el.text.strip():
        return True
    el_id = el.attrs.get("id")
    if el_id and el_id in label_targets:
        return True
    # An input with a visible associated label is usually fine; a bare
    # placeholder is not a label, so it does not count here.
    return False


def analyse_a11y(
    source: str,
    *,
    elements: Sequence[Element] | None = None,
    sheet: Stylesheet | None = None,
) -> A11yAnalysis:
    elements = tuple(elements) if elements is not None else extract_elements(source)
    sheet = sheet if sheet is not None else parse_stylesheet(source)
    findings: list[Finding] = []

    label_targets = {
        el.attrs.get("for", "") for el in elements if el.tag == "label" and el.attrs.get("for")
    }

    # -- document language ------------------------------------------------
    html_tag = next((e for e in elements if e.tag == "html"), None)
    if html_tag is not None and not html_tag.attrs.get("lang", "").strip():
        findings.append(
            Finding(
                check_id="a11y-no-lang",
                label="<html> has no lang attribute",
                severity="fail",
                detail="screen readers cannot choose a pronunciation set without a document language",
                weight=0.6,
            )
        )

    # -- title -------------------------------------------------------------
    if not any(e.tag == "title" for e in elements) and "<title" not in source.lower():
        findings.append(
            Finding(
                check_id="a11y-no-title",
                label="document has no <title>",
                severity="warn",
                detail="the tab, the bookmark, and the screen-reader announcement all read from <title>",
                weight=0.4,
            )
        )

    # -- images ------------------------------------------------------------
    unlabelled_images = [
        e for e in elements if e.tag == "img" and "alt" not in e.attrs
    ]
    if unlabelled_images:
        findings.append(
            Finding(
                check_id="a11y-img-alt",
                label="images without alt",
                severity="fail",
                detail=f"{len(unlabelled_images)} <img> element(s) carry no alt attribute",
                evidence=", ".join(e.attrs.get("src", "(inline)") for e in unlabelled_images[:4]),
                weight=0.8,
            )
        )

    # -- interactive elements ---------------------------------------------
    interactive = [
        e
        for e in elements
        if e.tag in _FOCUSABLE_TAGS or e.attrs.get("role") in {"button", "link", "checkbox", "tab"}
    ]
    unlabelled = [
        e
        for e in interactive
        if e.tag not in {"input"} and not _has_accessible_name(e, label_targets)
    ]
    inputs_unlabelled = [
        e
        for e in elements
        if e.tag in {"input", "select", "textarea"}
        and e.attrs.get("type", "").lower() not in {"hidden", "submit", "button", "reset"}
        and not _has_accessible_name(e, label_targets)
    ]
    if unlabelled or inputs_unlabelled:
        total = len(unlabelled) + len(inputs_unlabelled)
        findings.append(
            Finding(
                check_id="a11y-unnamed-control",
                label="interactive elements with no accessible name",
                severity="fail",
                detail=f"{total} control(s) cannot be announced -- an icon-only button is a button with no name",
                evidence=", ".join(
                    f"<{e.tag}{(' role=' + e.attrs['role']) if e.attrs.get('role') else ''}>"
                    for e in (unlabelled + inputs_unlabelled)[:5]
                ),
                weight=0.9,
            )
        )

    # -- anchors without href ---------------------------------------------
    dead_anchors = [e for e in elements if e.tag == "a" and "href" not in e.attrs]
    if dead_anchors:
        findings.append(
            Finding(
                check_id="a11y-anchor-no-href",
                label="anchors without href",
                severity="warn",
                detail=f"{len(dead_anchors)} <a> element(s) are not focusable because they have no href",
                weight=0.4,
            )
        )

    # -- click handlers on non-interactive elements -----------------------
    clickable_divs = [
        e
        for e in elements
        if e.tag in {"div", "span", "li"}
        and ("onclick" in e.attrs)
        and e.attrs.get("role") not in {"button", "link"}
    ]
    if clickable_divs:
        findings.append(
            Finding(
                check_id="a11y-clickable-div",
                label="click handler on a non-interactive element",
                severity="fail",
                detail=(
                    f"{len(clickable_divs)} element(s) use onclick on a div/span without role or "
                    "tabindex -- reachable by mouse only"
                ),
                weight=0.7,
            )
        )

    # -- positive tabindex -------------------------------------------------
    positive = [e for e in elements if re.fullmatch(r"[1-9]\d*", e.attrs.get("tabindex", ""))]
    if positive:
        findings.append(
            Finding(
                check_id="a11y-positive-tabindex",
                label="positive tabindex",
                severity="warn",
                detail=f"{len(positive)} element(s) override tab order with a positive tabindex",
                weight=0.4,
            )
        )

    # -- heading order -----------------------------------------------------
    headings = [(e.index, _HEADING_ORDER[e.tag]) for e in elements if e.tag in _HEADING_ORDER]
    if headings:
        if headings[0][1] != 1:
            findings.append(
                Finding(
                    check_id="a11y-first-heading",
                    label="first heading is not h1",
                    severity="warn",
                    detail=f"the document starts at h{headings[0][1]}",
                    weight=0.3,
                )
            )
        for (_, prev), (_, curr) in zip(headings, headings[1:]):
            if curr > prev + 1:
                findings.append(
                    Finding(
                        check_id="a11y-heading-skip",
                        label="heading level skipped",
                        severity="warn",
                        detail=f"h{prev} followed by h{curr} -- the outline has a hole in it",
                        weight=0.3,
                    )
                )
                break

    # -- focus visibility --------------------------------------------------
    # Document-level matching is not enough: one `:focus-visible { outline }`
    # rule anywhere would excuse an `a:focus { outline: none }` elsewhere, and
    # the more specific rule is exactly the one that wins the cascade.
    for rule in sheet.rules:
        selector = rule.selector.strip().lower()
        is_focus = ":focus" in selector
        is_universal = selector in {"*", "*, *::before, *::after", "*,*::before,*::after"}
        if not (is_focus or is_universal):
            continue

        outline = (rule.get("outline") or "").strip().lower()
        outline_width = (rule.get("outline-width") or "").strip().lower()
        suppresses = bool(
            re.fullmatch(r"(?:none|0|0px)", outline)
            or outline_width in {"0", "0px"}
        )
        if not suppresses:
            continue

        # A visible replacement declared in the *same* rule is the accepted
        # pattern (`outline: none` + `box-shadow` ring).
        replaced = any(
            (rule.get(value) or "").strip().lower() not in {"", "none", "0"}
            for value in ("box-shadow", "border", "border-color", "background", "background-color")
        )
        if replaced:
            continue

        findings.append(
            Finding(
                check_id="a11y-no-focus-ring",
                label="focus ring removed and not replaced",
                severity="fail",
                detail=(
                    f"{rule.selector!r} suppresses the outline without declaring a "
                    "visible replacement in the same rule"
                ),
                evidence=f"{rule.selector} {{ outline: {outline or outline_width} }}",
                weight=0.7,
            )
        )
        break

    labelled = len(interactive) + len(inputs_unlabelled) - len(unlabelled) - len(inputs_unlabelled)
    return A11yAnalysis(
        findings=FindingSet(tuple(findings)),
        interactive_count=len(interactive) + len(inputs_unlabelled),
        labelled_count=max(0, labelled),
    )
