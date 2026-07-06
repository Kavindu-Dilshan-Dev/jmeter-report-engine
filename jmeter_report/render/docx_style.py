"""Low-level python-docx helpers: colours, shaded cells, styled tables, borders.

Kept separate from the document assembly so the builder reads as a document
outline, not a pile of XML incantations. Colours mirror the chart theme so the
document and its figures are visibly one system.
"""

from __future__ import annotations

from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

# palette (hex, no '#') — kept in sync with charts/theme.py
INK_PRIMARY = "0B0B0B"
INK_SECONDARY = "52514E"
INK_MUTED = "898781"
SURFACE = "FCFCFB"
HEADER_FILL = "1F3A5F"        # deep navy header band
HEADER_TEXT = "FFFFFF"
ROW_ALT_FILL = "F4F6F9"      # zebra
GRID = "D9DEE4"

STATUS_FILL = {
    "PASS": "0CA30C",
    "WARN": "FAB219",
    "FAIL": "D03B3B",
    "UNKNOWN": "898781",
}
# text colour that reads on each status fill
STATUS_TEXT = {
    "PASS": "FFFFFF",
    "WARN": "0B0B0B",
    "FAIL": "FFFFFF",
    "UNKNOWN": "FFFFFF",
}

BRAND = "1F3A5F"


def set_cell_background(cell, hex_fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tc_pr.append(shd)


def set_cell_text(cell, text: str, *, bold=False, color=INK_PRIMARY, size=9,
                  align="left", vcenter=True):
    cell.text = ""
    para = cell.paragraphs[0]
    para.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }[align]
    run = para.add_run(str(text))
    run.bold = bold
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    run.font.name = "Segoe UI"
    if vcenter:
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def _set_table_borders(table, color=GRID, sz=4):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tbl_pr.append(borders)


def styled_table(doc, headers: list[str], rows: list[list], *,
                 col_aligns: list[str] | None = None,
                 status_col: int | None = None,
                 width_hints: list[float] | None = None):
    """Create a header-banded, zebra-striped table.

    ``status_col`` — if given, that column's cell in each row is filled with the
    status colour matching its text (PASS/WARN/FAIL).
    """
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table)

    col_aligns = col_aligns or ["left"] + ["center"] * (len(headers) - 1)

    # header row
    for j, h in enumerate(headers):
        c = table.rows[0].cells[j]
        set_cell_background(c, HEADER_FILL)
        set_cell_text(c, h, bold=True, color=HEADER_TEXT, size=9,
                      align=col_aligns[j])

    # body
    for i, row in enumerate(rows):
        cells = table.add_row().cells
        for j, val in enumerate(row):
            c = cells[j]
            if status_col is not None and j == status_col:
                key = str(val).upper()
                set_cell_background(c, STATUS_FILL.get(key, INK_MUTED))
                set_cell_text(c, val, bold=True,
                              color=STATUS_TEXT.get(key, "FFFFFF"),
                              size=9, align="center")
            else:
                if i % 2 == 1:
                    set_cell_background(c, ROW_ALT_FILL)
                set_cell_text(c, val, color=INK_PRIMARY, size=9,
                              align=col_aligns[j])
    return table


def add_heading(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = RGBColor.from_string(BRAND)
        run.font.name = "Segoe UI"
    return h


def add_rule(doc):
    """A thin horizontal rule via a bottom-bordered empty paragraph."""
    p = doc.add_paragraph()
    p_pr = p._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), GRID)
    pbdr.append(bottom)
    p_pr.append(pbdr)
    return p
