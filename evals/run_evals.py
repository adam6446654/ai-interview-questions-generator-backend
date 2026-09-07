"""CLI entry point for the behavioral evaluation suite.

    uv run python -m evals.run_evals [--output report.json]

Prints a human-readable summary, optionally writes the machine-readable
JSON report, and exits nonzero if any target is missed.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from evals.fixtures import SCENARIOS
from evals.metrics import build_report, format_human_summary
from evals.runner import run_scenarios


def main() -> int:
    parser = argparse.ArgumentParser(description="Run behavioral evaluations (spec §42-44).")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write the machine-readable JSON report to this path.",
    )
    args = parser.parse_args()

    outcomes = asyncio.run(run_scenarios(SCENARIOS))
    report = build_report(outcomes)
    print(format_human_summary(report))

    if args.output is not None:
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nreport written to {args.output}")

    return 0 if report["targets_met"] else 1


if __name__ == "__main__":
    sys.exit(main())
