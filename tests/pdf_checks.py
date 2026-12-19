# -*- coding: utf-8 -*-
"""Helpers for inspecting generated PDF files in tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:  # PyMuPDF >= 1.24 exposes the modern package name
    import pymupdf  # type: ignore
except ImportError:  # pragma: no cover - older PyMuPDF
    import fitz as pymupdf  # type: ignore


def open_document(pdf_path: str | Path) -> Any:
    return pymupdf.open(str(pdf_path))


def open_bytes(data: bytes) -> Any:
    return pymupdf.open(stream=data, filetype="pdf")


def render_page(doc: Any, page_index: int = 0, dpi: float = 72.0, alpha: bool = False):
    page = doc[page_index]
    import numpy as np

    pix = page.get_pixmap(dpi=dpi, alpha=alpha)
    channels = 4 if pix.alpha else 3
    array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, channels)
    return array, pix


def pdf_has_raster_images(pdf_path: str | Path) -> bool:
    doc = open_document(pdf_path)
    try:
        return any(page.get_images(full=True) for page in doc)
    finally:
        doc.close()
