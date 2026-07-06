"""Rendering layer: TestRun (+ charts) -> .docx -> .pdf."""

from __future__ import annotations

from .docx_builder import build_docx
from .pdf import convert_to_pdf

__all__ = ["build_docx", "convert_to_pdf"]
