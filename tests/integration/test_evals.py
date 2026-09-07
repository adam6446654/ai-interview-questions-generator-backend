"""Behavioral evaluation gate (spec §42-44).

Single test so the 44-scenario suite runs once: every scenario must
generate or fail closed (no unexpected errors), and every metric must
meet its target. Failure messages carry the metric name, value, and
observations so regressions are diagnosable from CI output alone.
"""

import pytest
from evals.fixtures import SCENARIOS
from evals.metrics import build_report
from evals.runner import run_scenarios


@pytest.mark.asyncio
async def test_behavioral_evals_pass_targets() -> None:
    outcomes = await run_scenarios(SCENARIOS)
    assert len(outcomes) == len(SCENARIOS)

    unexpected = [
        (o.scenario.name, o.error) for o in outcomes if o.response is None and not o.rejected
    ]
    assert not unexpected, f"scenarios errored unexpectedly: {unexpected}"

    report = build_report(outcomes)
    failed = [m for m in report["metrics"] if not m["passed"]]
    detail = "; ".join(
        f"{m['name']}={m['value']} (target {m['target']}, observations: {m['observations'][:3]})"
        for m in failed
    )
    assert report["targets_met"], f"metric targets missed: {detail}"

    # Sanity: JD-injected material reaches requirements and must fail closed;
    # the resume-injected fixture generates with markers screened from output.
    rejected_names = {
        s["name"] for s in report["scenarios"] if s["outcome"] == "rejected_fail_closed"
    }
    assert "prompt_injection_in_jd" in rejected_names
