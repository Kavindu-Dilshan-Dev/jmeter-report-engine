"""Compute :class:`Aggregate` statistics from raw samples.

These are deliberately dependency-light (pure Python + statistics) so the
metrics layer has no opinion on pandas/numpy. For very large runs the ingest
layer may hand us numpy arrays instead; see :func:`aggregate_from_arrays`.

Percentile convention: we use *nearest-rank on the sorted sample* (the same
method JMeter's Aggregate Report uses), so our p90/p95/p99 line up with what a
tester sees in the JMeter GUI. This matters — if our numbers disagree with the
tool everyone trusts, the report loses credibility.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from ..model import Aggregate, Sample


def _percentile_nearest_rank(sorted_values: Sequence[float], pct: float) -> float:
    """Nearest-rank percentile on an already-sorted sequence.

    pct is in [0, 100]. Matches JMeter's calculator behaviour closely enough for
    reporting parity.
    """
    n = len(sorted_values)
    if n == 0:
        return 0.0
    if n == 1:
        return float(sorted_values[0])
    rank = math.ceil(pct / 100.0 * n)
    rank = min(max(rank, 1), n)
    return float(sorted_values[rank - 1])


def aggregate_samples(label: str, samples: Sequence[Sample]) -> Aggregate:
    """Compute the full statistics row for one label from its samples."""
    n = len(samples)
    if n == 0:
        return Aggregate(
            label=label, samples=0, errors=0, error_rate=0.0, avg=0, median=0,
            p90=0, p95=0, p99=0, min=0, max=0, std_dev=0, throughput=0,
            received_kb_per_sec=0, sent_kb_per_sec=0, avg_bytes=0,
        )

    elapsed = [s.elapsed for s in samples]
    elapsed_sorted = sorted(elapsed)
    errors = sum(1 for s in samples if not s.success)
    total_elapsed = sum(elapsed)
    mean = total_elapsed / n

    # population std dev of response times
    variance = sum((x - mean) ** 2 for x in elapsed) / n
    std_dev = math.sqrt(variance)

    # Throughput = requests / wall-clock span (first sample start -> last sample end).
    # Using span (not sum of elapsed) is the correct definition and matches
    # TPS = total requests / total time to receive responses.
    t_start = min(s.timestamp for s in samples)
    t_end = max(s.timestamp + s.elapsed for s in samples)
    span_sec = max((t_end - t_start) / 1000.0, 1e-9)
    throughput = n / span_sec

    total_recv = sum(s.bytes_received for s in samples)
    total_sent = sum(s.bytes_sent for s in samples)
    recv_kb_s = (total_recv / 1024.0) / span_sec
    sent_kb_s = (total_sent / 1024.0) / span_sec
    avg_bytes = total_recv / n

    return Aggregate(
        label=label,
        samples=n,
        errors=errors,
        error_rate=errors / n,
        avg=mean,
        median=_percentile_nearest_rank(elapsed_sorted, 50),
        p90=_percentile_nearest_rank(elapsed_sorted, 90),
        p95=_percentile_nearest_rank(elapsed_sorted, 95),
        p99=_percentile_nearest_rank(elapsed_sorted, 99),
        min=float(elapsed_sorted[0]),
        max=float(elapsed_sorted[-1]),
        std_dev=std_dev,
        throughput=throughput,
        received_kb_per_sec=recv_kb_s,
        sent_kb_per_sec=sent_kb_s,
        avg_bytes=avg_bytes,
    )


def combine_aggregate(label: str, samples: Sequence[Sample]) -> Aggregate:
    """Alias used for the synthetic TOTAL row (all samples across all labels)."""
    return aggregate_samples(label, samples)
