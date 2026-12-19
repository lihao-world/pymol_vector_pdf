# -*- coding: utf-8 -*-
from __future__ import annotations

import numpy as np
import pytest

from pdf_checks import open_bytes, render_page
from pymol_vector_pdf.pdf import (
    VectorPath,
    build_pdf,
    parse_hex_color,
    svg_path_to_pdf,
)


class TestParseHexColor:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("#000000", (0, 0, 0)),
            ("#ffffff", (255, 255, 255)),
            ("#FF8000", (255, 128, 0)),
            ("#abc", (170, 187, 204)),
            (" #123456 ", (18, 52, 86)),
        ],
    )
    def test_valid(self, value, expected):
        assert parse_hex_color(value) == expected

    @pytest.mark.parametrize("value", ["", "#12", "#12345", "red", "#gggggg", "0x112233"])
    def test_invalid(self, value):
        with pytest.raises(ValueError):
            parse_hex_color(value)


class TestSvgPathToPdf:
    def test_absolute_lines_and_close(self):
        assert svg_path_to_pdf("M10,20 L30,40 H50 V60 Z") == "\n".join(
            ["10 20 m", "30 40 l", "50 40 l", "50 60 l", "h"]
        )

    def test_relative_commands(self):
        assert svg_path_to_pdf("m10 20 l5 5 h10 v-10 z") == "\n".join(
            ["10 20 m", "15 25 l", "25 25 l", "25 15 l", "h"]
        )

    def test_implicit_lineto_after_moveto(self):
        assert svg_path_to_pdf("M1 2 3 4 5 6") == "\n".join(
            ["1 2 m", "3 4 l", "5 6 l"]
        )

    def test_cubic_and_smooth_cubic(self):
        assert svg_path_to_pdf("M0 0 C1 2 3 4 5 6 S 9 10 11 12") == "\n".join(
            [
                "0 0 m",
                "1 2 3 4 5 6 c",
                "7 8 9 10 11 12 c",
            ]
        )

    def test_smooth_cubic_without_previous_curve_uses_current_point(self):
        assert svg_path_to_pdf("M0 0 L2 2 S4 6 8 8") == "\n".join(
            ["0 0 m", "2 2 l", "2 2 4 6 8 8 c"]
        )

    def test_quadratic_and_smooth_quadratic(self):
        assert svg_path_to_pdf("M0 0 Q 3 6 6 0 T 12 0") == "\n".join(
            [
                "0 0 m",
                "2 4 4 4 6 0 c",
                "8 -4 10 -4 12 0 c",
            ]
        )

    def test_relative_cubic(self):
        assert svg_path_to_pdf("M10 10 c1 0 2 0 3 0") == "\n".join(
            ["10 10 m", "11 10 12 10 13 10 c"]
        )

    def test_multiple_subpaths(self):
        result = svg_path_to_pdf("M0 0 L10 0 Z M20 0 L30 0 Z")
        assert result.count(" m") == 2
        assert result.count("\nh") == 2

    def test_empty_path(self):
        assert svg_path_to_pdf("") == ""

    def test_arcs_are_rejected_explicitly(self):
        with pytest.raises(ValueError, match="arc"):
            svg_path_to_pdf("M0 0 A 5 5 0 0 1 10 10")

    def test_truncated_path_raises(self):
        with pytest.raises(ValueError):
            svg_path_to_pdf("M0 0 L10")


