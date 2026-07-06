"""Concrete chart builders for the performance report.

Design choices tie back to the data-viz method:

* **Latency percentiles per scenario** — a horizontal bar per percentile
  (avg/p90/p95/p99) in one sequential blue hue getting darker with magnitude.
  Job = compare magnitudes of one measure; bars, one axis. Direct value labels.
* **SLA overview** — one stacked/independent status bar per scenario coloured by
  reserved status hue, with the p95 value labelled. This is the "decision" chart.
* **Throughput over time** — a line; job = change over time; crosshair-free static
  render with a recessive grid.
* **Error % over time** — separate chart (never a dual-axis with throughput).
* **Load vs latency (saturation knee)** — active-threads on x, p95 latency on y,
  the single most decision-relevant chart: it shows where the system breaks.

Time-series charts require per-sample data; when ingesting from statistics.json
(no samples) they are skipped and the bundle simply omits them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..model import Scenario, TestRun
from . import theme


@dataclass
class ChartBundle:
    """Paths to every rendered chart, keyed for the renderer to pick up."""

    outdir: Path
    sla_overview: Path | None = None
    per_scenario_percentiles: dict[str, Path] = field(default_factory=dict)
    per_scenario_distribution: dict[str, Path] = field(default_factory=dict)
    throughput_over_time: Path | None = None
    errors_over_time: Path | None = None
    saturation_knee: Path | None = None


def build_all_charts(run: TestRun, outdir: str | Path) -> ChartBundle:
    import matplotlib
    matplotlib.use("Agg")  # headless, no display needed
    theme.apply_rcparams()

    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    bundle = ChartBundle(outdir=out)

    bundle.sla_overview = _sla_overview(run, out / "sla_overview.png")

    for i, sc in enumerate(run.scenarios):
        safe = _slug(sc.label)
        bundle.per_scenario_percentiles[sc.label] = _percentiles_bar(
            sc, out / f"pct_{safe}.png"
        )
        if sc.samples:
            bundle.per_scenario_distribution[sc.label] = _distribution(
                sc, out / f"dist_{safe}.png"
            )

    has_samples = any(sc.samples for sc in run.scenarios)
    if has_samples:
        bundle.throughput_over_time = _throughput_over_time(
            run, out / "throughput_time.png"
        )
        bundle.errors_over_time = _errors_over_time(run, out / "errors_time.png")
        bundle.saturation_knee = _saturation_knee(run, out / "saturation_knee.png")

    return bundle


# --------------------------------------------------------------------------- #
# individual figures
# --------------------------------------------------------------------------- #

def _sla_overview(run: TestRun, path: Path) -> Path:
    import matplotlib.pyplot as plt

    scs = run.scenarios
    labels = [sc.label for sc in scs]
    p95s = [sc.aggregate.p95 for sc in scs]
    colors = [theme.status_color(sc.sla_status) for sc in scs]

    fig, ax = plt.subplots(figsize=(7.2, 0.5 * len(scs) + 1.6))
    y = range(len(scs))
    bars = ax.barh(list(y), p95s, color=colors, height=0.6, zorder=3)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlabel("95th percentile response time (ms)")
    ax.set_title("SLA status by scenario  (bar = p95 latency, colour = verdict)")
    ax.grid(axis="x", zorder=0)
    ax.grid(axis="y", visible=False)

    # direct value + status label on each bar
    for rect, sc in zip(bars, scs):
        w = rect.get_width()
        ax.text(w, rect.get_y() + rect.get_height() / 2,
                f"  {w:.0f}ms · {sc.sla_status.value}",
                va="center", ha="left", fontsize=8, color=theme.INK_SECONDARY)
    ax.margins(x=0.18)
    _finish(fig, path)
    return path


def _percentiles_bar(sc: Scenario, path: Path) -> Path:
    import matplotlib.pyplot as plt

    a = sc.aggregate
    metrics = [("Average", a.avg, "avg"), ("90th pct", a.p90, "p90"),
               ("95th pct", a.p95, "p95"), ("99th pct", a.p99, "p99")]
    names = [m[0] for m in metrics]
    vals = [m[1] for m in metrics]
    colors = [theme.PCT_COLORS[m[2]] for m in metrics]

    fig, ax = plt.subplots(figsize=(5.6, 2.5))
    bars = ax.barh(names, vals, color=colors, height=0.62, zorder=3)
    ax.invert_yaxis()
    ax.set_xlabel("Response time (ms)")
    ax.set_title(f"{sc.label} — response-time percentiles")
    for rect, v in zip(bars, vals):
        ax.text(v, rect.get_y() + rect.get_height() / 2, f"  {v:.0f}",
                va="center", ha="left", fontsize=8.5, color=theme.INK_SECONDARY)
    ax.margins(x=0.16)
    ax.grid(axis="x", zorder=0)
    ax.grid(axis="y", visible=False)
    _finish(fig, path)
    return path


def _distribution(sc: Scenario, path: Path) -> Path:
    import matplotlib.pyplot as plt

    elapsed = [s.elapsed for s in sc.samples]
    fig, ax = plt.subplots(figsize=(5.6, 2.5))
    ax.hist(elapsed, bins=40, color=theme.SEQ_BLUE[400], zorder=3,
            edgecolor=theme.SURFACE, linewidth=0.4)
    a = sc.aggregate
    for val, lab, col in [(a.median, "median", theme.INK_MUTED),
                          (a.p95, "p95", theme.STATUS["WARN"]),
                          (a.p99, "p99", theme.STATUS["FAIL"])]:
        ax.axvline(val, color=col, linewidth=1.4, linestyle="--", zorder=4)
        ax.text(val, ax.get_ylim()[1] * 0.92, f" {lab}", rotation=90,
                va="top", ha="left", fontsize=7.5, color=col)
    ax.set_xlabel("Response time (ms)")
    ax.set_ylabel("Requests")
    ax.set_title(f"{sc.label} — response-time distribution")
    _finish(fig, path)
    return path


def _time_buckets(samples, bucket_ms: int, t0: int):
    """Bucket samples into fixed windows; return (seconds_axis, per-bucket lists)."""
    buckets: dict[int, list] = {}
    for s in samples:
        b = (s.timestamp - t0) // bucket_ms
        buckets.setdefault(b, []).append(s)
    xs = sorted(buckets)
    secs = [b * bucket_ms / 1000.0 for b in xs]
    return secs, [buckets[b] for b in xs]


def _throughput_over_time(run: TestRun, path: Path) -> Path:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    bucket = 1000  # 1s windows
    for i, sc in enumerate(run.scenarios):
        if not sc.samples:
            continue
        t0 = min(s.timestamp for s in sc.samples)
        secs, groups = _time_buckets(sc.samples, bucket, t0)
        tps = [len(g) / (bucket / 1000.0) for g in groups]
        ax.plot(secs, tps, color=theme.series_color(i), linewidth=2,
                label=sc.label, zorder=3)
    ax.set_xlabel("Time into scenario (s)")
    ax.set_ylabel("Throughput (requests/sec)")
    ax.set_title("Throughput over time")
    ax.legend(loc="upper right", ncol=2)
    _finish(fig, path)
    return path


def _errors_over_time(run: TestRun, path: Path) -> Path:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    bucket = 1000
    plotted = False
    for i, sc in enumerate(run.scenarios):
        if not sc.samples:
            continue
        t0 = min(s.timestamp for s in sc.samples)
        secs, groups = _time_buckets(sc.samples, bucket, t0)
        err_pct = [100.0 * sum(1 for s in g if not s.success) / len(g) for g in groups]
        if any(e > 0 for e in err_pct):
            plotted = True
        ax.plot(secs, err_pct, color=theme.series_color(i), linewidth=2,
                label=sc.label, zorder=3)
    ax.set_xlabel("Time into scenario (s)")
    ax.set_ylabel("Error rate (%)")
    ax.set_title("Error rate over time")
    ax.set_ylim(bottom=0)
    if plotted:
        ax.legend(loc="upper left", ncol=2)
    _finish(fig, path)
    return path


def _saturation_knee(run: TestRun, path: Path) -> Path:
    """p95 latency vs concurrency — where does the system break?

    We bucket each scenario's samples by active-thread count and plot p95 latency
    against it. The 'knee' — where latency turns sharply upward — is the
    saturation point and the headline engineering finding.
    """
    import matplotlib.pyplot as plt
    from ..metrics.aggregate import _percentile_nearest_rank

    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    any_thread_data = False
    for i, sc in enumerate(run.scenarios):
        if not sc.samples:
            continue
        by_conc: dict[int, list[int]] = {}
        for s in sc.samples:
            conc = s.all_threads if s.all_threads > 0 else 1
            by_conc.setdefault(conc, []).append(s.elapsed)
        if len(by_conc) > 1:
            any_thread_data = True
        xs = sorted(by_conc)
        p95s = [_percentile_nearest_rank(sorted(by_conc[x]), 95) for x in xs]
        ax.plot(xs, p95s, color=theme.series_color(i), linewidth=2,
                marker="o", markersize=4, label=sc.label, zorder=3)
    ax.set_xlabel("Active concurrent threads")
    ax.set_ylabel("95th percentile response time (ms)")
    ax.set_title("Saturation curve — p95 latency vs concurrency")
    ax.legend(loc="upper left", ncol=2)
    if not any_thread_data:
        ax.text(0.5, 0.5, "Concurrency data not available in source",
                transform=ax.transAxes, ha="center", va="center",
                color=theme.INK_MUTED, fontsize=10)
    _finish(fig, path)
    return path


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _finish(fig, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text).strip("_").lower()
