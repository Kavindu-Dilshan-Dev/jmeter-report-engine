"""Generate human-readable analysis from the numbers.

This is what lifts the report above a raw data dump and above JMeter's own
dashboard: given metrics + SLA verdicts, it writes the per-scenario narrative and
the executive summary automatically, so every report reads as if a senior
engineer wrote it — at any level of the organisation, with zero manual effort.

The prose is deterministic and template-driven (no LLM at runtime) so the same
input always yields the same wording — important for auditable bank deliverables.
"""

from __future__ import annotations

from .model import Scenario, SLAStatus, TestRun


def _ms(v: float) -> str:
    if v >= 1000:
        return f"{v / 1000:.2f}s"
    return f"{v:.0f}ms"


def scenario_narrative(sc: Scenario) -> str:
    """One paragraph interpreting a single scenario's result."""
    a = sc.aggregate
    parts: list[str] = []

    parts.append(
        f"The {sc.label} scenario processed {a.samples:,} requests at a "
        f"throughput of {a.throughput:.1f} transactions per second, with an "
        f"error rate of {a.error_pct:.2f}%."
    )

    # latency shape
    spread = a.p99 / a.median if a.median else 0
    if spread and spread > 3:
        tail = (
            f" Response times were highly variable: the median was {_ms(a.median)} "
            f"but the 99th percentile reached {_ms(a.p99)} "
            f"({spread:.1f}x the median), indicating a long latency tail under load."
        )
    else:
        tail = (
            f" Response times were consistent, with a median of {_ms(a.median)} "
            f"and a 99th percentile of {_ms(a.p99)}."
        )
    parts.append(tail)

    # verdict-driven sentence
    if sc.sla_status is SLAStatus.PASS:
        parts.append(
            " The scenario met all defined service-level thresholds and is "
            "considered stable at the tested load."
        )
    elif sc.sla_status is SLAStatus.WARN:
        why = "; ".join(sc.sla_reasons)
        parts.append(
            f" The scenario is a watch item: {why}. It did not fail outright but "
            "shows early signs of stress that should be monitored before "
            "increasing production load."
        )
    else:  # FAIL
        why = "; ".join(sc.sla_reasons)
        parts.append(
            f" The scenario breached service-level thresholds ({why}). This "
            "indicates the system cannot reliably sustain the tested load for "
            "this operation and requires remediation before release."
        )
    return "".join(parts)


def _peak_sustainable_tps(run: TestRun) -> tuple[str, float]:
    """The single 'headline' number: highest throughput among scenarios that
    still PASSed. Falls back to overall if nothing passed."""
    passing = [sc for sc in run.scenarios if sc.sla_status is SLAStatus.PASS]
    pool = passing or run.scenarios
    best = max(pool, key=lambda sc: sc.aggregate.throughput)
    return best.label, best.aggregate.throughput


def executive_summary(run: TestRun) -> dict:
    """Structured exec-summary content the renderer lays out at the top.

    Returns a dict so the DOCX layer decides formatting; keeps this module free
    of any document concern.
    """
    n_pass = sum(1 for sc in run.scenarios if sc.sla_status is SLAStatus.PASS)
    n_warn = sum(1 for sc in run.scenarios if sc.sla_status is SLAStatus.WARN)
    n_fail = sum(1 for sc in run.scenarios if sc.sla_status is SLAStatus.FAIL)

    verdict_word = {
        SLAStatus.PASS: "PASS",
        SLAStatus.WARN: "PASS WITH RISK",
        SLAStatus.FAIL: "FAIL",
        SLAStatus.UNKNOWN: "INCONCLUSIVE",
    }[run.sla_status]

    peak_label, peak_tps = _peak_sustainable_tps(run)

    # Top risks: worst scenarios first (FAIL then WARN), with the primary reason.
    risks: list[str] = []
    for sc in sorted(run.scenarios,
                     key=lambda s: {SLAStatus.FAIL: 0, SLAStatus.WARN: 1}.get(s.sla_status, 2)):
        if sc.sla_status in (SLAStatus.FAIL, SLAStatus.WARN):
            primary = sc.sla_reasons[0] if sc.sla_reasons else "threshold exceeded"
            risks.append(f"{sc.label}: {primary}")
    if not risks:
        risks.append("No service-level risks identified across the tested scenarios.")

    # Headline sentence
    if run.sla_status is SLAStatus.PASS:
        headline = (
            f"All {len(run.scenarios)} tested scenarios met their service-level "
            f"objectives. The system sustained up to {peak_tps:.1f} TPS "
            f"({peak_label}) with no threshold breaches and is considered ready "
            "for the tested load profile."
        )
    elif run.sla_status is SLAStatus.WARN:
        headline = (
            f"{n_pass} of {len(run.scenarios)} scenarios passed cleanly and "
            f"{n_warn} require monitoring. Peak sustained throughput was "
            f"{peak_tps:.1f} TPS ({peak_label}). No hard failures were observed, "
            "but the watch items below should be addressed before scaling load."
        )
    else:
        headline = (
            f"{n_fail} of {len(run.scenarios)} scenarios FAILED their "
            f"service-level objectives. Peak throughput on a passing scenario was "
            f"{peak_tps:.1f} TPS ({peak_label}). The failures below must be "
            "remediated and re-tested before this release is approved for "
            "production load."
        )

    return {
        "verdict": verdict_word,
        "verdict_status": run.sla_status,
        "headline": headline,
        "peak_tps": peak_tps,
        "peak_label": peak_label,
        "counts": {"pass": n_pass, "warn": n_warn, "fail": n_fail,
                   "total": len(run.scenarios)},
        "total_requests": run.total.samples,
        "overall_error_pct": run.total.error_pct,
        "top_risks": risks,
    }


def annotate_run(run: TestRun) -> TestRun:
    """Fill every scenario's narrative in place. Call after SLA evaluation."""
    for sc in run.scenarios:
        sc.narrative = scenario_narrative(sc)
    return run
