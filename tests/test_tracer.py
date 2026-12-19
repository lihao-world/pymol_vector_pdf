# -*- coding: utf-8 -*-
from __future__ import annotations

import sys

import pytest

from pymol_vector_pdf.tracer import (
    DETAIL_NAMES,
    DETAIL_PRESETS,
    build_vtracer_config,
    normalize_detail,
    parse_vtracer_svg,
    svg_file_to_paths,
)


class TestDetailPresets:
    def test_names(self):
        assert DETAIL_NAMES == ("compact", "balanced", "fine", "ultra")
        assert set(DETAIL_PRESETS) == set(DETAIL_NAMES)

    @pytest.mark.parametrize("name", ["compact", "balanced", "fine", "ultra", " FINE ", "Balanced"])
    def test_normalize_detail_accepts_known_names(self, name):
        assert normalize_detail(name) == name.strip().lower()

    @pytest.mark.parametrize("name", ["", "max", "low", None])
    def test_normalize_detail_rejects_unknown(self, name):
        with pytest.raises(ValueError, match="detail"):
            normalize_detail(name)

    def test_fine_is_more_faithful_than_balanced_and_ultra_most_faithful(self):
        assert DETAIL_PRESETS["fine"].filter_speckle <= DETAIL_PRESETS["balanced"].filter_speckle
        assert DETAIL_PRESETS["fine"].layer_difference <= DETAIL_PRESETS["balanced"].layer_difference
        assert DETAIL_PRESETS["ultra"].filter_speckle == 0
        assert DETAIL_PRESETS["ultra"].layer_difference < DETAIL_PRESETS["fine"].layer_difference

    @pytest.mark.parametrize("name", ["compact", "balanced", "fine", "ultra"])
    def test_vtracer_config_matches_preset(self, name):
        pytest.importorskip("pymol_vector_pdf._vendor.vtracer") if sys.platform == "win32" else pytest.importorskip("vtracer")
        preset = DETAIL_PRESETS[name]
        config = build_vtracer_config(name)
        assert config.filter_speckle == preset.filter_speckle
        assert config.color_precision == preset.color_precision
        assert config.layer_difference == preset.layer_difference
        assert config.corner_threshold == preset.corner_threshold
        assert config.length_threshold == preset.length_threshold
        assert config.path_precision == preset.path_precision
        assert config.mode == "spline"
        assert config.hierarchical == "stacked"
        assert config.clustering == "color-cluster"

    def test_missing_vtracer_raises_actionable_error(self, monkeypatch):
        import pymol_vector_pdf.tracer as tracer_module

        def fail_bundled():
            raise ImportError("bundled runtime unavailable in this test")

        monkeypatch.setattr(tracer_module, "_import_bundled_vtracer", fail_bundled)
        monkeypatch.setitem(sys.modules, "vtracer", None)
        with pytest.raises(RuntimeError, match="pip install vtracer"):
            build_vtracer_config("balanced")

    @pytest.mark.skipif(sys.platform != "win32", reason="bundled VTracer runtime is Windows x86-64 only")
    def test_bundled_windows_runtime_loads(self):
        pytest.importorskip("pymol_vector_pdf._vendor.vtracer")
        from pymol_vector_pdf import tracer as tracer_module

        backend = tracer_module._import_bundled_vtracer()
        assert hasattr(backend, "Config")
        # The bundled backend must be preferred so a drop-in ZIP works without pip.
        assert tracer_module._import_vtracer() is backend


class TestParseVtracerSvg:
    def test_parses_paths_in_document_order(self):
        svg = """<?xml version="1.0" encoding="UTF-8"?>
        <svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">
          <path d="M0 0 L10 0 L10 10 Z" fill="#112233"/>
          <path d="M2 2 L4 2 L4 4 Z" fill="#abc" fill-rule="evenodd"/>
          <path d="M0 0" fill="none"/>
        </svg>"""
        paths = parse_vtracer_svg(svg)
        assert len(paths) == 2
        assert paths[0].fill == (0x11, 0x22, 0x33)
        assert paths[0].d == "M0 0 L10 0 L10 10 Z"
        assert paths[0].even_odd is False
        assert paths[1].fill == (0xAA, 0xBB, 0xCC)
        assert paths[1].even_odd is True

    def test_missing_fill_defaults_to_black(self):
        paths = parse_vtracer_svg('<svg><path d="M0 0 L1 1 L0 1 Z"/></svg>')
        assert paths[0].fill == (0, 0, 0)

    def test_ignores_non_path_elements(self):
        paths = parse_vtracer_svg(
            '<svg><rect width="5" height="5"/><g><path d="M0 0 L1 1 Z" fill="#000"/></g></svg>'
        )
        assert len(paths) == 1

    def test_skips_empty_path_data(self):
        assert parse_vtracer_svg('<svg><path d="  " fill="#000"/></svg>') == []

    @pytest.mark.parametrize(
        "attribute",
        ['transform="translate(1 2)"', 'clip-path="url(#c)"', 'mask="url(#m)"', 'filter="url(#f)"'],
    )
    def test_rejects_geometry_changing_attributes(self, attribute):
        with pytest.raises(ValueError, match="Unsupported SVG path attribute"):
            parse_vtracer_svg(f'<svg><path d="M0 0 L1 1 Z" fill="#000" {attribute}/></svg>')

    @pytest.mark.parametrize("opacity", ['opacity="0.5"', 'fill-opacity="0.2"', 'opacity="bogus"'])
    def test_rejects_partial_opacity(self, opacity):
        with pytest.raises(ValueError, match="Semi-transparent"):
            parse_vtracer_svg(f'<svg><path d="M0 0 L1 1 Z" fill="#000" {opacity}/></svg>')

    def test_full_opacity_is_accepted(self):
        paths = parse_vtracer_svg(
            '<svg><path d="M0 0 L1 1 Z" fill="#000" opacity="1.0" fill-opacity="1"/></svg>'
        )
        assert len(paths) == 1

    def test_rejects_non_hex_fill(self):
        with pytest.raises(ValueError, match="fill colour"):
            parse_vtracer_svg('<svg><path d="M0 0 L1 1 Z" fill="red"/></svg>')

    def test_rejects_malformed_svg(self):
        with pytest.raises(ValueError, match="invalid SVG"):
            parse_vtracer_svg("<svg><path")

    def test_svg_file_to_paths(self, tmp_path):
        svg = tmp_path / "trace.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 L1 1 Z" fill="#010203"/></svg>',
            encoding="utf-8",
        )
        paths = svg_file_to_paths(svg)
        assert len(paths) == 1
        assert paths[0].fill == (1, 2, 3)
