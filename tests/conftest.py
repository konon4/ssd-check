"""Shared fixtures and module loader for ssd-check tests."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load_module():
    spec = importlib.util.spec_from_file_location("sc", REPO / "ssd-check.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["sc"] = m
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="session")
def sc():
    """The loaded ssd-check module (imported once per session)."""
    return _load_module()


@pytest.fixture
def recording_console(sc, monkeypatch):
    """Replace module-level console with a recording one; return it."""
    from rich.console import Console
    rec = Console(record=True, width=120, force_terminal=False, no_color=True)
    monkeypatch.setattr(sc, "console", rec)
    return rec


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())
