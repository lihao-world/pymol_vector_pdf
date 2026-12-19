# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path
from typing import ClassVar

import pytest
from PIL import Image, ImageDraw

from pdf_checks import open_document, render_page
from pymol_vector_pdf.core import (
    ExportResult,
    normalize_background,
    parse_bool,
    png_dimensions,
    resolve_output_path,
    validate_dimensions,
    validate_dpi,
    validate_supersample,
    vectorize_png_to_pdf,
)
from pymol_vector_pdf.gui import FormValues, format_size_hint, parse_form_values


class FakeCmd:
    COLORS: ClassVar[dict[str, tuple[float, float, float]]] = {
        "white": (1.0, 1.0, 1.0),
        "black": (0.0, 0.0, 0.0),
        "teal": (0.0, 0.75, 0.75),
    }

    def get_color_tuple(self, name):
        if name in self.COLORS:
            return self.COLORS[name]
        raise KeyError(name)


def make_shapes_png(path: Path, size=(400, 300)) -> Path:
    image = Image.new("RGB", size, (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.rectangle([40, 40, 199, 179], fill=(255, 0, 0))
    draw.ellipse([200, 60, 359, 239], fill=(0, 0, 255))
    draw.rectangle([20, 250, 120, 280], fill=(0, 160, 0))
    image.save(path, dpi=(300, 300))
    return path


class TestValidation:
    @pytest.mark.parametrize(
        ("width", "height", "expected"),
        [
            (2400, 1800, (2400, 1800)),
            ("1200", "900", (1200, 900)),
            (64, 12000, (64, 12000)),
            (300.0, 200.0, (300, 200)),
        ],
    )
    def test_valid_dimensions(self, width, height, expected):
        assert validate_dimensions(width, height) == expected

    @pytest.mark.parametrize(
        ("width", "height"),
        [
            (63, 100),
            (100, 12001),
            (0, 100),
            (-10, 100),
            (True, 100),
            (100.5, 100),
            ("abc", 100),
            (None, 100),
        ],
    )
    def test_invalid_dimensions(self, width, height):
        with pytest.raises(ValueError):
            validate_dimensions(width, height)

    @pytest.mark.parametrize("value,expected", [(36, 36.0), (300, 300.0), ("600", 600.0), (2400, 2400.0)])
    def test_valid_dpi(self, value, expected):
        assert validate_dpi(value) == expected

    @pytest.mark.parametrize("value", [35, 2401, 0, -300, "abc", True, None, float("nan"), float("inf")])
    def test_invalid_dpi(self, value):
        with pytest.raises(ValueError):
            validate_dpi(value)

    @pytest.mark.parametrize("value", [True, False, 1, 0, "1", "0", "on", "off", "yes", "no", "true", "FALSE"])
    def test_parse_bool_valid(self, value):
        assert parse_bool(value) in (True, False)

    def test_parse_bool_values(self):
        assert parse_bool("on") is True
        assert parse_bool("off") is False
        assert parse_bool(1) is True
        assert parse_bool(0) is False

    @pytest.mark.parametrize("value", ["maybe", 2, None, [], ""])
    def test_parse_bool_invalid(self, value):
        with pytest.raises(ValueError):
            parse_bool(value)

    @pytest.mark.parametrize(
        ("value", "expected"),
        [(1, 1), (2, 2), (3, 3), ("2", 2), ("2x", 2), ("3X", 3), (2.0, 2)],
    )
    def test_validate_supersample_valid(self, value, expected):
        assert validate_supersample(value) == expected

    @pytest.mark.parametrize("value", [0, 4, -1, "0x", "abc", 2.5, True, None])
    def test_validate_supersample_invalid(self, value):
        with pytest.raises(ValueError):
            validate_supersample(value)


class TestOutputPath:
    def test_appends_pdf_extension(self, tmp_path):
        result = resolve_output_path(tmp_path / "figure")
        assert result == tmp_path / "figure.pdf"

    def test_keeps_existing_pdf_extension(self, tmp_path):
        assert resolve_output_path(tmp_path / "figure.pdf") == tmp_path / "figure.pdf"
        assert resolve_output_path(tmp_path / "FIGURE.PDF") == tmp_path / "FIGURE.PDF"

    def test_strips_quotes_and_whitespace(self, tmp_path):
        result = resolve_output_path(f'  "{tmp_path / "my figure.pdf"}"  ')
        assert result == tmp_path / "my figure.pdf"

    def test_creates_absolute_path(self):
        assert Path(resolve_output_path("relative_figure.pdf")).is_absolute()

    def test_rejects_other_extensions(self, tmp_path):
        with pytest.raises(ValueError, match="must end with .pdf"):
            resolve_output_path(tmp_path / "figure.png")

    def test_rejects_directory(self, tmp_path):
        with pytest.raises(ValueError, match="directory"):
            resolve_output_path(tmp_path)

    @pytest.mark.parametrize("value", ["", "   ", None, '""'])
    def test_rejects_empty(self, value):
        with pytest.raises(ValueError):
            resolve_output_path(value)


class TestBackground:
    def test_auto_and_current(self):
        spec = normalize_background(FakeCmd(), "auto")
        assert (spec.kind, spec.color, spec.transparent) == ("current", None, False)
        assert normalize_background(FakeCmd(), "CURRENT").kind == "current"

    def test_transparent(self):
        spec = normalize_background(FakeCmd(), "transparent")
        assert spec.kind == "transparent" and spec.transparent is True
        assert normalize_background(FakeCmd(), "none").kind == "transparent"

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("#ff0000", "0xff0000"),
            ("#0f8", "0x00ff88"),
            ("ff8800", "0xff8800"),
            ("0x123abc", "0x123abc"),
            ("white", "0xffffff"),
            ("teal", "0x00bfbf"),
        ],
    )
    def test_opaque_values(self, value, expected):
        spec = normalize_background(FakeCmd(), value)
        assert spec.kind == "opaque"
        assert spec.color == expected
        assert spec.transparent is False

    def test_unknown_colour_raises(self):
        with pytest.raises(ValueError, match="Unknown background"):
            normalize_background(FakeCmd(), "not-a-colour")
        with pytest.raises(ValueError):
            normalize_background(FakeCmd(), "#12")


