"""Command line entry point.

    python -m tawatur --prompt "a calm dashboard for on-call engineers"
    python -m tawatur --prompt "..." --json
    python -m tawatur --prompt "..." --browser --out report.md

Runs offline by default.  ``--model openai`` or ``--model anthropic`` will
use the corresponding adapter if the API key is present, and silently fall
back to the deterministic decomposer and generator if it is not.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .engine import RunConfig, TawaturEngine
from .llm_adapter import AnthropicAdapter, BaseLLMAdapter, OpenAIAdapter


def _build_adapter(choice: str) -> BaseLLMAdapter | None:
    if choice == "none":
        return None
    if choice == "openai":
        return OpenAIAdapter()
    if choice == "anthropic":
        return AnthropicAdapter()
    raise SystemExit(f"unknown model {choice!r}")


def _to_json(result) -> dict:
    decision = result.decision
    return {
        "prompt": result.prompt,
        "essence": {
            "statement": result.essence.statement,
            "domain": result.essence.target_domain,
            "stakes": result.essence.stakes.label,
            "min_grade": result.essence.stakes.min_grade.symbol,
            "audience": result.essence.audience,
            "tone": list(result.essence.emotional_tone),
            "illah": sorted(result.essence.illah.attributes),
            "constraints": list(result.essence.functional_constraints),
            "ambiguity": round(result.essence.ambiguity, 4),
        },
        "accidents": {
            "surface_cliches": list(result.accidents.surface_cliches),
            "banned_fonts": list(result.accidents.banned_fonts),
            "banned_layouts": list(result.accidents.banned_layouts),
            "pattern_ids": sorted(result.accidents.pattern_ids),
        },
        "qiyas": None
        if result.qiyas is None
        else {
            "reference_id": result.qiyas.reference_id,
            "reference_name": result.qiyas.reference_name,
            "domain": result.qiyas.domain,
            "similarity": round(result.qiyas.similarity, 4),
            "shared_illah": sorted(result.qiyas.shared_illah),
            "adaptations": list(result.qiyas.adaptations),
            "tokens": result.qiyas.tokens.to_dict(),
        },
        "candidates": [
            {
                "action_id": c.action_id,
                "label": c.label,
                "grade": c.grade.symbol,
                "rho_lcb": c.rho_lcb,
                "rho_point": c.verify.rho_point,
                "catastrophic": c.is_catastrophic,
                "safe_by_construction": c.safe_by_construction,
                "assertions": [c.verify.assertions_passed, c.verify.assertions_total],
                "backend": c.verify.backend,
                "failed_invariants": [i.check_id for i in c.verify.failed_invariants],
            }
            for c in result.candidates
        ],
        "decision": {
            "kind": decision.kind,
            "action": decision.action.action_id if decision.action else None,
            "score": round(decision.score, 4),
            "feasible": list(decision.feasible_ids),
            "rejected": dict(decision.rejected),
            "exploration": [
                {
                    "direction_id": d.direction_id,
                    "reference_id": d.reference_id,
                    "p_feasible": d.p_feasible,
                    "cost": d.cost,
                }
                for d in decision.exploration
            ],
            "evoi": round(decision.evoi, 4),
            "question": decision.question,
            "rationale": list(decision.rationale),
        },
        "claim_grades": {k: v.symbol for k, v in result.claim_grades.items()},
        "rounds": result.rounds,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tawatur",
        description="Govern an LLM's UI output with a graded epistemic lattice.",
    )
    parser.add_argument("--prompt", "-p", required=True, help="the UI request to govern")
    parser.add_argument(
        "--model",
        choices=["none", "openai", "anthropic"],
        default="none",
        help="base model to generate candidates (default: none, deterministic)",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a report")
    parser.add_argument("--browser", action="store_true", help="use the Playwright backend")
    parser.add_argument("--out", type=Path, help="write the output to a file")
    parser.add_argument("--save-code", type=Path, help="write the delivered HTML to a file")
    parser.add_argument("--candidates", type=int, default=3, help="number of directions to try")
    parser.add_argument("--budget", type=float, default=1.0, help="exploration budget")
    args = parser.parse_args(argv)

    config = RunConfig(
        n_candidates=max(1, args.candidates),
        budget=args.budget,
        use_browser=args.browser,
    )
    engine = TawaturEngine(adapter=_build_adapter(args.model), config=config)

    try:
        result = engine.run(args.prompt)
    except Exception as exc:  # pragma: no cover - CLI surface
        print(f"tawatur: {exc}", file=sys.stderr)
        return 1

    output = json.dumps(_to_json(result), indent=2) if args.json else result.report()

    if args.out:
        args.out.write_text(output, encoding="utf-8")
        print(f"wrote {args.out}", file=sys.stderr)
    else:
        print(output)

    delivered = result.delivered
    if args.save_code and delivered is not None and delivered.code:
        args.save_code.write_text(delivered.code, encoding="utf-8")
        print(f"wrote {args.save_code}", file=sys.stderr)

    return 0 if result.decision.is_delivery else 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
