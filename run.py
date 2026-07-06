"""Portable entry point.

Runs the jmeter_report CLI without needing the package to be pip-installed or on
PYTHONPATH. This is what the bundled/portable distribution invokes (an embeddable
Python ignores CWD, so we add this file's directory to sys.path explicitly).

    python run.py results.jtl -o report_out --sla sla.example.yaml
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jmeter_report.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
