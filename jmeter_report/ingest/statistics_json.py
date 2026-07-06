"""Parse JMeter's HTML-dashboard ``statistics.json`` into a TestRun.

This is the pre-aggregated fallback: JMeter already computed the percentiles, so
we map its fields straight onto :class:`Aggregate`. The trade-off is there are no
per-sample rows, so :class:`Scenario.samples` stays empty and time-series charts
degrade gracefully to "not available".

statistics.json shape (per label, incl. the "Total" key)::

    {
      "Login": {
        "sampleCount": 1000, "errorCount": 3, "errorPct": 0.3,
        "meanResTime": 812.4, "medianResTime": 780.0,
        "pct1ResTime": 1500.0,  # 90th
        "pct2ResTime": 1800.0,  # 95th
        "pct3ResTime": 2400.0,  # 99th
        "minResTime": 120.0, "maxResTime": 3041.0,
        "throughput": 25.4, "receivedKBytesPerSec": 54.7,
        "sentKBytesPerSec": 37.5, ...
      }, ...
    }
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from ..model import Aggregate, Environment, Scenario, TestRun


def load_statistics_json(path: str | Path, preloaded: Optional[dict] = None) -> TestRun:
    p = Path(path)
    data = preloaded
    if data is None:
        with p.open("r", encoding="utf-8") as fh:
            data = json.load(fh)

    scenarios: list[Scenario] = []
    total_agg: Optional[Aggregate] = None

    for label, stats in data.items():
        if not isinstance(stats, dict) or "sampleCount" not in stats:
            continue
        agg = _agg_from_stats(label, stats)
        if label.lower() == "total":
            total_agg = agg
        else:
            scenarios.append(Scenario(label=label, aggregate=agg, samples=[]))

    if total_agg is None:
        # Synthesize a TOTAL by summing counts and weighting rates.
        total_agg = _synthesize_total(scenarios)

    env = Environment(project_name="JMeter Performance Test", tool="Apache JMeter")

    return TestRun(
        environment=env,
        scenarios=scenarios,
        total=total_agg,
        source_kind="statistics.json",
        source_path=str(p),
    )


def _f(stats: dict, *keys: str, default: float = 0.0) -> float:
    for k in keys:
        if k in stats and stats[k] is not None:
            try:
                return float(stats[k])
            except (TypeError, ValueError):
                continue
    return default


def _agg_from_stats(label: str, s: dict) -> Aggregate:
    samples = int(_f(s, "sampleCount"))
    errors = int(_f(s, "errorCount"))
    err_pct = _f(s, "errorPct")
    error_rate = (err_pct / 100.0) if err_pct else (errors / samples if samples else 0.0)
    return Aggregate(
        label=label,
        samples=samples,
        errors=errors,
        error_rate=error_rate,
        avg=_f(s, "meanResTime"),
        median=_f(s, "medianResTime"),
        p90=_f(s, "pct1ResTime"),
        p95=_f(s, "pct2ResTime"),
        p99=_f(s, "pct3ResTime"),
        min=_f(s, "minResTime"),
        max=_f(s, "maxResTime"),
        std_dev=_f(s, "sampleCountRateStdDev", "stdDev"),
        throughput=_f(s, "throughput"),
        received_kb_per_sec=_f(s, "receivedKBytesPerSec"),
        sent_kb_per_sec=_f(s, "sentKBytesPerSec"),
        avg_bytes=_f(s, "meanBytes"),
    )


def _synthesize_total(scenarios: list[Scenario]) -> Aggregate:
    samples = sum(sc.aggregate.samples for sc in scenarios)
    errors = sum(sc.aggregate.errors for sc in scenarios)
    if samples == 0:
        return Aggregate("TOTAL", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    # Sample-weighted means for the summary row.
    def wmean(attr):
        return sum(getattr(sc.aggregate, attr) * sc.aggregate.samples
                   for sc in scenarios) / samples
    return Aggregate(
        label="TOTAL",
        samples=samples,
        errors=errors,
        error_rate=errors / samples,
        avg=wmean("avg"),
        median=wmean("median"),
        p90=max(sc.aggregate.p90 for sc in scenarios),
        p95=max(sc.aggregate.p95 for sc in scenarios),
        p99=max(sc.aggregate.p99 for sc in scenarios),
        min=min(sc.aggregate.min for sc in scenarios),
        max=max(sc.aggregate.max for sc in scenarios),
        std_dev=wmean("std_dev"),
        throughput=sum(sc.aggregate.throughput for sc in scenarios),
        received_kb_per_sec=sum(sc.aggregate.received_kb_per_sec for sc in scenarios),
        sent_kb_per_sec=sum(sc.aggregate.sent_kb_per_sec for sc in scenarios),
        avg_bytes=wmean("avg_bytes"),
    )
