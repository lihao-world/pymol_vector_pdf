# -*- coding: utf-8 -*-
"""Unit tests for editable PDF text labels (no PyMOL session required)."""

from __future__ import annotations

import zlib

import pytest

from pdf_checks import open_document
from pymol_vector_pdf.core import DEFAULT_EDITABLE_TEXT, ExportResult
from pymol_vector_pdf.gui import FormValues, parse_form_values
from pymol_vector_pdf.labels import (
    collect_text_labels,
    encode_winansi,
    label_font_style,
    label_offset_px,
    project_point,
)
from pymol_vector_pdf.pdf import TextLabel, VectorPath, build_pdf, text_width_em

DEFAULT_VIEW = [
    1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0,
    0.0, 0.0, -119.776688, 30.295256, 28.771011, 15.131138,
    94.432854, 145.120529, -20.0,
]
ROTATED_VIEW = [
    0.966, 0.0, -0.259, 0.089, 0.94, 0.33, 0.243, -0.342, 0.908,
    0.0, 0.0, -119.777, 30.295, 28.771, 15.131, 94.433, 145.121, -20.0,
]


class TestProjection:
    def test_default_view_matches_pymol_probe(self):
        # PyMOL 3.2, 640x480, SER 20 CA of 1UBQ: rendered label centre ~ (294.5, 369.5).
        projected = project_point(DEFAULT_VIEW, (28.054, 16.835, 9.21), 640, 480)
        assert projected == pytest.approx((295.7, 369.2), abs=0.3)

    def test_rotated_view_matches_pymol_probe(self):
        # PyMOL 3.2 turned 20 deg about x and 15 deg about y: label centre ~ (269.5, 337.5).
        projected = project_point(ROTATED_VIEW, (28.054, 16.835, 9.21), 640, 480)
        assert projected == pytest.approx((270.6, 337.4), abs=0.4)

    def test_behind_camera_returns_none(self):
        view = list(DEFAULT_VIEW)
        view[11] = 200.0  # camera origin beyond the atom -> negative depth
        assert project_point(view, (28.054, 16.835, 9.21), 640, 480) is None


class TestLabelOffset:
    def test_default_position_is_zero_2d_offset(self):
        assert label_offset_px((0.0, 0.0, 1.75), 24.0) == pytest.approx((0.0, 0.0))

    def test_inner_linear_offsets_match_pymol(self):
        # 640x480, label_size=24: x=1 shifts +47 px, y=1 shifts -17 px (top-down).
        assert label_offset_px((1.0, 0.0, 1.75), 24.0) == pytest.approx((47.0, 0.0))
        assert label_offset_px((0.0, 1.0, 1.75), 24.0) == pytest.approx((0.0, -17.0))

    def test_outer_offsets_saturate_like_pymol(self):
        # Measured: x=2 -> +58.5 px, y=2 -> -28 px; x=-3 -> -70 px.
        assert label_offset_px((2.0, 0.0, 0.0), 24.0) == pytest.approx((58.5, 0.0))
        assert label_offset_px((0.0, 2.0, 0.0), 24.0) == pytest.approx((0.0, -28.5))
        assert label_offset_px((-3.0, 0.0, 0.0), 24.0) == pytest.approx((-70.0, 0.0))

    def test_offsets_scale_with_label_size(self):
        assert label_offset_px((1.0, 1.0, 1.75), 48.0) == pytest.approx((94.0, -34.0))


class TestEncodingAndFonts:
    @pytest.mark.parametrize("text", ["GLY 10", "ASP 20", "Ångström", "µM ± 0.5 °C", "α".replace("α", "a")])
    def test_winansi_accepts_western_text(self, text):
        assert encode_winansi(text) == text.encode("cp1252")

    @pytest.mark.parametrize("text", ["α-helix", "β-sheet", "残基 10", "line1\nline2", "tab\there", ""])
    def test_winansi_rejects_unsupported_text(self, text):
        assert encode_winansi(text) is None

    @pytest.mark.parametrize(
        ("font_id", "expected"),
        [(5, "regular"), (6, "bold"), (7, "italic"), (8, "bolditalic"), (12, "regular"), ("x", "regular"), (None, "regular")],
    )
    def test_font_style_mapping(self, font_id, expected):
        assert label_font_style(font_id) == expected


def _content(result) -> bytes:
    """Return the decompressed PDF content stream of a build_pdf() result."""
    start = result.data.index(b"stream\n") + 7
    end = result.data.index(b"\nendstream", start)
    return zlib.decompress(result.data[start:end])


