"""Service-Level-Agreement thresholds and evaluation.

This is the piece that turns raw numbers into a *decision*. You define, up front,
what "acceptable" means (e.g. p95 < 2000ms, error rate < 1%, min throughput).
Every scenario is then graded PASS / WARN / FAIL against those thresholds, and
the whole run gets the worst status of any scenario.

Config is a plain dict (loaded from YAML/JSON by the caller) so this module has
no file-format dependency. A default policy is provided so the tool produces a
sensible verdict even with no config at all.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .model import Aggregate, Scenario, SLAStatus, TestRun


@dataclass
class SLAPolicy:
    """Thresholds applied to every scenario (with optional per-label overrides).

    ``warn`` thresholds sit between "good" and the hard ``fail`` limit, giving a
    three-colour result. A metric with a None threshold is not evaluated.
    """

    p95_warn_ms: float | None = 2000
    p95_fail_ms: float | None = 4000
    p99_fail_ms: float | None = 8000
    error_rate_warn: float = 0.01     # 1%
    error_rate_fail: float = 0.05     # 5%
    min_throughput: float | None = None   # tps floor, if the SLA demands one
    # label -> dict of any field above, overriding the global value
    overrides: dict[str, dict] = field(default_factory=dict)

    @classmethod
    def from_config(cls, cfg: dict | None) -> "SLAPolicy":
        if not cfg:
            return cls()
        sla = cfg.get("sla", cfg)  # allow either {sla: {...}} or flat
        known = {
            "p95_warn_ms", "p95_fail_ms", "p99_fail_ms",
            "error_rate_warn", "error_rate_fail", "min_throughput",
        }
        kwargs = {k: sla[k] for k in known if k in sla}
        overrides = sla.get("overrides", {}) or {}
        return cls(overrides=overrides, **kwargs)

    def _for_label(self, label: str) -> dict:
        base = {
            "p95_warn_ms": self.p95_warn_ms,
            "p95_fail_ms": self.p95_fail_ms,
            "p99_fail_ms": self.p99_fail_ms,
            "error_rate_warn": self.error_rate_warn,
            "error_rate_fail": self.error_rate_fail,
            "min_throughput": self.min_throughput,
        }
        base.update(self.overrides.get(label, {}))
        return base


def evaluate_scenario(agg: Aggregate, policy: SLAPolicy) -> tuple[SLAStatus, list[str]]:
    """Return the worst status triggered and human-readable reasons."""
    t = policy._for_label(agg.label)
    status = SLAStatus.PASS
    reasons: list[str] = []

    def escalate(new: SLAStatus):
        nonlocal status
        order = {SLAStatus.PASS: 0, SLAStatus.WARN: 1, SLAStatus.FAIL: 2}
        if order[new] > order[status]:
            status = new

    # --- error rate ---
    if t["error_rate_fail"] is not None and agg.error_rate >= t["error_rate_fail"]:
        escalate(SLAStatus.FAIL)
        reasons.append(
            f"Error rate {agg.error_pct:.2f}% exceeds fail limit "
            f"{t['error_rate_fail'] * 100:.2f}%"
        )
    elif t["error_rate_warn"] is not None and agg.error_rate >= t["error_rate_warn"]:
        escalate(SLAStatus.WARN)
        reasons.append(
            f"Error rate {agg.error_pct:.2f}% exceeds warn limit "
            f"{t['error_rate_warn'] * 100:.2f}%"
        )

    # --- p95 latency ---
    if t["p95_fail_ms"] is not None and agg.p95 >= t["p95_fail_ms"]:
        escalate(SLAStatus.FAIL)
        reasons.append(f"95th pct {agg.p95:.0f}ms exceeds fail limit {t['p95_fail_ms']:.0f}ms")
    elif t["p95_warn_ms"] is not None and agg.p95 >= t["p95_warn_ms"]:
        escalate(SLAStatus.WARN)
        reasons.append(f"95th pct {agg.p95:.0f}ms exceeds warn limit {t['p95_warn_ms']:.0f}ms")

    # --- p99 latency (fail only) ---
    if t["p99_fail_ms"] is not None and agg.p99 >= t["p99_fail_ms"]:
        escalate(SLAStatus.FAIL)
        reasons.append(f"99th pct {agg.p99:.0f}ms exceeds fail limit {t['p99_fail_ms']:.0f}ms")

    # --- throughput floor ---
    if t["min_throughput"] is not None and agg.throughput < t["min_throughput"]:
        escalate(SLAStatus.WARN)
        reasons.append(
            f"Throughput {agg.throughput:.1f} tps below floor {t['min_throughput']:.1f} tps"
        )

    if status is SLAStatus.PASS:
        reasons.append("All thresholds met")
    return status, reasons


def evaluate_run(run: TestRun, policy: SLAPolicy) -> TestRun:
    """Grade every scenario in place and set the run-level status to the worst."""
    order = {SLAStatus.PASS: 0, SLAStatus.WARN: 1, SLAStatus.FAIL: 2, SLAStatus.UNKNOWN: -1}
    worst = SLAStatus.PASS
    for sc in run.scenarios:
        st, reasons = evaluate_scenario(sc.aggregate, policy)
        sc.sla_status = st
        sc.sla_reasons = reasons
        if order[st] > order[worst]:
            worst = st
    run.sla_status = worst
    return run
