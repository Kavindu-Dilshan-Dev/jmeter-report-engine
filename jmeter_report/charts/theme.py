"""Shared chart theme — one visual system across every figure.

Colours come from the validated data-viz reference palette (light-mode column,
which is what a printed Word/PDF deliverable renders on). Roles, not raw hex, are
referenced by the chart modules so the look changes in one place.

Key rules carried over from the data-viz method:
  * Status colours (PASS/WARN/FAIL) are RESERVED and never reused as a series hue.
  * Sequential magnitude (latency percentiles) uses ONE hue, light->dark.
  * Categorical series use the fixed slot order, never cycled/generated.
  * One y-axis per chart (never dual-axis).
  * Recessive hairline grid; thin marks; direct labels where it helps.
"""

from __future__ import annotations

# ---- surfaces & ink ----
SURFACE = "#fcfcfb"
PAGE = "#f9f9f7"
INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"

# ---- status (reserved) ----
STATUS = {
    "PASS": "#0ca30c",
    "WARN": "#fab219",
    "FAIL": "#d03b3b",
    "UNKNOWN": "#898781",
}

# ---- categorical slots (fixed order) ----
CATEGORICAL = [
    "#2a78d6",  # blue
    "#1baf7a",  # aqua
    "#eda100",  # yellow
    "#008300",  # green
    "#4a3aa7",  # violet
    "#e34948",  # red
    "#e87ba4",  # magenta
    "#eb6834",  # orange
]

# ---- sequential blue ramp (light->dark) for percentile magnitude ----
SEQ_BLUE = {
    100: "#cde2fb", 200: "#9ec5f4", 300: "#6da7ec",
    400: "#3987e5", 500: "#256abf", 600: "#184f95", 700: "#0d366b",
}

# Percentile ladder: later percentiles get darker (more magnitude) blue.
PCT_COLORS = {
    "avg": SEQ_BLUE[200],
    "p90": SEQ_BLUE[300],
    "p95": SEQ_BLUE[400],
    "p99": SEQ_BLUE[600],
}

FONT_FAMILY = ["Segoe UI", "DejaVu Sans", "Arial", "sans-serif"]


def apply_rcparams() -> None:
    """Set global matplotlib style for a clean, modern, print-ready look."""
    import matplotlib as mpl

    mpl.rcParams.update({
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "font.family": "sans-serif",
        "font.sans-serif": FONT_FAMILY,
        "font.size": 10,
        "text.color": INK_PRIMARY,
        "axes.edgecolor": BASELINE,
        "axes.labelcolor": INK_SECONDARY,
        "axes.titlecolor": INK_PRIMARY,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.grid": True,
        "axes.grid.axis": "y",
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": INK_MUTED,
        "ytick.color": INK_MUTED,
        "xtick.labelcolor": INK_SECONDARY,
        "ytick.labelcolor": INK_SECONDARY,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": False,
        "legend.fontsize": 9,
        "figure.dpi": 110,
    })


def status_color(status) -> str:
    """Accepts an SLAStatus enum or its string value."""
    key = getattr(status, "value", status)
    return STATUS.get(str(key), STATUS["UNKNOWN"])


def series_color(i: int) -> str:
    """Categorical colour by fixed slot; folds anything past 8 to grey (never
    generates a new hue — the data-viz non-negotiable)."""
    if 0 <= i < len(CATEGORICAL):
        return CATEGORICAL[i]
    return INK_MUTED
