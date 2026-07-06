"""Command-line entry point.

Examples
--------
    # simplest: point at a JTL, get docx + pdf in ./out
    python -m jmeter_report results.jtl -o out

    # with an SLA policy and project name
    python -m jmeter_report results.jtl -o out --sla sla.yaml --project "DBP_UB"

    # CI: skip PDF if LibreOffice isn't present in the image
    python -m jmeter_report results.jtl -o out --no-pdf
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _load_sla(path: str | None) -> dict | None:
    if not path:
        return None
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # optional
            return yaml.safe_load(text)
        except ImportError:
            print("PyYAML not installed; provide a JSON SLA file or `pip install pyyaml`.",
                  file=sys.stderr)
            raise
    return json.loads(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="jmeter-report",
        description="Generate a detailed PDF + Word performance report from JMeter output.",
    )
    parser.add_argument("input", help="Path to a .jtl file, a statistics.json, or a JMeter output directory.")
    parser.add_argument("-o", "--out", default="report_out", help="Output directory (default: report_out).")
    parser.add_argument("--sla", help="SLA policy file (.yaml or .json).")
    parser.add_argument("--project", help="Project name shown on the report.")
    parser.add_argument("--logo", help="Optional logo image for the cover page.")
    parser.add_argument("--basename", default="performance_report", help="Base filename for outputs.")
    parser.add_argument("--no-pdf", action="store_true", help="Skip PDF conversion (DOCX only).")
    args = parser.parse_args(argv)

    from . import generate_report  # deferred so --help is fast

    try:
        sla_cfg = _load_sla(args.sla)
    except Exception as e:  # noqa: BLE001
        print(f"Failed to read SLA file: {e}", file=sys.stderr)
        return 2

    try:
        result = generate_report(
            args.input, args.out,
            sla_config=sla_cfg, project_name=args.project,
            logo_path=args.logo, make_pdf=not args.no_pdf,
            basename=args.basename,
        )
    except Exception as e:  # noqa: BLE001
        print(f"Report generation failed: {e}", file=sys.stderr)
        return 1

    run = result["run"]
    print(f"Verdict: {run.sla_status.value}")
    print(f"DOCX: {result['docx']}")
    if result["pdf"]:
        print(f"PDF:  {result['pdf']}")
    else:
        print("PDF:  (skipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