class TestPngVectorize:
    def test_png_dimensions(self, tmp_path):
        png = make_shapes_png(tmp_path / "shapes.png", size=(400, 300))
        assert png_dimensions(png) == (400, 300)

    def test_png_dimensions_rejects_non_png(self, tmp_path):
        bad = tmp_path / "bad.png"
        bad.write_bytes(b"not a png")
        with pytest.raises(ValueError, match="valid PNG"):
            png_dimensions(bad)

    def test_vectorize_shapes_png(self, tmp_path):
        pytest.importorskip("vtracer")
        png = make_shapes_png(tmp_path / "shapes.png")
        pdf = tmp_path / "shapes.pdf"
        svg = tmp_path / "shapes.svg"
        result = vectorize_png_to_pdf(png, pdf, dpi=200, detail="balanced", svg_output=svg)

        assert pdf.is_file() and pdf.stat().st_size > 1000
        assert svg.is_file() and "<path" in svg.read_text(encoding="utf-8")
        assert result.path_count >= 2
        assert result.page_width_pt == pytest.approx(400 / 200 * 72)
        assert result.page_height_pt == pytest.approx(300 / 200 * 72)
        assert result.width_px == 400 and result.height_px == 300
        assert result.pdf_bytes == pdf.stat().st_size

        doc = open_document(pdf)
        page = doc[0]
        assert doc.page_count == 1
        assert len(page.get_images(full=True)) == 0
        assert len(page.get_drawings()) == result.path_count
        assert page.rect.width == pytest.approx(144.0)
        assert page.rect.height == pytest.approx(108.0)
        assert doc.metadata["title"] == "shapes"
        assert "PyMOL Vector PDF Exporter" in doc.metadata["producer"]

        pixels, pix = render_page(doc, dpi=200, alpha=False)
        assert (pix.width, pix.height) == (400, 300)
        red = pixels[100, 100]
        blue = pixels[150, 280]
        green = pixels[265, 60]
        assert int(red[0]) > 220 and int(red[1]) < 40 and int(red[2]) < 40
        assert int(blue[2]) > 220 and int(blue[0]) < 40 and int(blue[1]) < 40
        assert int(green[1]) > 120 and int(green[0]) < 40 and int(green[2]) < 40
        assert tuple(pixels[10, 380]) == (255, 255, 255)
        doc.close()

    def test_unicode_output_filename_and_title(self, tmp_path):
        pytest.importorskip("vtracer")
        png = make_shapes_png(tmp_path / "输入 图片.png")
        pdf = tmp_path / "矢量 输出.pdf"
        result = vectorize_png_to_pdf(png, pdf, dpi=150, detail="compact")
        assert Path(result.output).is_file()
        doc = open_document(pdf)
        assert doc.metadata["title"] == "矢量 输出"
        assert len(doc[0].get_images(full=True)) == 0
        doc.close()

    def test_preset_changes_path_count_or_size(self, tmp_path):
        pytest.importorskip("vtracer")
        png = make_shapes_png(tmp_path / "shapes.png")
        compact = vectorize_png_to_pdf(png, tmp_path / "compact.pdf", detail="compact")
        fine = vectorize_png_to_pdf(png, tmp_path / "fine.pdf", detail="fine")
        # "fine" keeps more shading layers; it should not produce fewer paths.
        assert fine.path_count >= compact.path_count
        assert fine.path_count > 0

    def test_dimension_mismatch_raises(self, tmp_path):
        png = make_shapes_png(tmp_path / "shapes.png")
        with pytest.raises(ValueError, match="dimensions"):
            vectorize_png_to_pdf(png, tmp_path / "out.pdf", width_px=399, height_px=300)

    def test_supersample_and_isolated_worker(self, tmp_path):
        pytest.importorskip("vtracer")
        base = make_shapes_png(tmp_path / "base.png", size=(400, 300))
        big = tmp_path / "shapes_2x.png"
        Image.open(base).resize((800, 600), Image.Resampling.LANCZOS).save(big)

        pdf = tmp_path / "supersampled.pdf"
        svg = tmp_path / "supersampled.svg"
        result = vectorize_png_to_pdf(
            big,
            pdf,
            width_px=400,
            height_px=300,
            dpi=200,
            detail="balanced",
            supersample=2,
            isolated=True,
            svg_output=svg,
        )
        assert result.supersample == 2
        assert (result.width_px, result.height_px) == (400, 300)
        assert result.page_width_pt == pytest.approx(144.0)
        assert result.page_height_pt == pytest.approx(108.0)
        assert svg.is_file() and "<path" in svg.read_text(encoding="utf-8")

        doc = open_document(pdf)
        assert doc.page_count == 1
        assert doc[0].rect.width == pytest.approx(144.0)
        assert doc[0].rect.height == pytest.approx(108.0)
        assert len(doc[0].get_images(full=True)) == 0
        assert len(doc[0].get_drawings()) == result.path_count
        pixels, pix = render_page(doc, dpi=200, alpha=False)
        assert (pix.width, pix.height) == (400, 300)
        red = pixels[100, 100]
        blue = pixels[150, 280]
        assert int(red[0]) > 220 and int(red[1]) < 40
        assert int(blue[2]) > 220 and int(blue[0]) < 40
        doc.close()

    def test_supersample_dimension_mismatch_raises(self, tmp_path):
        png = make_shapes_png(tmp_path / "shapes.png", size=(400, 300))
        with pytest.raises(ValueError, match="dimensions"):
            vectorize_png_to_pdf(
                png, tmp_path / "out.pdf", width_px=400, height_px=300, supersample=2
            )

    def test_missing_input_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            vectorize_png_to_pdf(tmp_path / "missing.png", tmp_path / "out.pdf")


