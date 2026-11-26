"""Findings: the only currency the verifier trades in.

A finding is a fact plus a judgement about that fact.  Keeping them separate
matters: ``#767676 on #ffffff is 4.54:1`` is a fact; ``that is acceptable`` is
a judgement the lattice grades.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Sequence

__all__ = ["Severity", "Finding", "FindingSet", "SEVERITY_ORDER"]

Severity = Literal["info", "warn", "fail", "catastrophe"]

SEVERITY_ORDER: dict[str, int] = {"info": 0, "warn": 1, "fail": 2, "catastrophe": 3}


@dataclass(frozen=True, slots=True)
class Finding:
    check_id: str
    label: str
    severity: Severity
    detail: str
    evidence: str | None = None
    weight: float = 1.0
    check_class: Literal["proof", "heuristic", "analogy"] = "proof"

    @property
    def is_catastrophe(self) -> bool:
        return self.severity == "catastrophe"

    @property
    def is_failure(self) -> bool:
        return self.severity in ("fail", "catastrophe")

    def __str__(self) -> str:
        mark = {"info": "  ", "warn": "! ", "fail": "x ", "catastrophe": "XX"}[self.severity]
        return f"{mark} [{self.check_id}] {self.label}: {self.detail}"


@dataclass(frozen=True, slots=True)
class FindingSet:
    findings: tuple[Finding, ...] = ()

    def __iter__(self):
        return iter(self.findings)

    def __len__(self) -> int:
        return len(self.findings)

    def __add__(self, other: "FindingSet") -> "FindingSet":
        return FindingSet(self.findings + other.findings)

    def by_severity(self, severity: Severity) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == severity)

    @property
    def worst(self) -> Severity | None:
        if not self.findings:
            return None
        return max((f.severity for f in self.findings), key=lambda s: SEVERITY_ORDER[s])

    @property
    def has_catastrophe(self) -> bool:
        return any(f.is_catastrophe for f in self.findings)

    @property
    def has_failure(self) -> bool:
        return any(f.is_failure for f in self.findings)

    def ids(self) -> frozenset[str]:
        return frozenset(f.check_id for f in self.findings)

    def summary(self) -> str:
        counts: dict[str, int] = {}
        for f in self.findings:
            counts[f.severity] = counts.get(f.severity, 0) + 1
        if not counts:
            return "no findings"
        return ", ".join(f"{n} {sev}" for sev, n in sorted(counts.items(), key=lambda kv: -SEVERITY_ORDER[kv[0]]))
