"""Chart builders. Every function renders one matplotlib figure to a PNG file and
returns its path, so the DOCX renderer only ever embeds images (the robust,
reproducible approach for Word + LibreOffice-PDF).

All figures share the same visual system via :mod:`.theme`.
"""

from __future__ import annotations

from .builders import (
    ChartBundle,
    build_all_charts,
)

__all__ = ["ChartBundle", "build_all_charts"]
