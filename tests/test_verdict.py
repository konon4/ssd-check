"""Tests for render_verdict() output."""

from __future__ import annotations


def test_verdict_healthy(sc, recording_console):
    sc.render_verdict([])
    out = recording_console.export_text()
    assert "Drive is healthy" in out
    assert "all key metrics" in out


def test_verdict_warnings(sc, recording_console):
    sc.render_verdict(["SSD wear: 60% used", "High unsafe-shutdown ratio: 800/1000"])
    out = recording_console.export_text()
    assert "Warnings" in out
    assert "SSD wear" in out
    assert "unsafe-shutdown" in out
    assert "Do not buy" not in out  # no red trigger


def test_verdict_critical_pending(sc, recording_console):
    sc.render_verdict(["3 pending sectors — BAD", "7 uncorrectable sectors — BAD"])
    out = recording_console.export_text()
    assert "Do not buy" in out
    assert "pending" in out
    assert "uncorrectable" in out


def test_verdict_critical_smart_failed(sc, recording_console):
    sc.render_verdict(["SMART overall FAILED"])
    out = recording_console.export_text()
    assert "Do not buy" in out
