# -*- coding: utf-8 -*-
"""End-to-end tests that drive PyMOL headlessly with real PDB examples."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pytest

from pdf_checks import open_document, render_page
from pymol_vector_pdf import __version__

pytestmark = pytest.mark.integration


def wait_for_file(path: Path, timeout: float = 40.0) -> None:
    deadline = time.monotonic() + timeout
    last_size = -1
    while time.monotonic() < deadline:
        if path.is_file() and path.stat().st_size > 100:
            size = path.stat().st_size
            if size == last_size:
                return
            last_size = size
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {path}")


def load_cartoon(cmd, examples_data: Path) -> None:
    cmd.reinitialize()
    cmd.load(str(examples_data / "1UBQ.pdb"), "ubq")
    cmd.hide("everything")
    cmd.show("cartoon", "ubq")
    cmd.spectrum("count", "rainbow", "ubq", byres=1)
    cmd.orient("ubq")
    cmd.zoom("ubq", 2)


def load_sticks(cmd, examples_data: Path) -> None:
    cmd.reinitialize()
    cmd.load(str(examples_data / "1CRN.pdb"), "crambin")
    cmd.hide("everything")
    cmd.show("sticks", "crambin")
    cmd.color("cyan", "crambin")
    cmd.orient("crambin")
    cmd.zoom("crambin", 2)


def test_plugin_metadata_and_commands(pymol_cmd):
    from pymol.plugins import PluginInfo

    plugin_file = Path(__file__).resolve().parents[1] / "src" / "pymol_vector_pdf" / "__init__.py"
    info = PluginInfo("pymol_vector_pdf", str(plugin_file), "temporary_test_module")
    metadata = info.get_metadata()
    assert metadata["Name"] == "Vector PDF Exporter"
    assert metadata["Version"] == __version__
    assert metadata["License"] == "MIT"

    assert "pdf" in pymol_cmd.keyword
    assert "vector_pdf" in pymol_cmd.keyword
    assert callable(pymol_cmd.pdf)
    assert callable(pymol_cmd.vector_pdf)
    assert callable(pymol_cmd.vector_pdf_gui)


def test_pdf_command_png_style_positional_args(pymol_cmd, examples_data, tmp_path):
    load_sticks(pymol_cmd, examples_data)
    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", 1)

    # Direct API: filename, width, height, dpi, ray — same order as cmd.png.
    direct = tmp_path / "pdf_direct"
    returned = pymol_cmd.pdf(
        str(direct),
        800,
        600,
        200,
        0,
        detail="compact",
        background="white",
        quiet=1,
    )
    direct_pdf = tmp_path / "pdf_direct.pdf"
    assert Path(returned) == direct_pdf.resolve()
    doc = open_document(direct_pdf)
    assert doc.page_count == 1
    assert doc[0].rect.width == pytest.approx(288.0)
    assert doc[0].rect.height == pytest.approx(216.0)
    assert len(doc[0].get_images(full=True)) == 0
    assert len(doc[0].get_drawings()) > 0
    doc.close()

    # PyMOL command-line parser: positional png-style arguments plus keywords.
    cli = tmp_path / "pdf_cli.pdf"
    pymol_cmd.do(
        f'pdf "{cli.as_posix()}", 640, 480, 150, 0, background=white, quiet=1'
    )
    wait_for_file(cli)
    doc = open_document(cli)
    assert doc.page_count == 1
    assert doc[0].rect.width == pytest.approx(307.2)
    assert doc[0].rect.height == pytest.approx(230.4)
    assert len(doc[0].get_images(full=True)) == 0
    assert len(doc[0].get_drawings()) > 0
    doc.close()


def test_export_cartoon_white_background(pymol_cmd, examples_data, tmp_path):
    load_cartoon(pymol_cmd, examples_data)
    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", 1)
    pymol_cmd.set("ray_shadows", 0)

    before_bg = pymol_cmd.get("bg_rgb")
    before_opaque = pymol_cmd.get("opaque_background")

    pdf = tmp_path / "ubiquitin_cartoon.pdf"
    returned = pymol_cmd.vector_pdf(
        str(pdf),
        width=1200,
        height=900,
        dpi=300,
        detail="balanced",
        background="white",
        ray=1,
        quiet=1,
    )
    assert Path(returned) == pdf.resolve()
    assert pdf.is_file() and pdf.stat().st_size > 5000

    doc = open_document(pdf)
    assert doc.page_count == 1
    page = doc[0]
    assert page.rect.width == pytest.approx(288.0)
    assert page.rect.height == pytest.approx(216.0)
    assert len(page.get_images(full=True)) == 0
    assert len(page.get_drawings()) >= 100
    assert doc.metadata["title"] == "ubiquitin_cartoon"
    assert "PyMOL Vector PDF Exporter" in doc.metadata["producer"]

    pixels, _pix = render_page(doc, dpi=150, alpha=False)
    non_white = np.any(pixels[:, :, :3] < 245, axis=2)
    assert 0.03 < float(non_white.mean()) < 0.95
    # Rainbow cartoon must contain multiple distinct hues.
    vivid = pixels[:, :, :3].max(axis=2) - pixels[:, :, :3].min(axis=2)
    assert int((vivid > 60).sum()) > 1000
    doc.close()

    # User settings must be restored after the export.
    assert pymol_cmd.get("bg_rgb") == before_bg
    assert pymol_cmd.get("opaque_background") == before_opaque


def test_transparent_background_and_alpha(pymol_cmd, examples_data, tmp_path):
    load_sticks(pymol_cmd, examples_data)
    pymol_cmd.bg_color("black")
    pymol_cmd.set("opaque_background", 0)

    pdf = tmp_path / "crambin_transparent.pdf"
    pymol_cmd.vector_pdf(
        str(pdf),
        width=800,
        height=600,
        dpi=200,
        detail="compact",
        background="transparent",
        ray=0,
        quiet=1,
    )

    doc = open_document(pdf)
    page = doc[0]
    assert len(page.get_images(full=True)) == 0
    assert len(page.get_drawings()) > 0
    pixels, pix = render_page(doc, dpi=200, alpha=True)
    assert (pix.width, pix.height) == (800, 600)
    assert int(pixels[0, 0, 3]) == 0
    assert int(pixels[-1, -1, 3]) == 0
    visible = pixels[:, :, 3] > 16
    assert 0.01 < float(visible.mean()) < 0.9
    doc.close()

    # Settings are still the original transparent/black combination.
    assert str(pymol_cmd.get("opaque_background")).lower() in ("off", "0")
    assert str(pymol_cmd.get("bg_rgb")).lower() in ("black", "0x000000")


def test_auto_background_respects_current_settings(pymol_cmd, examples_data, tmp_path):
    load_sticks(pymol_cmd, examples_data)
    pymol_cmd.bg_color("black")
    pymol_cmd.set("opaque_background", 0)
    transparent_pdf = tmp_path / "auto_transparent.pdf"
    pymol_cmd.vector_pdf(
        str(transparent_pdf),
        width=640,
        height=480,
        dpi=150,
        detail="compact",
        background="auto",
        ray=0,
        quiet=1,
    )
    doc = open_document(transparent_pdf)
    pixels, _pix = render_page(doc, dpi=150, alpha=True)
    assert int(pixels[0, 0, 3]) == 0
    doc.close()

    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", "on")
    opaque_pdf = tmp_path / "auto_opaque.pdf"
    pymol_cmd.vector_pdf(
        str(opaque_pdf),
        width=640,
        height=480,
        dpi=150,
        detail="compact",
        background="auto",
        ray=0,
        quiet=1,
    )
    doc = open_document(opaque_pdf)
    pixels, _pix = render_page(doc, dpi=150, alpha=True)
    corner = tuple(int(v) for v in pixels[0, 0])
    assert corner[3] == 255
    assert all(channel >= 250 for channel in corner[:3])
    doc.close()


def test_keep_work_extension_and_custom_colour(pymol_cmd, examples_data, tmp_path):
    load_sticks(pymol_cmd, examples_data)
    target_without_suffix = tmp_path / "crambin_navy"
    returned = pymol_cmd.vector_pdf(
        str(target_without_suffix),
        width=800,
        height=600,
        dpi=200,
        detail="compact",
        background="#102030",
        ray=0,
        keep_work=1,
        quiet=1,
    )
    pdf = tmp_path / "crambin_navy.pdf"
    assert Path(returned) == pdf.resolve()
    assert pdf.is_file()
    assert (tmp_path / "crambin_navy_pymol.png").is_file()
    assert (tmp_path / "crambin_navy_traced.svg").is_file()
    assert (tmp_path / "crambin_navy_pymol.png").stat().st_size > 1000
    assert "<path" in (tmp_path / "crambin_navy_traced.svg").read_text(encoding="utf-8")

    doc = open_document(pdf)
    assert len(doc[0].get_images(full=True)) == 0
    pixels, _pix = render_page(doc, dpi=200, alpha=False)
    # VTracer clusters colours slightly, so allow a few levels of tolerance.
    corner = tuple(int(v) for v in pixels[5, 5])
    assert all(abs(a - b) <= 4 for a, b in zip(corner, (16, 32, 48))), corner
    doc.close()


def test_command_line_parser_executes_vector_pdf(pymol_cmd, examples_data, tmp_path):
    load_sticks(pymol_cmd, examples_data)
    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", 1)
    pdf = tmp_path / "cli output.pdf"
    command = (
        f'vector_pdf "{pdf.as_posix()}", width=640, height=480, dpi=150, '
        "detail=compact, background=white, ray=0, quiet=1"
    )
    pymol_cmd.do(command)
    wait_for_file(pdf)

    doc = open_document(pdf)
    assert doc.page_count == 1
    assert len(doc[0].get_images(full=True)) == 0
    assert len(doc[0].get_drawings()) > 0
    doc.close()


def test_editable_text_labels_default_and_outline_fallback(pymol_cmd, examples_data, tmp_path):
    from pymol_vector_pdf import export_vector_pdf

    load_cartoon(pymol_cmd, examples_data)
    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", 1)
    pymol_cmd.set("label_size", 20)
    pymol_cmd.set("label_font_id", 5)
    pymol_cmd.label("resi 10 and name CA", '"GLY 10"')
    pymol_cmd.set("label_color", "red", "resi 10 and name CA")
    pymol_cmd.label("resi 20 and name CA", '"ASP 20"')
    pymol_cmd.set("label_color", "blue", "resi 20 and name CA")

    # Default: visible labels become real, editable PDF text (not traced outlines).
    editable_pdf = tmp_path / "editable_labels.pdf"
    result = export_vector_pdf(
        editable_pdf,
        width=800,
        height=600,
        dpi=200,
        detail="compact",
        background="white",
        ray=0,
        editable_text=True,
    )
    assert result.text_count == 2
    assert result.editable_text is True
    assert result.warning is None
    doc = open_document(editable_pdf)
    page = doc[0]
    assert len(page.get_images(full=True)) == 0
    assert len(page.get_drawings()) > 0
    text = page.get_text()
    assert "GLY 10" in text and "ASP 20" in text
    font_names = {font[3] for font in page.get_fonts()}
    assert "Helvetica" in font_names
    assert doc.metadata["producer"].startswith("PyMOL Vector PDF Exporter")
    editable_drawings = len(page.get_drawings())
    doc.close()

    # editable_text=0 keeps the previous behaviour: labels traced as outlines.
    outline_pdf = tmp_path / "outline_labels.pdf"
    outline_result = export_vector_pdf(
        outline_pdf,
        width=800,
        height=600,
        dpi=200,
        detail="compact",
        background="white",
        ray=0,
        editable_text=False,
    )
    assert outline_result.text_count == 0
    doc = open_document(outline_pdf)
    page = doc[0]
    assert len(page.get_images(full=True)) == 0
    assert page.get_text().strip() == ""
    assert len(page.get_drawings()) > editable_drawings
    doc.close()


def test_editable_label_colors_default_black_and_explicit_settings(pymol_cmd, examples_data, tmp_path):
    from pymol_vector_pdf import export_vector_pdf

    load_cartoon(pymol_cmd, examples_data)
    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", 1)
    pymol_cmd.set("label_size", 20)
    pymol_cmd.set("label_font_id", 5)
    # Default label colour (no label_color set): PDF uses black, not the atom colour.
    pymol_cmd.label("resi 10 and name CA", '"GLY 10"')
    # Selection-level explicit colours.
    pymol_cmd.label("resi 20 and name CA", '"ASP 20"')
    pymol_cmd.set("label_color", "red", "resi 20 and name CA")
    pymol_cmd.label("resi 30 and name CA", '"ILE 30"')
    pymol_cmd.set("label_color", "blue", "resi 30 and name CA")

    pdf = tmp_path / "label_colors.pdf"
    result = export_vector_pdf(
        pdf,
        width=800,
        height=600,
        dpi=200,
        detail="compact",
        background="white",
        ray=0,
        editable_text=True,
    )
    assert result.text_count == 3
    doc = open_document(pdf)
    spans = [
        span
        for block in doc[0].get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line.get("spans", [])
    ]
    colors = {span["text"].strip(): span["color"] for span in spans if span["text"].strip()}
    # Unset -> black; explicit selection colours -> exact configured colours.
    assert colors["GLY 10"] == 0x000000
    assert colors["ASP 20"] == 0xFF0000
    assert colors["ILE 30"] == 0x0000FF
    doc.close()


def test_editable_text_labels_fallback_for_non_winansi_text(pymol_cmd, examples_data, tmp_path):
    from pymol_vector_pdf import export_vector_pdf

    load_sticks(pymol_cmd, examples_data)
    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", 1)
    pymol_cmd.label("resi 10 and name CA", '"α-helix"')

    pdf = tmp_path / "fallback_labels.pdf"
    result = export_vector_pdf(
        pdf,
        width=640,
        height=480,
        dpi=150,
        detail="compact",
        background="white",
        ray=0,
        editable_text=True,
    )
    assert result.text_count == 0
    assert result.warning is not None and "WinAnsi" in result.warning
    doc = open_document(pdf)
    page = doc[0]
    assert len(page.get_images(full=True)) == 0
    assert page.get_text().strip() == ""
    assert len(page.get_drawings()) > 0  # label is still present as traced outlines
    doc.close()


def test_default_export_matches_current_viewport_aspect(pymol_cmd, examples_data, tmp_path):
    from pymol_vector_pdf import DEFAULT_RAY, export_vector_pdf

    # Viewport rendering (ray=0) stays the default so lighting/shadows/selection
    # highlighting match the PyMOL window.
    assert DEFAULT_RAY is False
    load_cartoon(pymol_cmd, examples_data)
    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", 1)
    saved_viewport = pymol_cmd.get_viewport()
    try:
        pymol_cmd.viewport(1280, 720)  # simulate a 16:9 PyMOL window
        assert pymol_cmd.get_viewport() == (1280, 720)

        # Height omitted -> derived from viewport aspect (2400 x 1350 / 800 x 450).
        auto_pdf = tmp_path / "auto_aspect.pdf"
        result = export_vector_pdf(
            auto_pdf,
            width=800,
            detail="compact",
            background="white",
            ray=0,
            editable_text=False,
        )
        assert (result.width, result.height) == (800, 450)
        assert result.page_width_pt == pytest.approx(192.0)
        assert result.page_height_pt == pytest.approx(108.0)
        doc = open_document(auto_pdf)
        assert doc[0].rect.width == pytest.approx(192.0)
        assert doc[0].rect.height == pytest.approx(108.0)
        assert len(doc[0].get_images(full=True)) == 0
        doc.close()

        # An explicit height still forces a fixed frame.
        fixed_pdf = tmp_path / "fixed_aspect.pdf"
        fixed = export_vector_pdf(
            fixed_pdf,
            width=800,
            height=600,
            detail="compact",
            background="white",
            ray=0,
            editable_text=False,
        )
        assert (fixed.width, fixed.height) == (800, 600)
    finally:
        pymol_cmd.viewport(*saved_viewport)
    assert pymol_cmd.get_viewport() == saved_viewport


def test_invalid_arguments_raise_clean_errors(pymol_cmd, examples_data, tmp_path):
    from pymol import CmdException

    load_sticks(pymol_cmd, examples_data)
    before_bg = pymol_cmd.get("bg_rgb")
    before_opaque = pymol_cmd.get("opaque_background")

    cases = [
        (str(tmp_path / "bad.png"), {}, "must end with .pdf"),
        (str(tmp_path / "x.pdf"), {"width": 10}, "between 64 and 12000"),
        (str(tmp_path / "x.pdf"), {"height": 99999}, "between 64 and 12000"),
        (str(tmp_path / "x.pdf"), {"dpi": 5}, "dpi must be between"),
        (str(tmp_path / "x.pdf"), {"detail": "bogus"}, "detail preset"),
        (str(tmp_path / "x.pdf"), {"supersample": 5}, "supersample"),
        (str(tmp_path / "x.pdf"), {"background": "no-such-colour"}, "Unknown background"),
        (str(tmp_path / "x.pdf"), {"editable_text": "maybe"}, "editable_text"),
        (str(tmp_path), {}, "directory"),
        ("", {}, "filename is required"),
    ]
    for filename, kwargs, message in cases:
        with pytest.raises(CmdException) as excinfo:
            pymol_cmd.vector_pdf(
                filename,
                width=kwargs.get("width", 320),
                height=kwargs.get("height", 240),
                dpi=kwargs.get("dpi", 150),
                detail=kwargs.get("detail", "compact"),
                background=kwargs.get("background", "white"),
                ray=0,
                supersample=kwargs.get("supersample", 2),
                editable_text=kwargs.get("editable_text", 1),
                quiet=1,
            )
        assert message in str(excinfo.value), (filename, kwargs, str(excinfo.value))

    assert pymol_cmd.get("bg_rgb") == before_bg
    assert pymol_cmd.get("opaque_background") == before_opaque
