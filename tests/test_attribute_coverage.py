"""Ensure all critical SATA SMART attribute IDs are referenced in render_ata_highlights.
If someone removes support for an attribute, this test fails."""
from __future__ import annotations

from pathlib import Path

REQUIRED_SATA_IDS = [
    5,    # Reallocated_Sector_Ct
    9,    # Power_On_Hours
    12,   # Power_Cycle_Count
    174,  # Unexpect_Power_Loss_Ct
    177,  # Wear_Leveling_Count
    184,  # End-to-End_Error
    187,  # Reported_Uncorrect
    194,  # Temperature_Celsius (via temperature.current)
    196,  # Reallocated_Event_Count
    197,  # Current_Pending_Sector
    198,  # Offline_Uncorrectable
    199,  # UDMA_CRC_Error_Count
    231,  # SSD_Life_Left
]


def test_all_required_sata_ids_referenced():
    """Each required SATA attribute must be referenced either via raw(ID) /
    attrs.get(ID) or via its top-level smartctl JSON path (temp/POH/cycles)."""
    src = (Path(__file__).resolve().parent.parent / "ssd-check.py").read_text()
    top_level_paths = {
        9: 'power_on_time',       # hours via top-level power_on_time.hours
        12: 'power_cycle_count',  # top-level power_cycle_count
        194: '"current"',          # top-level temperature.current
    }
    missing = []
    for aid in REQUIRED_SATA_IDS:
        if aid in top_level_paths:
            if top_level_paths[aid] not in src:
                missing.append(aid)
            continue
        if f"raw({aid})" not in src and f"attrs.get({aid})" not in src:
            missing.append(aid)
    assert not missing, f"SATA attributes not handled: {missing}"


def test_required_nvme_fields_referenced():
    """Critical NVMe health log fields must be read in render_nvme_highlights."""
    src = (Path(__file__).resolve().parent.parent / "ssd-check.py").read_text()
    required = [
        "critical_warning",
        "percentage_used",
        "available_spare",
        "available_spare_threshold",
        "media_errors",
        "unsafe_shutdowns",
        "power_cycles",
        "power_on_hours",
        "data_units_written",
        "data_units_read",
        "num_err_log_entries",
    ]
    missing = [f for f in required if f not in src]
    assert not missing, f"NVMe fields not handled: {missing}"
