"""Per-fixture tests: render highlights, assert expected triggers emitted."""
from __future__ import annotations

from tests.conftest import load_fixture


def _collect(sc, recording_console, fixture_name: str) -> list[str]:
    data = load_fixture(fixture_name)
    triggers: list[str] = []
    if "nvme_smart_health_information_log" in data:
        sc.render_nvme_highlights(data, triggers)
    elif "ata_smart_attributes" in data:
        sc.render_ata_highlights(data, triggers)
    return triggers


# ── NVMe ─────────────────────────────────────────────────────────────────

def test_nvme_healthy_no_triggers(sc, recording_console):
    triggers = _collect(sc, recording_console, "nvme_healthy.json")
    assert triggers == [], f"Healthy NVMe should emit no triggers, got: {triggers}"


def test_nvme_worn_triggers(sc, recording_console):
    triggers = _collect(sc, recording_console, "nvme_worn.json")
    joined = " ".join(triggers).lower()
    assert "wear" in joined, f"Expected wear trigger, got: {triggers}"
    assert "unsafe" in joined, f"Expected unsafe-shutdown trigger, got: {triggers}"


def test_nvme_failing_triggers(sc, recording_console):
    triggers = _collect(sc, recording_console, "nvme_failing.json")
    joined = " ".join(triggers).lower()
    assert "smart" in joined and "failed" in joined, f"Expected SMART FAILED trigger, got: {triggers}"
    assert "critical warning" in joined, f"Expected critical warning, got: {triggers}"
    assert "media errors" in joined, f"Expected media errors, got: {triggers}"
    assert "spare" in joined, f"Expected available-spare trigger, got: {triggers}"


# ── ATA/SATA ─────────────────────────────────────────────────────────────

def test_ata_healthy_no_triggers(sc, recording_console):
    triggers = _collect(sc, recording_console, "ata_healthy.json")
    assert triggers == [], f"Healthy SATA should emit no triggers, got: {triggers}"


def test_ata_worn_triggers(sc, recording_console):
    triggers = _collect(sc, recording_console, "ata_worn.json")
    joined = " ".join(triggers).lower()
    # Attr 231 value=40 → pct_used=60 → wear trigger (yellow >50)
    assert "wear" in joined, f"Expected wear trigger, got: {triggers}"
    # 6 reallocated sectors
    assert "reallocated sectors" in joined, f"Expected reallocated trigger, got: {triggers}"


def test_ata_failing_triggers(sc, recording_console):
    triggers = _collect(sc, recording_console, "ata_failing.json")
    joined = " ".join(triggers).lower()
    assert "smart" in joined and "failed" in joined
    assert "pending sectors" in joined and "bad" in joined
    assert "uncorrectable sectors" in joined
    assert "reported uncorrectable" in joined       # attr 187
    assert "udma crc" in joined                      # attr 199
    assert "end-to-end" in joined                    # attr 184