class TestFormValues:
    def test_parse_valid_form(self, tmp_path):
        values = FormValues(
            filename=str(tmp_path / "demo"),
            width="2400",
            height="1800",
            dpi="300",
            detail="fine",
            background="#ffffff",
            ray=True,
            keep_work=False,
        )
        parsed = parse_form_values(values)
        assert parsed["filename"] == str(tmp_path / "demo.pdf")
        assert (parsed["width"], parsed["height"], parsed["dpi"]) == (2400, 1800, 300.0)
        assert parsed["detail"] == "fine"
        assert parsed["background"] == "#ffffff"
        assert parsed["ray"] is True and parsed["keep_work"] is False

    def test_parse_form_defaults_background(self, tmp_path):
        values = FormValues(str(tmp_path / "x.pdf"), "1000", "800", "150", background="  ")
        assert parse_form_values(values)["background"] == "auto"

    def test_parse_form_propagates_errors(self, tmp_path):
        with pytest.raises(ValueError):
            parse_form_values(FormValues(str(tmp_path / "x.pdf"), "10", "800", "150"))
        with pytest.raises(ValueError):
            parse_form_values(FormValues(str(tmp_path / "x.pdf"), "1000", "800", "150", detail="bogus"))
        with pytest.raises(ValueError):
            parse_form_values(FormValues(str(tmp_path / "x.png"), "1000", "800", "150"))

    def test_size_hint(self):
        assert "8.00 x 6.00 in" in format_size_hint("2400", "1800", "300")
        assert "20.32 x 15.24 cm" in format_size_hint("2400", "1800", "300")
        assert "between 64 and 12000" in format_size_hint("10", "1800", "300")

    def test_export_result_summary(self):
        result = ExportResult(
            output="C:/tmp/demo.pdf",
            width=2400,
            height=1800,
            dpi=300.0,
            detail="balanced",
            background="transparent",
            ray=True,
            transparent=True,
            path_count=42,
            pdf_bytes=2048,
            png_bytes=4096,
            elapsed_seconds=1.25,
            page_width_pt=576.0,
            page_height_pt=432.0,
            warning="example warning",
        )
        summary = result.summary()
        assert "Vector PDF written: C:/tmp/demo.pdf" in summary
        assert "2400 x 1800 px @ 300 DPI = 576.00 x 432.00 pt" in summary
        assert "8.00 x 6.00 in" in summary
        assert "Vector paths: 42 | embedded raster images: 0" in summary
        assert "Warning: example warning" in summary
        assert (result.width_inches, result.height_inches) == (8.0, 6.0)
