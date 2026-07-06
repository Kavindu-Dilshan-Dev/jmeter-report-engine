"""Assemble the full .docx report entirely in code.

Structure (serves every level of reader in one document):
  1. Cover page          — project, verdict badge, date, run summary
  2. Executive summary   — headline, verdict, key numbers, SLA table, top risks
  3. Per-scenario deep-dives — narrative + metrics table + charts
  4. Cross-scenario charts   — throughput/time, errors/time, saturation knee
  5. Appendix            — environment, full aggregate table, methodology, glossary

The builder reads top-to-bottom like the document itself; all the fiddly XML is
in docx_style.py.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

from ..analysis import executive_summary
from ..charts import ChartBundle
from ..model import SLAStatus, TestRun
from . import docx_style as S


def build_docx(run: TestRun, charts: ChartBundle, out_path: str | Path,
               logo_path: str | Path | None = None) -> Path:
    doc = Document()
    _base_styles(doc)

    exec_data = executive_summary(run)

    _cover(doc, run, exec_data, logo_path)
    doc.add_page_break()

    _executive_summary(doc, run, exec_data, charts)
    doc.add_page_break()

    _scenario_sections(doc, run, charts)

    _cross_scenario_charts(doc, charts)

    _appendix(doc, run)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return out


# --------------------------------------------------------------------------- #

def _base_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = "Segoe UI"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor.from_string(S.INK_PRIMARY)


def _verdict_badge(doc, exec_data) -> None:
    status = exec_data["verdict_status"]
    key = status.value
    # a 1x1 table used as a coloured badge box
    t = doc.add_table(rows=1, cols=1)
    t.alignment = 1  # center
    cell = t.rows[0].cells[0]
    S.set_cell_background(cell, S.STATUS_FILL.get(key, S.INK_MUTED))
    S.set_cell_text(cell, f"  OVERALL VERDICT:  {exec_data['verdict']}  ",
                    bold=True, color=S.STATUS_TEXT.get(key, "FFFFFF"),
                    size=14, align="center")


def _cover(doc, run: TestRun, exec_data, logo_path) -> None:
    if logo_path and Path(logo_path).exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(logo_path), width=Inches(2.0))

    for _ in range(2):
        doc.add_paragraph()

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = title.add_run("Performance & Load Test Report")
    r.bold = True
    r.font.size = Pt(28)
    r.font.color.rgb = RGBColor.from_string(S.BRAND)
    r.font.name = "Segoe UI"

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rs = sub.add_run(run.environment.project_name)
    rs.font.size = Pt(16)
    rs.font.color.rgb = RGBColor.from_string(S.INK_SECONDARY)

    doc.add_paragraph()
    _verdict_badge(doc, exec_data)
    doc.add_paragraph()

    # quick facts table
    date_str = (run.environment.execution_date or datetime.now()).strftime("%d %B %Y")
    facts = [
        ["Test executed", date_str],
        ["Scenarios", str(exec_data["counts"]["total"])],
        ["Total requests", f"{exec_data['total_requests']:,}"],
        ["Peak throughput", f"{exec_data['peak_tps']:.1f} TPS ({exec_data['peak_label']})"],
        ["Overall error rate", f"{exec_data['overall_error_pct']:.2f}%"],
        ["Source", run.source_kind or "—"],
    ]
    tbl = doc.add_table(rows=0, cols=2)
    tbl.alignment = 1
    for k, v in facts:
        cells = tbl.add_row().cells
        S.set_cell_background(cells[0], S.ROW_ALT_FILL)
        S.set_cell_text(cells[0], k, bold=True, color=S.INK_SECONDARY, size=10)
        S.set_cell_text(cells[1], v, color=S.INK_PRIMARY, size=10)
    S._set_table_borders(tbl)


def _executive_summary(doc, run: TestRun, exec_data, charts: ChartBundle) -> None:
    S.add_heading(doc, "Executive Summary", level=1)
    doc.add_paragraph(exec_data["headline"])

    # KPI line
    kpi = doc.add_paragraph()
    kpi.alignment = WD_ALIGN_PARAGRAPH.CENTER
    counts = exec_data["counts"]
    for label, val, key in [("PASS", counts["pass"], "PASS"),
                            ("WARN", counts["warn"], "WARN"),
                            ("FAIL", counts["fail"], "FAIL")]:
        run_txt = kpi.add_run(f"   {val} {label}   ")
        run_txt.bold = True
        run_txt.font.size = Pt(13)
        run_txt.font.color.rgb = RGBColor.from_string(S.STATUS_FILL[key])

    S.add_heading(doc, "SLA scorecard", level=2)
    headers = ["Scenario", "Samples", "Err %", "Avg", "p95", "p99", "TPS", "Status"]
    rows = []
    for sc in run.scenarios:
        a = sc.aggregate
        rows.append([
            sc.label, f"{a.samples:,}", f"{a.error_pct:.2f}", f"{a.avg:.0f}",
            f"{a.p95:.0f}", f"{a.p99:.0f}", f"{a.throughput:.1f}",
            sc.sla_status.value,
        ])
    S.styled_table(
        doc, headers, rows,
        col_aligns=["left", "right", "right", "right", "right", "right", "right", "center"],
        status_col=7,
    )
    doc.add_paragraph()

    if charts.sla_overview:
        _image(doc, charts.sla_overview, width=6.6)

    S.add_heading(doc, "Top risks", level=2)
    for risk in exec_data["top_risks"]:
        doc.add_paragraph(risk, style="List Bullet")


def _scenario_sections(doc, run: TestRun, charts: ChartBundle) -> None:
    S.add_heading(doc, "Scenario Results", level=1)
    for sc in run.scenarios:
        badge = sc.sla_status.value
        h = S.add_heading(doc, f"{sc.label}", level=2)
        # inline status chip after the heading
        chip = doc.add_paragraph()
        cr = chip.add_run(f"SLA: {badge}")
        cr.bold = True
        cr.font.color.rgb = RGBColor.from_string(S.STATUS_FILL.get(badge, S.INK_MUTED))

        doc.add_paragraph(sc.narrative)

        # metrics table (vertical key/value for readability)
        a = sc.aggregate
        metrics = [
            ("Samples", f"{a.samples:,}"), ("Errors", f"{a.errors:,} ({a.error_pct:.2f}%)"),
            ("Throughput", f"{a.throughput:.1f} TPS"), ("Average", f"{a.avg:.0f} ms"),
            ("Median", f"{a.median:.0f} ms"), ("90th pct", f"{a.p90:.0f} ms"),
            ("95th pct", f"{a.p95:.0f} ms"), ("99th pct", f"{a.p99:.0f} ms"),
            ("Min / Max", f"{a.min:.0f} / {a.max:.0f} ms"),
            ("Std dev", f"{a.std_dev:.0f} ms"),
            ("Received", f"{a.received_kb_per_sec:.1f} KB/s"),
            ("Sent", f"{a.sent_kb_per_sec:.1f} KB/s"),
        ]
        # render as a 4-column (k,v,k,v) compact grid
        tbl = doc.add_table(rows=0, cols=4)
        S._set_table_borders(tbl)
        for i in range(0, len(metrics), 2):
            cells = tbl.add_row().cells
            S.set_cell_background(cells[0], S.ROW_ALT_FILL)
            S.set_cell_text(cells[0], metrics[i][0], bold=True, color=S.INK_SECONDARY, size=9)
            S.set_cell_text(cells[1], metrics[i][1], size=9)
            if i + 1 < len(metrics):
                S.set_cell_background(cells[2], S.ROW_ALT_FILL)
                S.set_cell_text(cells[2], metrics[i + 1][0], bold=True, color=S.INK_SECONDARY, size=9)
                S.set_cell_text(cells[3], metrics[i + 1][1], size=9)
        doc.add_paragraph()

        # charts side by side-ish (stacked; Word flows them)
        pct = charts.per_scenario_percentiles.get(sc.label)
        dist = charts.per_scenario_distribution.get(sc.label)
        if pct:
            _image(doc, pct, width=5.2)
        if dist:
            _image(doc, dist, width=5.2)
        doc.add_paragraph()


def _cross_scenario_charts(doc, charts: ChartBundle) -> None:
    any_cross = any([charts.throughput_over_time, charts.errors_over_time,
                     charts.saturation_knee])
    if not any_cross:
        return
    doc.add_page_break()
    S.add_heading(doc, "Load Behaviour Across Scenarios", level=1)
    doc.add_paragraph(
        "The charts below combine all scenarios to show how the system behaves "
        "over the course of the test and as concurrency rises. The saturation "
        "curve is the key engineering view: the point where response time turns "
        "sharply upward marks the system's practical capacity limit."
    )
    if charts.saturation_knee:
        S.add_heading(doc, "Saturation curve (capacity limit)", level=2)
        _image(doc, charts.saturation_knee, width=6.6)
    if charts.throughput_over_time:
        S.add_heading(doc, "Throughput over time", level=2)
        _image(doc, charts.throughput_over_time, width=6.6)
    if charts.errors_over_time:
        S.add_heading(doc, "Error rate over time", level=2)
        _image(doc, charts.errors_over_time, width=6.6)


def _appendix(doc, run: TestRun) -> None:
    doc.add_page_break()
    S.add_heading(doc, "Appendix", level=1)

    S.add_heading(doc, "A. Test environment", level=2)
    env = run.environment
    env_rows = [
        ["Project", env.project_name],
        ["Tested by", env.tested_by or "—"],
        ["Tool", env.tool],
        ["Environment", env.environment_name or "—"],
        ["Load generator", env.load_generator or "—"],
        ["Source file", run.source_path or "—"],
    ]
    if env.servers:
        env_rows.append(["Servers", ", ".join(env.servers)])
    tbl = doc.add_table(rows=0, cols=2)
    S._set_table_borders(tbl)
    for k, v in env_rows:
        cells = tbl.add_row().cells
        S.set_cell_background(cells[0], S.ROW_ALT_FILL)
        S.set_cell_text(cells[0], k, bold=True, color=S.INK_SECONDARY, size=9)
        S.set_cell_text(cells[1], v, size=9)
    if env.app_versions:
        doc.add_paragraph()
        doc.add_paragraph("Application versions:", style="Intense Quote")
        for v in env.app_versions:
            doc.add_paragraph(v, style="List Bullet")

    S.add_heading(doc, "B. Full aggregate results", level=2)
    headers = ["Label", "Samples", "Err%", "Avg", "Med", "p90", "p95", "p99",
               "Min", "Max", "TPS"]
    rows = []
    for sc in run.scenarios:
        a = sc.aggregate
        rows.append([sc.label, f"{a.samples:,}", f"{a.error_pct:.2f}",
                     f"{a.avg:.0f}", f"{a.median:.0f}", f"{a.p90:.0f}",
                     f"{a.p95:.0f}", f"{a.p99:.0f}", f"{a.min:.0f}",
                     f"{a.max:.0f}", f"{a.throughput:.1f}"])
    a = run.total
    rows.append(["TOTAL", f"{a.samples:,}", f"{a.error_pct:.2f}", f"{a.avg:.0f}",
                 f"{a.median:.0f}", f"{a.p90:.0f}", f"{a.p95:.0f}", f"{a.p99:.0f}",
                 f"{a.min:.0f}", f"{a.max:.0f}", f"{a.throughput:.1f}"])
    S.styled_table(doc, headers, rows,
                   col_aligns=["left"] + ["right"] * (len(headers) - 1))

    S.add_heading(doc, "C. Methodology & glossary", level=2)
    doc.add_paragraph(
        "TPS (Transactions Per Second) = Total number of requests / total time "
        "taken to receive responses. Throughput is measured over each label's "
        "wall-clock span."
    )
    glossary = [
        ("Percentile (p95)", "95% of requests completed at or below this response time. "
         "SLAs are set on percentiles, not averages, because averages hide the slow tail."),
        ("Error rate", "Fraction of samples JMeter flagged as unsuccessful (HTTP error, "
         "assertion failure, or timeout)."),
        ("Ramp-up", "Time over which virtual users are started; a short ramp-up applies "
         "load more abruptly."),
        ("Saturation knee", "The concurrency level at which response time begins to rise "
         "sharply — the practical capacity limit of the system under test."),
    ]
    for term, desc in glossary:
        p = doc.add_paragraph(style="List Bullet")
        r = p.add_run(f"{term}: ")
        r.bold = True
        p.add_run(desc)

    for note in run.environment.notes:
        doc.add_paragraph(note, style="Intense Quote")


def _image(doc, path, width: float) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(path), width=Inches(width))
