"""jmeter_report — generate detailed, decision-ready PDF + Word performance
reports from JMeter output (raw .jtl or the HTML-dashboard statistics.json).

Public pipeline entry point is :func:`generate_report`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from . import ingest
from .analysis import annotate_run
from .charts import build_all_charts
from .model import TestRun
from .render import build_docx, convert_to_pdf
from .sla import SLAPolicy, evaluate_run

__version__ = "0.1.0"


def generate_report(
    input_path: str | Path,
    out_dir: str | Path,
    *,
    sla_config: Optional[dict] = None,
    project_name: Optional[str] = None,
    logo_path: Optional[str | Path] = None,
    make_pdf: bool = True,
    basename: str = "performance_report",
) -> dict:
    """Run the whole pipeline and return the paths produced.

    Returns a dict: {"docx": Path, "pdf": Path | None, "run": TestRun}.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # 1. ingest -> model (auto-detect JTL vs statistics.json)
    run: TestRun = ingest.load(input_path)
    if project_name:
        run.environment.project_name = project_name

    # 2. SLA verdicts
    policy = SLAPolicy.from_config(sla_config)
    evaluate_run(run, policy)

    # 3. narrative prose
    annotate_run(run)

    # 4. charts -> PNGs
    charts = build_all_charts(run, out / "charts")

    # 5. DOCX (single source of truth)
    docx_path = build_docx(run, charts, out / f"{basename}.docx", logo_path=logo_path)

    # 6. PDF from the same DOCX
    pdf_path = None
    if make_pdf:
        pdf_path = convert_to_pdf(docx_path, out)

    return {"docx": docx_path, "pdf": pdf_path, "run": run}
