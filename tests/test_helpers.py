"""Unit tests for pure helpers: classify, _capacity_bytes, _raw_device, human_bytes."""
from __future__ import annotations


def test_human_bytes(sc):
    assert sc.human_bytes(0) == "0 B"
    assert sc.human_bytes(512) == "512 B"
    assert sc.human_bytes(1024) == "1.0 KB"
    assert sc.human_bytes(1024 ** 2) == "1.0 MB"
    assert sc.human_bytes(1024 ** 3) == "1.0 GB"
    assert sc.human_bytes(4 * 1024 ** 4) == "4.0 TB"


def test_raw_device(sc):
    assert sc._raw_device("/dev/disk7") == "/dev/rdisk7"
    assert sc._raw_device("/dev/disk0") == "/dev/rdisk0"
    # Non-matching input passes through unchanged
    assert sc._raw_device("/dev/nvme0n1") == "/dev/nvme0n1"


def test_classify_higher_is_worse(sc):
    # None input → DIM
    assert sc.classify(None, 10, 20) == sc.DIM
    # Green band
    assert sc.classify(5, 10, 20) == sc.GREEN
    # Yellow band (>= yellow_at, < red_at)
    assert sc.classify(10, 10, 20) == sc.YELLOW
    assert sc.classify(15, 10, 20) == sc.YELLOW
    # Red band
    assert sc.classify(20, 10, 20) == sc.RED
    assert sc.classify(999, 10, 20) == sc.RED


def test_classify_lower_is_worse(sc):
    # Available Spare: lower is worse
    # spare=100, yellow=20, red=5 → green
    assert sc.classify(100, 20, 5, higher_is_worse=False) == sc.GREEN
    # spare=15, yellow=20, red=5 → yellow (≤ yellow_at)
    assert sc.classify(15, 20, 5, higher_is_worse=False) == sc.YELLOW
    # spare=5, yellow=20, red=5 → red
    assert sc.classify(5, 20, 5, higher_is_worse=False) == sc.RED


def test_capacity_bytes_nvme_total(sc):
    data = {"nvme_total_capacity": 4000787030016}
    assert sc._capacity_bytes(data) == 4000787030016


def test_capacity_bytes_user_capacity(sc):
    data = {"user_capacity": {"bytes": 500107862016}}
    assert sc._capacity_bytes(data) == 500107862016


def test_capacity_bytes_nvme_namespaces(sc):
    data = {"nvme_namespaces": [{"size": {"bytes": 512110190592}}]}
    assert sc._capacity_bytes(data) == 512110190592


def test_capacity_bytes_empty(sc):
    assert sc._capacity_bytes({}) == 0
