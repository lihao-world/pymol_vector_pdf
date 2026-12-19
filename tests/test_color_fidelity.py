# -*- coding: utf-8 -*-
"""Colour/tonal fidelity tests: tonal quantisation, colour snapping, auto aspect."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from pymol_vector_pdf.core import recommended_height, viewport_size
from pymol_vector_pdf.pdf import build_pdf
from pymol_vector_pdf.quantize import UnsupportedPngError, quantize_channel, quantize_png
from pymol_vector_pdf.tracer import DETAIL_PRESETS, parse_vtracer_svg, trace_png_to_paths


class TestQuantizeChannel:
    @pytest.mark.parametrize(
        ("value", "step", "expected"),
        [
            (255, 4, 255), (254, 4, 255), (253, 4, 252), (252, 4, 252),
            (180, 4, 180), (179, 4, 180), (130, 4, 132), (0, 4, 0), (2, 4, 4),
            (255, 8, 255), (254, 8, 255), (252, 8, 255), (180, 8, 184), (179, 8, 176),
            (179, 2, 180), (129, 2, 130), (128, 2, 128), (17, 1, 17), (254, 1, 254),
        ],
    )
    def test_round_to_nearest_grid(self, value, step, expected):
        assert quantize_channel(value, step) == expected

    def test_rounding_is_unbiased_on_grid_midpoints(self):
        # Values exactly on a grid stay unchanged; white never drifts to 254.
        for step in (2, 4, 8):
            for value in range(0, 256, step):
                assert quantize_channel(value, step) == min(255, value)
            assert quantize_channel(255, step) == 255
            assert quantize_channel(0, step) == 0


class TestQuantizePng:
    def test_rgb_png_is_rounded_without_darkening(self, tmp_path):
        arr = np.array(
            [[[254, 179, 1], [130, 255, 0], [100, 127, 129]]], dtype=np.uint8
        )
        src = tmp_path / "src.png"
        dst = tmp_path / "dst.png"
        Image.fromarray(arr, "RGB").save(src)
        quantize_png(src, dst, 4)
        out = np.asarray(Image.open(dst).convert("RGB"))
        expected = np.array(
            [[[255, 180, 0], [132, 255, 0], [100, 128, 128]]], dtype=np.uint8
        )
        assert np.array_equal(out, expected)

    def test_rgba_alpha_is_untouched(self, tmp_path):
        arr = np.zeros((8, 12, 4), dtype=np.uint8)
        arr[..., 0] = np.arange(12, dtype=np.uint8)[None, :] * 21
        arr[..., 1] = 179
        arr[..., 2] = 254
        arr[..., 3] = np.arange(8, dtype=np.uint8)[:, None] * 33
        src = tmp_path / "rgba.png"
        dst = tmp_path / "rgba_q.png"
        Image.fromarray(arr, "RGBA").save(src)
        quantize_png(src, dst, 4)
        raw = np.asarray(Image.open(dst).convert("RGBA"))
        assert np.array_equal(raw[..., 3], arr[..., 3])
        assert np.array_equal(raw[..., 0], ((arr[..., 0].astype(np.int32) + 2) // 4 * 4).clip(0, 255).astype(np.uint8))
        assert np.all(raw[..., 1] == 180)
        assert np.all(raw[..., 2] == 255)

    def test_palette_png_is_rejected_cleanly(self, tmp_path):
        src = tmp_path / "indexed.png"
        Image.new("RGB", (16, 16), (180, 120, 130)).convert("P").save(src)
        with pytest.raises(UnsupportedPngError):
            quantize_png(src, tmp_path / "out.png", 4)

    def test_not_a_png_is_rejected(self, tmp_path):
        src = tmp_path / "fake.png"
        src.write_bytes(b"not a png")
        with pytest.raises(UnsupportedPngError):
            quantize_png(src, tmp_path / "out.png", 4)


class TestColourSnapping:
    def test_parse_snaps_vtracer_fill_to_grid(self):
        svg = (
            '<svg><path d="M0 0 L1 1 Z" fill="#FEFEFE"/>'
            '<path d="M0 0 L1 1 Z" fill="#B37C72"/></svg>'
        )
        assert [p.fill for p in parse_vtracer_svg(svg, color_step=4)] == [
            (255, 255, 255),
            (180, 124, 116),
        ]
        # Without snapping the raw VTracer values are returned unchanged.
        assert [p.fill for p in parse_vtracer_svg(svg)] == [(254, 254, 254), (179, 124, 114)]
        # On the ultra (step 2) grid VTracer's 254 white still snaps back to 255.
        assert parse_vtracer_svg('<svg><path d="M0 0 L1 1 Z" fill="#FEFEFE"/></svg>', color_step=2)[0].fill == (255, 255, 255)

    def test_unsupported_png_falls_back_to_unquantized_trace(self, tmp_path):
        # Indexed PNGs are not handled by quantize_png; tracing must still work.
        src = tmp_path / "indexed.png"
        Image.new("RGB", (96, 64), (180, 120, 132)).convert("P").save(src)
        paths = trace_png_to_paths(src, tmp_path / "indexed.svg", detail="fine")
        assert len(paths) >= 1
        assert all(len(p.fill) == 3 for p in paths)

    def test_flat_colour_survives_tracing_without_downward_drift(self, tmp_path):
        # VTracer alone turns grid-aligned (180, 120, 132) into darker values; the snapped
        # pipeline must return the exact original flat colour and pure white.
        arr = np.full((64, 96, 3), (180, 120, 132), dtype=np.uint8)
        arr[:8, :] = 255
        src = tmp_path / "flat.png"
        Image.fromarray(arr, "RGB").save(src)
        paths = trace_png_to_paths(src, tmp_path / "flat.svg", detail="fine")
        fills = {p.fill for p in paths}
        assert (180, 120, 132) in fills
        assert (255, 255, 255) in fills
        assert all(fill == (180, 120, 132) or fill == (255, 255, 255) for fill in fills)


class TestSmoothGradientLayers:
    def test_gradient_is_no_longer_collapsed_to_one_average_colour(self, tmp_path):
        """A smooth gradient must remain many tonal bands with unbiased colours."""
        pytest.importorskip("pymupdf")
        import pymupdf

        width, height = 600, 400
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        t = xx / (width - 1)
        u = yy / (height - 1)
        rgb = np.stack(
            [250 - 120 * t - 20 * u, 210 - 110 * t - 60 * u, 200 - 90 * t - 80 * u], axis=2
        )
        ref = np.clip(rgb, 0, 255)
        src = tmp_path / "gradient.png"
        Image.fromarray(ref.round().astype(np.uint8), "RGB").save(src)

        results = {}
        for detail in ("compact", "balanced", "fine", "ultra"):
            paths = trace_png_to_paths(src, tmp_path / f"gradient_{detail}.svg", detail=detail)
            fills = {p.fill for p in paths}
            # The old pipeline produced exactly 1 path (average colour) here.
            assert len(paths) >= 20, detail
            assert len(fills) >= 20, detail
            res = build_pdf(paths, width_px=width, height_px=height, dpi=150, title=detail)
            doc = pymupdf.open(stream=res.data, filetype="pdf")
            pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(150 / 72.0, 150 / 72.0), alpha=False)
            out = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(np.float32)
            doc.close()
            results[detail] = {
                "paths": len(paths),
                "mae": float(np.abs(out - ref).mean()),
                "bias": out.mean(axis=(0, 1)) - ref.mean(axis=(0, 1)),
            }

        assert results["fine"]["mae"] < 3.0
        assert results["ultra"]["mae"] < results["fine"]["mae"]
        assert results["compact"]["mae"] < 5.0
        for detail, stats in results.items():
            # No systematic darkening: channel means stay close to the original
            # (compact/balanced use a coarser 8-level grid, fine/ultra much tighter).
            limit = 1.8 if detail in ("compact", "balanced") else 1.0
            assert float(np.abs(stats["bias"]).max()) < limit, (detail, stats["bias"])
            assert stats["paths"] < 5000, (detail, stats["paths"])  # still practical


class TestPresetColorSteps:
    def test_more_fidelity_uses_finer_colour_grid(self):
        assert DETAIL_PRESETS["compact"].color_step == 8
        assert DETAIL_PRESETS["balanced"].color_step == 8
        assert DETAIL_PRESETS["fine"].color_step == 4
        assert DETAIL_PRESETS["ultra"].color_step == 2


class TestAutoViewportAspect:
    @pytest.mark.parametrize(
        ("width", "viewport", "expected"),
        [
            (2400, (640, 480), 1800),
            (2400, (1920, 1080), 1350),
            (2400, (1600, 1200), 1800),
            (2400, (800, 800), 2400),
            (1200, (1280, 720), 675),
            (1200, (720, 1280), 2133),
            (64, (16, 9), 64),          # clamps to MIN_PIXELS
            (12000, (400, 1200), 12000),  # clamps to MAX_PIXELS
        ],
    )
    def test_recommended_height_matches_viewport_aspect(self, width, viewport, expected):
        assert recommended_height(width, viewport) == expected

    def test_recommended_height_accepts_string_width_and_fallback(self):
        assert recommended_height("2400", (1920, 1080)) == 1350
        assert recommended_height(2400, (0, 0)) == 1800

    def test_viewport_size_falls_back_to_4_3(self):
        class Broken:
            def get_viewport(self):
                raise RuntimeError("no viewport")

        assert viewport_size(Broken()) == (640, 480)

        class Wide:
            def get_viewport(self):
                return (1600, 900)

        assert viewport_size(Wide()) == (1600, 900)