class TestBuildPdf:
    def _sample_paths(self):
        return [
            VectorPath("M0 0 L200 0 L200 200 L0 200 Z", (255, 0, 0)),
            VectorPath("M100 100 L300 100 L300 300 L100 300 Z", (0, 0, 255), even_odd=True),
        ]

    def test_structure_and_page_size(self):
        result = build_pdf(
            self._sample_paths(),
            width_px=600,
            height_px=400,
            dpi=300,
            title="测试 Vector PDF",
        )
        assert result.data.startswith(b"%PDF-1.4")
        assert b"/Subtype /Image" not in result.data
        assert b"/XObject" not in result.data
        assert result.path_count == 2
        assert result.page_width_pt == pytest.approx(144.0)
        assert result.page_height_pt == pytest.approx(96.0)

        doc = open_bytes(result.data)
        assert doc.page_count == 1
        page = doc[0]
        assert page.rect.width == pytest.approx(144.0)
        assert page.rect.height == pytest.approx(96.0)
        assert len(page.get_images(full=True)) == 0
        assert len(page.get_drawings()) == 2
        assert doc.metadata["title"] == "测试 Vector PDF"
        assert "PyMOL Vector PDF Exporter" in doc.metadata["producer"]
        assert doc.metadata["creator"] == "PyMOL"
        doc.close()

    def test_rendered_pixels_reflect_paint_order(self):
        result = build_pdf(self._sample_paths(), width_px=600, height_px=400, dpi=300)
        doc = open_bytes(result.data)
        pixels, pix = render_page(doc, dpi=300, alpha=False)
        assert (pix.width, pix.height) == (600, 400)
        assert tuple(pixels[50, 50]) == (255, 0, 0)  # red only
        assert tuple(pixels[150, 150]) == (0, 0, 255)  # blue painted over red
        assert tuple(pixels[350, 350]) == (255, 255, 255)  # untouched white page
        doc.close()

    def test_transparent_page_has_no_background(self):
        result = build_pdf(
            [VectorPath("M100 100 L200 100 L200 200 L100 200 Z", (255, 0, 0))],
            width_px=400,
            height_px=400,
            dpi=300,
        )
        doc = open_bytes(result.data)
        pixels, _pix = render_page(doc, dpi=300, alpha=True)
        assert tuple(pixels[20, 20]) == (0, 0, 0, 0)
        assert tuple(pixels[160, 160]) == (255, 0, 0, 255)
        doc.close()

    def test_deterministic_output(self):
        kwargs = dict(width_px=600, height_px=400, dpi=300, title="same")
        first = build_pdf(self._sample_paths(), **kwargs).data
        second = build_pdf(self._sample_paths(), **kwargs).data
        assert first == second

    def test_page_size_depends_on_dpi_not_pixel_content(self):
        paths = [VectorPath("M0 0 L10 0 L10 10 Z", (0, 0, 0))]
        a = build_pdf(paths, width_px=2400, height_px=1800, dpi=300)
        b = build_pdf(paths, width_px=2400, height_px=1800, dpi=600)
        assert (a.page_width_pt, a.page_height_pt) == (pytest.approx(576.0), pytest.approx(432.0))
        assert (b.page_width_pt, b.page_height_pt) == (pytest.approx(288.0), pytest.approx(216.0))

    def test_supersample_scales_paths_onto_logical_page(self):
        result = build_pdf(
            [VectorPath("M0 0 L200 0 L200 200 L0 200 Z", (255, 0, 0))],
            width_px=200,
            height_px=100,
            dpi=100,
            supersample=2,
        )
        assert result.page_width_pt == pytest.approx(144.0)
        assert result.page_height_pt == pytest.approx(72.0)
        doc = open_bytes(result.data)
        pixels, pix = render_page(doc, dpi=100, alpha=False)
        assert (pix.width, pix.height) == (200, 100)
        # The 200-unit square lives in 2x supersampled coordinates, so it covers
        # only the top-left 100x100 logical pixels (half the page width).
        assert tuple(pixels[50, 50]) == (255, 0, 0)
        assert tuple(pixels[50, 150]) == (255, 255, 255)
        assert tuple(pixels[90, 50]) == (255, 0, 0)
        doc.close()

    @pytest.mark.parametrize("supersample", [0, 4, -1, True, 1.5])
    def test_invalid_supersample_raises(self, supersample):
        with pytest.raises(ValueError):
            build_pdf([], width_px=100, height_px=100, dpi=100, supersample=supersample)

    def test_empty_path_list_produces_valid_blank_pdf(self):
        result = build_pdf([], width_px=200, height_px=100, dpi=100)
        assert result.path_count == 0
        doc = open_bytes(result.data)
        assert doc.page_count == 1
        assert len(doc[0].get_drawings()) == 0
        pixels, _pix = render_page(doc, dpi=72, alpha=False)
        assert np.all(pixels == 255)
        doc.close()

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"width_px": 0, "height_px": 100, "dpi": 100},
            {"width_px": 100, "height_px": -1, "dpi": 100},
            {"width_px": 100, "height_px": 100, "dpi": 0},
        ],
    )
    def test_invalid_geometry_raises(self, kwargs):
        with pytest.raises(ValueError):
            build_pdf([], **kwargs)