class FakeCmd:
    """Minimal cmd stand-in for collect_text_labels()."""

    def __init__(self, rows, *, object_size=None, object_font=None, colors=None, object_label_color="front"):
        self.rows = rows
        self.view = DEFAULT_VIEW
        self.object_size = object_size or {}
        self.object_font = object_font or {}
        self.object_label_color = object_label_color
        self.colors = colors or {4: (1.0, 0.0, 0.0), 2: (0.0, 0.0, 1.0), 26: (0.7070707082748413,) * 3, 1: (0.0, 0.0, 0.0), 6: (1.0, 1.0, 0.0), 0: (1.0, 1.0, 1.0), 3: (0.0, 1.0, 0.0)}
        self.selection = None
        self.expression = None

    def get_state(self):
        return 1

    def iterate_state(self, state, selection, expression, space=None):
        self.selection = selection
        self.expression = expression
        assert state == 1
        space["out"].extend(self.rows)

    def get_view(self):
        return self.view

    def get(self, name, obj=None):
        if obj is None:
            if name == "label_size":
                return "14.00000"
            if name == "label_font_id":
                return "5"
            if name == "label_color":
                return self.object_label_color
            raise KeyError(name)
        if name == "label_size":
            return f"{self.object_size.get(obj, 14):.5f}"
        if name == "label_font_id":
            return str(self.object_font.get(obj, 5))
        if name == "label_color":
            return self.object_label_color
        raise KeyError(name)

    def get_color_tuple(self, value):
        if isinstance(value, str):
            return {"red": (1.0, 0.0, 0.0), "black": (0.0, 0.0, 0.0), "yellow": (1.0, 1.0, 0.0), "white": (1.0, 1.0, 1.0), "blue": (0.0, 0.0, 1.0)}[value]
        return self.colors.get(int(value))


def _row(text="GLY 10", *, model="ubq", atom_color=26, label_color=4, s_size=24.0, s_font=5, pos=(0.0, 0.0, 1.75), outline=None):
    # index, model, label, atom color, x, y, z, s.label_color, s.label_size, s.label_font_id, s.label_position, s.label_outline_color
    return (76, model, text, atom_color, 28.054, 16.835, 9.21, label_color, s_size, s_font, pos, outline)


class TestCollectTextLabels:
    def test_uses_object_level_size_and_font_not_selection_level(self):
        # PyMOL renders label_size/label_font_id from object-state settings; the
        # per-atom s.label_size can differ (selection-level setting) and must not
        # control the PDF text size.
        cmd = FakeCmd([_row(s_size=48.0, s_font=8)], object_size={"ubq": 20.0}, object_font={"ubq": 6})
        labels, fallback = collect_text_labels(cmd, width=640, height=480)
        assert fallback is None and len(labels) == 1
        label = labels[0]
        assert cmd.selection == "rep labels"
        assert label.text == "GLY 10"
        assert label.font == "bold"
        assert label.font_size == pytest.approx(20.0)  # 20 * 480/480
        # Explicit colours are used exactly as configured.
        assert label.fill == (255, 0, 0)
        assert label.outline is None

    def test_default_label_color_is_black_not_atom_color(self):
        # With no label_color set anywhere the PDF label is black regardless of
        # the atom colour (e.g. atom colour blue must not leak into the label).
        cmd = FakeCmd([_row(label_color=None, atom_color=2)])
        labels, _ = collect_text_labels(cmd, width=640, height=480)
        assert labels[0].fill == (0, 0, 0)

    def test_object_or_global_label_color_overrides_default(self):
        # s.label_color is None for object/global settings; cmd.get("label_color", model)
        # must be consulted before falling back to default black.
        for setting, expected in [("white", (255, 255, 255)), ("red", (255, 0, 0)), ("yellow", (255, 255, 0)), ("black", (0, 0, 0))]:
            cmd = FakeCmd([_row(label_color=None, atom_color=26)], object_label_color=setting)
            labels, _ = collect_text_labels(cmd, width=640, height=480)
            assert labels[0].fill == expected, setting

    def test_selection_level_white_and_tuple_color_are_used(self):
        white = FakeCmd([_row(label_color=0, atom_color=26)])
        assert collect_text_labels(white, width=640, height=480)[0][0].fill == (255, 255, 255)
        tuple_red = FakeCmd([_row(label_color=(1.0, 0.0, 0.0), atom_color=26)])
        assert collect_text_labels(tuple_red, width=640, height=480)[0][0].fill == (255, 0, 0)

    def test_label_position_offset_and_tuple_outline(self):
        cmd = FakeCmd([_row(pos=(1.0, 0.0, 1.75), outline=(0.0, 0.0, 0.0))], object_size={"ubq": 24.0})
        labels, _ = collect_text_labels(cmd, width=640, height=480)
        label = labels[0]
        assert label.x == pytest.approx(295.7 + 47.0, abs=0.4)
        assert label.outline == (0, 0, 0)
        assert label.line_width > 0

    def test_no_labels(self):
        assert collect_text_labels(FakeCmd([]), width=640, height=480) == ([], None)

    def test_empty_label_text_ignored(self):
        cmd = FakeCmd([_row(text=""), _row(text="  ")])
        assert collect_text_labels(cmd, width=640, height=480) == ([], None)

    def test_non_winansi_label_triggers_outline_fallback(self):
        cmd = FakeCmd([_row(text="GLY 10"), _row(text="残基 10")])
        labels, fallback = collect_text_labels(cmd, width=640, height=480)
        assert labels == []
        assert fallback is not None and "WinAnsi" in fallback and "outlines" in fallback


