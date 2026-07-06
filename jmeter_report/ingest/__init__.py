"""Ingest layer: turn a JMeter artifact into a :class:`~jmeter_report.model.TestRun`.

The only public entry point is :func:`load`. It sniffs what it was given and
dispatches to the right parser, so callers never need to know whether they have a
raw JTL or a pre-aggregated statistics.json.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..model import TestRun
from .jtl import load_jtl
from .statistics_json import load_statistics_json


def load(path: str | Path) -> TestRun:
    """Auto-detect the source kind and load it into a TestRun.

    Detection rules (cheap, in order):
      1. A file named ``statistics.json`` (or any .json that parses as the
         JMeter dashboard shape) -> statistics.json parser.
      2. A directory -> look for ``statistics.json`` inside it, else the first
         ``*.jtl``/``*.csv``.
      3. Anything else -> treat as a JTL (CSV or XML).
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Input path does not exist: {p}")

    if p.is_dir():
        stats = p / "statistics.json"
        if stats.exists():
            return load_statistics_json(stats)
        for pattern in ("*.jtl", "*.csv"):
            hits = sorted(p.glob(pattern))
            if hits:
                return load_jtl(hits[0])
        raise FileNotFoundError(
            f"No statistics.json, *.jtl or *.csv found in directory: {p}"
        )

    if p.suffix.lower() == ".json" or p.name == "statistics.json":
        # Confirm it's really the dashboard shape before committing.
        try:
            with p.open("r", encoding="utf-8") as fh:
                head = json.load(fh)
            if isinstance(head, dict) and _looks_like_statistics(head):
                return load_statistics_json(p, preloaded=head)
        except (json.JSONDecodeError, OSError):
            pass
        # Fall through: not a recognizable stats file.
        raise ValueError(f"{p} is JSON but not a JMeter statistics.json")

    # Default: JTL (the parser itself handles CSV-vs-XML).
    return load_jtl(p)


def _looks_like_statistics(obj: dict) -> bool:
    """statistics.json is a map of label -> {sampleCount, errorCount, ...}."""
    if "Total" in obj and isinstance(obj["Total"], dict):
        return "sampleCount" in obj["Total"]
    # Some versions nest under no 'Total'; check any value shape.
    for v in obj.values():
        if isinstance(v, dict) and "sampleCount" in v:
            return True
    return False
