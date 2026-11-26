"""A small, honest CSS/HTML reader.

This is not a browser.  It is a parser precise enough to answer the questions
the verifier actually asks: which colour sits on which field, which widths
are fixed, which declarations exist at all.  Anything that genuinely requires
layout -- measured overflow, computed styles after cascade -- belongs to the
optional Playwright backend, and pretending otherwise here would make the
layer's claims dishonest.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Iterator, Mapping, Sequence

__all__ = [
    "Declaration",
    "Rule",
    "Stylesheet",
    "Element",
    "parse_stylesheet",
    "extract_elements",
    "strip_comments",
]


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Declaration:
    prop: str
    value: str
    important: bool = False


@dataclass(frozen=True, slots=True)
class Rule:
    selector: str
    declarations: tuple[Declaration, ...]
    media: str | None = None
    order: int = 0

    def get(self, prop: str) -> str | None:
        for decl in reversed(self.declarations):
            if decl.prop == prop:
                return decl.value
        return None

    def has(self, prop: str) -> bool:
        return any(d.prop == prop for d in self.declarations)

    @property
    def is_media_query(self) -> bool:
        return self.media is not None


@dataclass(frozen=True, slots=True)
class Stylesheet:
    rules: tuple[Rule, ...]
    variables: Mapping[str, str] = field(default_factory=dict)
    raw: str = ""
    at_rules: tuple[str, ...] = ()

    def rules_for(self, prop: str) -> tuple[Rule, ...]:
        return tuple(r for r in self.rules if r.has(prop))

    def all_values(self, prop: str) -> tuple[str, ...]:
        return tuple(v for r in self.rules if (v := r.get(prop)) is not None)

    def media_queries(self) -> tuple[str, ...]:
        return tuple(r.media for r in self.rules if r.media)

    def resolve_var(self, value: str, _depth: int = 0) -> str:
        """Substitute ``var(--x)`` from ``:root`` declarations."""
        if _depth > 8 or "var(" not in value:
            return value

        def repl(match: re.Match[str]) -> str:
            name = match.group(1).strip()
            fallback = match.group(2)
            resolved = self.variables.get(name)
            if resolved is None:
                return fallback.strip() if fallback else ""
            return self.resolve_var(resolved, _depth + 1)

        pattern = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^)]*))?\)")
        return pattern.sub(repl, value)


@dataclass(frozen=True, slots=True)
class Element:
    tag: str
    attrs: Mapping[str, str]
    text: str
    index: int

    @property
    def classes(self) -> tuple[str, ...]:
        return tuple(self.attrs.get("class", "").split())

    @property
    def inline_style(self) -> str:
        return self.attrs.get("style", "")


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.DOTALL | re.IGNORECASE)
_ATRULE_RE = re.compile(r"@([\w-]+)")


def strip_comments(text: str) -> str:
    return _COMMENT_RE.sub("", text)


def _split_declarations(body: str) -> tuple[Declaration, ...]:
    """Split a declaration block on ``;`` that is not inside parens/quotes."""
    parts: list[str] = []
    depth = 0
    quote: str | None = None
    buf: list[str] = []

    for ch in body:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            buf.append(ch)
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == ";" and depth == 0:
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    if buf:
        parts.append("".join(buf))

    declarations: list[Declaration] = []
    for part in parts:
        if ":" not in part:
            continue
        prop, _, value = part.partition(":")
        prop = prop.strip().lower()
        value = value.strip()
        if not prop or not value:
            continue
        important = "!important" in value.lower()
        if important:
            value = re.sub(r"\s*!important\s*", "", value, flags=re.IGNORECASE).strip()
        declarations.append(Declaration(prop, value, important))
    return tuple(declarations)


def _walk_blocks(
    css: str,
    *,
    media: str | None,
    order_start: int,
    out: list[Rule],
    at_rules: list[str],
) -> int:
    """Recursively consume ``selector { ... }`` blocks, honouring @media."""
    i = 0
    n = len(css)
    order = order_start

    while i < n:
        brace = css.find("{", i)
        if brace == -1:
            break
        prelude = css[i:brace].strip()

        # Find the matching close brace.
        depth = 1
        j = brace + 1
        quote: str | None = None
        while j < n and depth > 0:
            ch = css[j]
            if quote:
                if ch == quote:
                    quote = None
            elif ch in "\"'":
                quote = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1
        body = css[brace + 1 : j - 1]

        if prelude.startswith("@"):
            name_match = _ATRULE_RE.match(prelude)
            name = name_match.group(1).lower() if name_match else "unknown"
            at_rules.append(prelude)
            if name == "media":
                condition = prelude[len("@media") :].strip()
                order = _walk_blocks(
                    body, media=condition, order_start=order, out=out, at_rules=at_rules
                )
            # @font-face / @keyframes / @supports bodies are not style rules.
        elif prelude:
            for selector in _split_selectors(prelude):
                out.append(
                    Rule(
                        selector=selector,
                        declarations=_split_declarations(body),
                        media=media,
                        order=order,
                    )
                )
                order += 1

        i = j

    return order


def _split_selectors(prelude: str) -> tuple[str, ...]:
    """Split a selector list on commas at depth 0."""
    out: list[str] = []
    depth = 0
    buf: list[str] = []
    for ch in prelude:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            out.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    if buf:
        out.append("".join(buf).strip())
    return tuple(s for s in out if s)


_VAR_DECL_RE = re.compile(r"(--[\w-]+)\s*:\s*([^;]+)")


def parse_stylesheet(html_or_css: str) -> Stylesheet:
    """Parse every ``<style>`` block (or a bare stylesheet)."""
    blocks = _STYLE_BLOCK_RE.findall(html_or_css)
    css = "\n".join(blocks) if blocks else html_or_css
    css = strip_comments(css)

    rules: list[Rule] = []
    at_rules: list[str] = []
    _walk_blocks(css, media=None, order_start=0, out=rules, at_rules=at_rules)

    # Collect custom properties from any rule that declares them.
    variables: dict[str, str] = {}
    for rule in rules:
        for decl in rule.declarations:
            if decl.prop.startswith("--"):
                variables[decl.prop] = decl.value

    sheet = Stylesheet(rules=tuple(rules), variables=variables, raw=css, at_rules=tuple(at_rules))

    # One resolution pass so callers never see a raw var().
    resolved_rules = tuple(
        Rule(
            selector=r.selector,
            declarations=tuple(
                Declaration(d.prop, sheet.resolve_var(d.value), d.important) for d in r.declarations
            ),
            media=r.media,
            order=r.order,
        )
        for r in rules
    )
    return Stylesheet(
        rules=resolved_rules,
        variables={k: sheet.resolve_var(v) for k, v in variables.items()},
        raw=css,
        at_rules=tuple(at_rules),
    )


_TAG_RE = re.compile(r"<([a-zA-Z][\w:-]*)((?:\s+[^<>]*?)?)\s*/?>", re.DOTALL)
_ATTR_RE = re.compile(r"([:\w-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))")
_VOID_TAGS = frozenset(
    "area base br col embed hr img input link meta param source track wbr".split()
)


def extract_elements(html: str) -> tuple[Element, ...]:
    """A flat element list with the text that immediately follows each tag."""
    elements: list[Element] = []
    matches = list(_TAG_RE.finditer(html))

    for idx, match in enumerate(matches):
        tag = match.group(1).lower()
        raw_attrs = match.group(2) or ""
        attrs: dict[str, str] = {}
        for am in _ATTR_RE.finditer(raw_attrs):
            key = am.group(1).lower()
            value = am.group(2) if am.group(2) is not None else (
                am.group(3) if am.group(3) is not None else (am.group(4) or "")
            )
            attrs[key] = value

        text = ""
        if tag not in _VOID_TAGS:
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(html)
            text = re.sub(r"<[^>]+>", " ", html[start:end])
            text = re.sub(r"\s+", " ", text).strip()

        elements.append(Element(tag=tag, attrs=attrs, text=text, index=idx))

    return tuple(elements)


def inline_declarations(style: str) -> tuple[Declaration, ...]:
    return _split_declarations(style)
