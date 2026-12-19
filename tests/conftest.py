# -*- coding: utf-8 -*-
"""Shared pytest configuration and fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DATA = ROOT / "examples" / "data"


def pytest_collection_modifyitems(config, items):
    """Automatically mark tests in the integration module."""
    for item in items:
        if "test_integration_pymol" in item.nodeid:
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session")
def examples_data() -> Path:
    return EXAMPLES_DATA


@pytest.fixture(scope="session")
def pymol_cmd():
    """Launch headless PyMOL once per test session and register the plugin."""
    pytest.importorskip("pymol")
    import pymol

    try:
        pymol.finish_launching(["pymol", "-cq"])
    except Exception as exc:  # pragma: no cover - depends on display/OpenGL
        pytest.skip(f"PyMOL could not start in this environment: {exc}")

    from pymol import cmd

    import pymol_vector_pdf  # noqa: F401  (registers vector_pdf commands)

    cmd.reinitialize()
    yield cmd
    try:
        cmd.reinitialize()
    except Exception:
        pass
