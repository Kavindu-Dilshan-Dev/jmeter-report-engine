"""Source-agnostic data model for a JMeter test run.

This module is the single contract between the *ingest* layer (which knows about
JTL files and statistics.json) and everything downstream (metrics, charts,
analysis, rendering). No code outside ``ingest/`` should ever look at a raw
JMeter artifact — it should only ever see these objects.

Design notes
------------
- ``Sample`` is one JMeter sample-result row. For large runs there can be
  millions of these, so it is a ``slots``-ed dataclass to keep memory sane.
- ``Aggregate`` holds the computed statistics for a label (or TOTAL). It mirrors
  the columns JMeter's own Aggregate/Summary report produces, so the numbers in
  our report are directly comparable to what a tester sees in the JMeter GUI.
- ``Scenario`` groups the samples/aggregate for one logical request label.
- ``TestRun`` is the whole report's root object.

When ingesting from a pre-aggregated source (statistics.json) we may not have
per-``Sample`` data; in that case ``Scenario.samples`` is empty and only
``Scenario.aggregate`` is populated. Downstream code must tolerate that (time
-series charts simply degrade to "not available").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class SLAStatus(str, Enum):
    """Traffic-light verdict for a scenario or the whole run."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"

    @property
    def color(self) -> str:
        """Hex color used consistently in charts and the document."""
        return {
            SLAStatus.PASS: "#2E7D32",   # green 800
            SLAStatus.WARN: "#F9A825",   # amber 800
            SLAStatus.FAIL: "#C62828",   # red 800
            SLAStatus.UNKNOWN: "#616161",  # grey 700
        }[self]


@dataclass(slots=True)
class Sample:
    """One JMeter sample result (one row of a .jtl file)."""

    timestamp: int          # epoch millis when the sample STARTED
    elapsed: int            # response time in ms
    label: str              # sampler/request label
    success: bool           # JMeter 'success' flag
    response_code: str = ""  # HTTP code or JMeter error code
    latency: int = 0        # time to first byte, ms (0 if not recorded)
    connect: int = 0        # connect time, ms
    bytes_received: int = 0
    bytes_sent: int = 0
    thread_name: str = ""
    all_threads: int = 0    # active threads across all groups at sample time


@dataclass(slots=True)
class Aggregate:
    """Computed statistics for a label (or the synthetic TOTAL row).

    All time values are milliseconds. ``throughput`` is samples/second over the
    wall-clock span of the label. ``error_rate`` is a fraction in [0, 1]
    (multiply by 100 for a percentage) — we keep it as a fraction internally to
    avoid the 'is this already a percent?' bugs seen in the sample reports.
    """

    label: str
    samples: int
    errors: int
    error_rate: float          # fraction 0..1
    avg: float
    median: float
    p90: float
    p95: float
    p99: float
    min: float
    max: float
    std_dev: float
    throughput: float          # transactions/sec
    received_kb_per_sec: float
    sent_kb_per_sec: float
    avg_bytes: float

    @property
    def error_pct(self) -> float:
        return self.error_rate * 100.0


@dataclass(slots=True)
class Scenario:
    """A logical request label with its samples and computed aggregate."""

    label: str
    aggregate: Aggregate
    samples: list[Sample] = field(default_factory=list)
    sla_status: SLAStatus = SLAStatus.UNKNOWN
    sla_reasons: list[str] = field(default_factory=list)
    # Free-form generated narrative, filled by analysis.py
    narrative: str = ""


@dataclass(slots=True)
class Environment:
    """Everything about *where/how* the test ran — populated from config or
    the ingest source, shown in the report appendix."""

    project_name: str = "Unknown Project"
    tested_by: str = ""
    execution_date: Optional[datetime] = None
    tool: str = "Apache JMeter"
    app_versions: list[str] = field(default_factory=list)
    environment_name: str = ""       # e.g. "Bank UAT Environment"
    servers: list[str] = field(default_factory=list)
    load_generator: str = ""         # machine that ran JMeter
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class TestRun:
    """Root object for a single performance-test report."""

    environment: Environment
    scenarios: list[Scenario]
    total: Aggregate                 # aggregate across ALL samples
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    sla_status: SLAStatus = SLAStatus.UNKNOWN
    source_kind: str = ""            # "jtl" or "statistics.json"
    source_path: str = ""

    @property
    def duration_seconds(self) -> Optional[float]:
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return None