class TestPdfTextOutput:
    def _build(self, labels):
        paths = [VectorPath("M 10 10 L 100 10 L 100 100 Z", (200, 200, 200))]
        return build_pdf(
            paths,
            width_px=800,
            height_px=600,
            dpi=200,
            title="labels demo",
            text_labels=labels,
        )

    def test_real_editable_text_objects_and_fonts(self, tmp_path):
        labels = [
            TextLabel("GLY 10", x=200, y=150, font_size=25, fill=(255, 0, 0)),
            TextLabel("ASP (20)", x=400, y=300, font_size=25, fill=(0, 0, 255), font="bold"),
            TextLabel("Å 45 °", x=600, y=450, font_size=18, fill=(0, 128, 0), outline=(0, 0, 0), line_width=1.0),
        ]
        result = self._build(labels)
        assert result.text_count == 3
        assert result.path_count == 1
        pdf = tmp_path / "text.pdf"
        pdf.write_bytes(result.data)
        doc = open_document(pdf)
        page = doc[0]
        assert len(page.get_images(full=True)) == 0
        assert len(page.get_drawings()) == 1
        text = page.get_text()
        for expected in ("GLY 10", "ASP (20)", "Å 45 °"):
            assert expected in text
        fonts = {font[3]: font for font in page.get_fonts()}
        assert "Helvetica" in fonts and "Helvetica-Bold" in fonts
        doc.close()
        # Font objects are appended after the five fixed objects, keeping /Size consistent.
        assert b"/F1 6 0 R" in result.data and b"/F2 7 0 R" in result.data
        assert b"/Size 8" in result.data

    def test_text_is_centered_on_logical_coordinates(self, tmp_path):
        label = TextLabel("GLY 10", x=400, y=300, font_size=25, fill=(1, 2, 3))
        result = self._build([label])
        pdf = tmp_path / "centered.pdf"
        pdf.write_bytes(result.data)
        doc = open_document(pdf)
        page = doc[0]
        # Page is 288 x 216 pt; centre (400,300) px @200dpi -> (144,108) pt.
        words = page.get_text("words")
        x0 = min(w[0] for w in words)
        x1 = max(w[2] for w in words)
        assert (x0 + x1) / 2 == pytest.approx(144.0, abs=1.0)
        # Vertical centre of the cap-height box is 108 pt; fitz word boxes include font bbox.
        assert page.get_text().strip() == "GLY 10"
        doc.close()

    def test_escaping_and_unicode_bytes(self):
        result = self._build([TextLabel("A (B) \\ C Å", x=100, y=100, font_size=12, fill=(0, 0, 0))])
        assert b"(A \\(B\\) \\\\ C \\305) Tj" in _content(result)

    def test_skips_unencodable_or_multiline_labels_safely(self):
        result = self._build([
            TextLabel("α-helix", x=10, y=10, font_size=12),
            TextLabel("two\nlines", x=20, y=20, font_size=12),
            TextLabel("OK", x=30, y=30, font_size=12),
        ])
        assert result.text_count == 1
        content = _content(result)
        assert b"(OK) Tj" in content
        assert b"helix" not in content

    def test_empty_labels_keep_pdf_structure_unchanged(self):
        result = self._build([])
        assert result.text_count == 0
        assert b"/Font" not in result.data
        assert b"BT" not in _content(result)
        assert b"/Size 6" in result.data

    def test_text_width_metrics(self):
        assert text_width_em(b"GLY 10") == pytest.approx(3.391)
        assert text_width_em(b"GLY 10", "bold") > text_width_em(b"GLY 10")


class TestEditableTextConfig:
    def test_default_is_enabled(self):
        assert DEFAULT_EDITABLE_TEXT is True

    def test_form_defaults_and_override(self, tmp_path):
        values = FormValues(str(tmp_path / "a.pdf"), "800", "600", "150")
        parsed = parse_form_values(values)
        assert parsed["editable_text"] is True
        assert parsed["supersample"] == 1

        values.editable_text = False
        assert parse_form_values(values)["editable_text"] is False

    def test_export_result_summary_mentions_editable_labels(self):
        result = ExportResult(
            output="C:/tmp/demo.pdf",
            width=800,
            height=600,
            dpi=200.0,
            detail="fine",
            background="white",
            ray=False,
            transparent=False,
            path_count=42,
            pdf_bytes=2048,
            png_bytes=4096,
            elapsed_seconds=1.0,
            page_width_pt=288.0,
            page_height_pt=216.0,
            text_count=3,
            warning="example warning",
        )
        summary = result.summary()
        assert "Editable text labels: 3" in summary
        assert "example warning" in summary
