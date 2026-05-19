"""Snapshot tests: ensure rendered output contains expected sections and metric names."""

from __future__ import annotations

from tests.conftest import load_fixture


def test_nvme_identity_section(sc, recording_console):
    data = load_fixture("nvme_healthy.json")
    sc.render_identity(data, fallback_size=data["nvme_total_capacity"])
    out = recording_console.export_text()
    assert "Identity" in out
    assert "CT4000P310SSD8" in out
    # 4_000_787_030_016 bytes = 3.6 TiB under human_bytes (1024-based units)
    assert "3.6 TB" in out
    assert "NVMe" in out


def test_nvme_highlights_renders_all_rows(sc, recording_console):
    data = load_fixture("nvme_healthy.json")
    sc.render_nvme_highlights(data, [])
    out = recording_console.export_text()
    for row in [
        "Overall SMART",
        "Critical Warning",
        "Temperature",
        "Percentage Used",
        "Available Spare",
        "Media & Data Integrity Errors",
        "Unsafe Shutdowns",
        "Power On Hours",
        "Power Cycles",
        "Data Written",
        "Error Log Entries",
    ]:
        assert row in out, f"Missing row in NVMe highlights: {row}"


def test_ata_highlights_renders_extended_attrs(sc, recording_console):
    data = load_fixture("ata_healthy.json")
    sc.render_ata_highlights(data, [])
    out = recording_console.export_text()
    for row in [
        "Overall SMART",
        "Reallocated Sectors (5)",
        "Current Pending (197)",
        "Offline Uncorrectable (198)",
        "Reallocation Events (196)",
        "Unexpected Power Loss (174)",
        "End-to-End Error (184)",
        "Reported Uncorrect (187)",
        "UDMA CRC Error (199)",
        "Power On Hours",
    ]:
        assert row in out, f"Missing row in ATA highlights: {row}"


def test_raw_nvme_log_prints_all_fields(sc, recording_console):
    data = load_fixture("nvme_healthy.json")
    sc.render_raw(data)
    out = recording_console.export_text()
    for key in [
        "critical_warning",
        "percentage_used",
        "available_spare",
        "media_errors",
        "unsafe_shutdowns",
        "power_cycles",
    ]:
        assert key in out


def test_raw_ata_table_prints_rows(sc, recording_console):
    data = load_fixture("ata_failing.json")
    sc.render_raw(data)
    out = recording_console.export_text()
    # Values present
    for v in ["Reallocated_Sector_Ct", "Current_Pending_Sector", "UDMA_CRC_Error_Count"]:
        assert v in out
