"""Parse a raw JMeter .jtl results file (CSV or XML) into a TestRun.

We prefer pandas for the CSV path because a real JTL can be hundreds of MB /
millions of rows, and pandas' C parser is an order of magnitude faster than the
stdlib csv module for that volume. If pandas isn't available we fall back to a
streaming csv reader so the tool still works in a minimal environment.

The JTL column set is configurable in JMeter, so we read defensively: every
field beyond timeStamp/elapsed/label/success is optional.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ..model import Aggregate, Environment, Scenario, Sample, TestRun
from ..metrics.aggregate import aggregate_samples, combine_aggregate

# Canonical JMeter CSV headers -> our Sample fields.
_COLMAP = {
    "timeStamp": "timestamp",
    "elapsed": "elapsed",
    "label": "label",
    "success": "success",
    "responseCode": "response_code",
    "Latency": "latency",
    "Connect": "connect",
    "bytes": "bytes_received",
    "sentBytes": "bytes_sent",
    "threadName": "thread_name",
    "allThreads": "all_threads",
}


def load_jtl(path: str | Path) -> TestRun:
    p = Path(path)
    text_head = _peek(p, 512)
    if text_head.lstrip().startswith("<?xml") or text_head.lstrip().startswith("<testResults"):
        samples = _parse_xml(p)
    else:
        samples = _parse_csv(p)

    if not samples:
        raise ValueError(f"No samples parsed from {p}")

    return _build_testrun(samples, source_path=str(p))


def _peek(p: Path, n: int) -> str:
    with p.open("r", encoding="utf-8", errors="replace") as fh:
        return fh.read(n)


def _to_bool(v) -> bool:
    return str(v).strip().lower() in ("true", "1", "t", "yes")


def _parse_csv(p: Path) -> list[Sample]:
    try:
        return _parse_csv_pandas(p)
    except ImportError:
        return _parse_csv_stdlib(p)


def _parse_csv_pandas(p: Path) -> list[Sample]:
    import pandas as pd  # noqa: PLC0415  (optional fast path)

    df = pd.read_csv(p, dtype=str, keep_default_na=False)
    present = {c: _COLMAP[c] for c in df.columns if c in _COLMAP}
    if "timeStamp" not in present or "elapsed" not in present or "label" not in present:
        raise ValueError(
            f"JTL is missing required columns; found: {list(df.columns)}"
        )

    samples: list[Sample] = []
    # Vectorized extraction, then build slotted objects.
    cols = {v: df[k].tolist() for k, v in present.items()}
    n = len(df)

    def col(name, default):
        return cols.get(name, [default] * n)

    ts = col("timestamp", "0")
    el = col("elapsed", "0")
    lbl = col("label", "")
    sc = col("success", "true")
    rc = col("response_code", "")
    lat = col("latency", "0")
    con = col("connect", "0")
    br = col("bytes_received", "0")
    bs = col("bytes_sent", "0")
    tn = col("thread_name", "")
    at = col("all_threads", "0")

    for i in range(n):
        samples.append(Sample(
            timestamp=int(ts[i] or 0),
            elapsed=int(el[i] or 0),
            label=lbl[i] or "",
            success=_to_bool(sc[i]),
            response_code=rc[i] or "",
            latency=int(lat[i] or 0),
            connect=int(con[i] or 0),
            bytes_received=int(br[i] or 0),
            bytes_sent=int(bs[i] or 0),
            thread_name=tn[i] or "",
            all_threads=int(at[i] or 0),
        ))
    return samples


def _parse_csv_stdlib(p: Path) -> list[Sample]:
    import csv

    samples: list[Sample] = []
    with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or "timeStamp" not in reader.fieldnames:
            raise ValueError(f"JTL missing header/timeStamp column: {p}")
        for row in reader:
            samples.append(Sample(
                timestamp=int(row.get("timeStamp") or 0),
                elapsed=int(row.get("elapsed") or 0),
                label=row.get("label") or "",
                success=_to_bool(row.get("success", "true")),
                response_code=row.get("responseCode") or "",
                latency=int(row.get("Latency") or 0),
                connect=int(row.get("Connect") or 0),
                bytes_received=int(row.get("bytes") or 0),
                bytes_sent=int(row.get("sentBytes") or 0),
                thread_name=row.get("threadName") or "",
                all_threads=int(row.get("allThreads") or 0),
            ))
    return samples


def _parse_xml(p: Path) -> list[Sample]:
    """Parse the (less common) XML JTL format via streaming iterparse."""
    import xml.etree.ElementTree as ET

    samples: list[Sample] = []
    for _event, elem in ET.iterparse(p, events=("end",)):
        tag = elem.tag.split("}")[-1]
        if tag in ("httpSample", "sample"):
            a = elem.attrib
            samples.append(Sample(
                timestamp=int(a.get("ts", 0)),
                elapsed=int(a.get("t", 0)),
                label=a.get("lb", ""),
                success=_to_bool(a.get("s", "true")),
                response_code=a.get("rc", ""),
                latency=int(a.get("lt", 0)),
                connect=int(a.get("ct", 0)),
                bytes_received=int(a.get("by", 0)),
                bytes_sent=int(a.get("sby", 0)),
                thread_name=a.get("tn", ""),
                all_threads=int(a.get("na", 0)),
            ))
            elem.clear()
    return samples


def _build_testrun(samples: list[Sample], source_path: str) -> TestRun:
    # Group by label, preserving first-seen order.
    order: list[str] = []
    by_label: dict[str, list[Sample]] = {}
    for s in samples:
        if s.label not in by_label:
            by_label[s.label] = []
            order.append(s.label)
        by_label[s.label].append(s)

    scenarios: list[Scenario] = []
    for label in order:
        lst = by_label[label]
        scenarios.append(Scenario(
            label=label,
            aggregate=aggregate_samples(label, lst),
            samples=lst,
        ))

    total = combine_aggregate("TOTAL", samples)

    t_start = min(s.timestamp for s in samples)
    t_end = max(s.timestamp + s.elapsed for s in samples)

    env = Environment(
        project_name="JMeter Performance Test",
        tool="Apache JMeter",
        execution_date=datetime.fromtimestamp(t_start / 1000.0),
    )

    return TestRun(
        environment=env,
        scenarios=scenarios,
        total=total,
        start_time=datetime.fromtimestamp(t_start / 1000.0),
        end_time=datetime.fromtimestamp(t_end / 1000.0),
        source_kind="jtl",
        source_path=source_path,
    )
