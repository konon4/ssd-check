"""Test list_disks() with a synthetic diskutil response (3 disks)."""

from __future__ import annotations

import plistlib
from types import SimpleNamespace


def _make_stdout(obj) -> str:
    return plistlib.dumps(obj).decode()


def test_list_disks_three_entries(sc, monkeypatch):
    list_out = _make_stdout({"WholeDisks": ["disk0", "disk4", "disk7"]})
    info_map = {
        "disk0": _make_stdout(
            {
                "Internal": True,
                "RemovableMedia": False,
                "IORegistryEntryName": "APPLE SSD AP1024Z Media",
                "TotalSize": 1_000_555_581_440,
                "BusProtocol": "Apple Fabric",
            }
        ),
        "disk4": _make_stdout(
            {
                "Internal": False,
                "RemovableMedia": False,
                "IORegistryEntryName": "Samsung Portable SSD T7",
                "TotalSize": 2_000_398_934_016,
                "BusProtocol": "USB",
            }
        ),
        "disk7": _make_stdout(
            {
                "Internal": False,
                "RemovableMedia": False,
                "IORegistryEntryName": "CT4000P310SSD8 Media",
                "TotalSize": 4_000_787_030_016,
                "BusProtocol": "PCI-Express",
            }
        ),
    }

    def fake_run(cmd, check=False, capture=True):
        if cmd[:3] == ["diskutil", "list", "-plist"]:
            return SimpleNamespace(stdout=list_out, stderr="", returncode=0)
        if cmd[:3] == ["diskutil", "info", "-plist"] and len(cmd) == 4:
            return SimpleNamespace(stdout=info_map[cmd[3]], stderr="", returncode=0)
        raise AssertionError(f"Unexpected cmd: {cmd}")

    monkeypatch.setattr(sc, "run", fake_run)

    # include_internal=False → disk0 filtered out
    disks = sc.list_disks(include_internal=False)
    assert [d.device for d in disks] == ["/dev/disk4", "/dev/disk7"]
    assert disks[0].model == "Samsung Portable SSD T7"
    assert disks[1].size_bytes == 4_000_787_030_016
    assert disks[0].internal is False

    # include_internal=True → all three
    all_disks = sc.list_disks(include_internal=True)
    assert [d.device for d in all_disks] == ["/dev/disk0", "/dev/disk4", "/dev/disk7"]
    assert all_disks[0].internal is True


def test_disk_label_marks_internal(sc):
    d = sc.DiskInfo(
        device="/dev/disk0",
        model="Internal SSD",
        size_bytes=1_000_000_000_000,
        protocol="Apple Fabric",
        internal=True,
        removable=False,
    )
    label = d.label()
    assert "INTERNAL" in label
    assert "/dev/disk0" in label
