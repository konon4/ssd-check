"""Shared fixtures for ssd-check tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def sc():
    """The ssd-check CLI module."""
    from ssd_check import cli

    return cli


@pytest.fixture
def recording_console(sc, monkeypatch):
    """Replace module-level console with a recording one; return it."""
    from rich.console import Console

    rec = Console(record=True, width=120, force_terminal=False, no_color=True)
    monkeypatch.setattr(sc, "console", rec)
    return rec


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())
