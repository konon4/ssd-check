"""SSD health check tool — SMART readout + optional tests for external drives."""

from __future__ import annotations

import argparse
import json
import plistlib
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any

try:
    import questionary
    from rich.console import Console
    from rich.panel import Panel
    from rich.progress import (
        BarColumn,
        DownloadColumn,
        Progress,
        TextColumn,
        TimeElapsedColumn,
        TimeRemainingColumn,
        TransferSpeedColumn,
    )
    from rich.table import Table
    from rich.text import Text
except ImportError:
    sys.stderr.write("Missing deps. Run ./setup.sh first.\n")
    sys.exit(1)

console = Console()

GREEN = "green"
YELLOW = "yellow"
RED = "red"
DIM = "dim"


def run(cmd: list[str], check: bool = False, capture: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, capture_output=capture, text=True)


def require_smartctl() -> None:
    if not shutil.which("smartctl"):
        console.print("[red]smartctl not found.[/red] Install: brew install smartmontools")
        sys.exit(1)


@dataclass
class DiskInfo:
    device: str  # /dev/diskN
    model: str
    size_bytes: int
    protocol: str
    internal: bool
    removable: bool

    @property
    def size_human(self) -> str:
        return human_bytes(self.size_bytes)

    def label(self) -> str:
        flags = []
        if self.internal:
            flags.append("INTERNAL")
        if self.removable:
            flags.append("removable")
        suffix = f"  [{', '.join(flags)}]" if flags else ""
        return f"{self.device:<10} {self.model:<28} {self.size_human:>10}  {self.protocol}{suffix}"


def human_bytes(n: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    x = float(n)
    for u in units:
        if x < 1024 or u == units[-1]:
            return f"{x:.1f} {u}" if u != "B" else f"{int(x)} B"
        x /= 1024
    return f"{n} B"


def list_disks(include_internal: bool = False) -> list[DiskInfo]:
    res = run(["diskutil", "list", "-plist", "physical"])
    data = plistlib.loads(res.stdout.encode())
    disks: list[DiskInfo] = []
    for name in data.get("WholeDisks", []):
        info_res = run(["diskutil", "info", "-plist", name])
        info = plistlib.loads(info_res.stdout.encode())
        internal = bool(info.get("Internal", False))
        if internal and not include_internal:
            continue
        disks.append(
            DiskInfo(
                device=f"/dev/{name}",
                model=(info.get("IORegistryEntryName") or info.get("MediaName") or "?").strip(),
                size_bytes=int(info.get("TotalSize", 0)),
                protocol=info.get("BusProtocol", "?"),
                internal=internal,
                removable=bool(info.get("RemovableMedia", False)),
            )
        )
    return disks


def select_disk(disks: list[DiskInfo]) -> DiskInfo | None:
    if not disks:
        console.print(
            "[yellow]No external disks found.[/yellow] Use --allow-internal to include system drive."
        )
        return None
    if len(disks) == 1:
        d = disks[0]
        console.print(f"Only one disk: {d.label()}")
        if questionary.confirm("Use it?", default=True).ask():
            return d
        return None
    choice = questionary.select(
        "Select disk to check:",
        choices=[questionary.Choice(title=d.label(), value=d) for d in disks],
    ).ask()
    return choice


def smart_fetch(device: str) -> dict[str, Any]:
    # Try plain, then -d sat, then -d nvme
    for extra in ([], ["-d", "sat"], ["-d", "nvme"]):
        res = run(["sudo", "smartctl", "-a", "-j", *extra, device])
        try:
            data = json.loads(res.stdout)
        except json.JSONDecodeError:
            continue
        # smartctl returns JSON even on error; check if we got real data
        if "device" in data and data.get("device", {}).get("type"):
            if (
                "smart_status" in data
                or "nvme_smart_health_information_log" in data
                or "ata_smart_attributes" in data
            ):
                return data
    # Final fallback — return last parsed even if incomplete
    try:
        return json.loads(res.stdout)
    except Exception:
        console.print("[red]smartctl failed to return usable data[/red]")
        console.print(res.stderr)
        sys.exit(1)


def colorize(value: Any, level: str) -> Text:
    return Text(str(value), style=level)


def classify(
    value: float | None, yellow_at: float | None, red_at: float | None, higher_is_worse: bool = True
) -> str:
    if value is None:
        return DIM
    if higher_is_worse:
        if red_at is not None and value >= red_at:
            return RED
        if yellow_at is not None and value >= yellow_at:
            return YELLOW
        return GREEN
    else:
        if red_at is not None and value <= red_at:
            return RED
        if yellow_at is not None and value <= yellow_at:
            return YELLOW
        return GREEN


def _capacity_bytes(data: dict[str, Any]) -> int:
    """Extract capacity from smartctl JSON across NVMe/ATA formats."""
    candidates = [
        data.get("user_capacity", {}).get("bytes")
        if isinstance(data.get("user_capacity"), dict)
        else None,
        data.get("nvme_total_capacity"),
        data.get("nvme_namespaces", [{}])[0].get("size", {}).get("bytes")
        if data.get("nvme_namespaces")
        else None,
        data.get("nvme_namespaces", [{}])[0].get("capacity", {}).get("bytes")
        if data.get("nvme_namespaces")
        else None,
    ]
    for c in candidates:
        if c:
            return int(c)
    return 0


def render_identity(data: dict[str, Any], fallback_size: int = 0) -> None:
    t = Table(title="Identity", show_header=False, title_style="bold cyan")
    t.add_column("k", style="dim")
    t.add_column("v")
    cap = _capacity_bytes(data) or fallback_size
    rotation = data.get("rotation_rate")
    rotation_str = "Solid State" if rotation == 0 else (str(rotation) if rotation else None)
    rows = [
        ("Model", data.get("model_name") or data.get("model_family")),
        ("Serial", data.get("serial_number")),
        ("Firmware", data.get("firmware_version")),
        ("Capacity", human_bytes(cap) if cap else None),
        ("Interface", data.get("device", {}).get("protocol")),
        (
            "Form factor",
            data.get("form_factor", {}).get("name")
            if isinstance(data.get("form_factor"), dict)
            else None,
        ),
        ("Rotation rate", rotation_str),
    ]
    if "nvme_version" in data:
        rows.append(("NVMe version", data["nvme_version"].get("string")))
    if "ata_version" in data:
        rows.append(("ATA version", data["ata_version"].get("string")))
    for k, v in rows:
        if v:
            t.add_row(k, str(v))
    console.print(t)


def render_nvme_highlights(data: dict[str, Any], triggers: list[str]) -> None:
    log = data.get("nvme_smart_health_information_log", {})
    smart_pass = data.get("smart_status", {}).get("passed")
    temp = data.get("temperature", {}).get("current") or log.get("temperature")
    crit = log.get("critical_warning", 0)
    pct_used = log.get("percentage_used")
    spare = log.get("available_spare")
    spare_thr = log.get("available_spare_threshold")
    media_err = log.get("media_errors")
    unsafe = log.get("unsafe_shutdowns")
    cycles = log.get("power_cycles")
    poh = log.get("power_on_hours")
    dunits_w = log.get("data_units_written")  # each unit = 512000 bytes
    dunits_r = log.get("data_units_read")
    err_entries = log.get("num_err_log_entries")

    tbw_bytes = dunits_w * 512_000 if dunits_w else None
    tbr_bytes = dunits_r * 512_000 if dunits_r else None
    unsafe_ratio = (unsafe / cycles) if (unsafe and cycles) else None

    t = Table(title="Health Highlights (NVMe)", title_style="bold cyan")
    t.add_column("Metric")
    t.add_column("Value")
    t.add_column("Status")

    def add(metric: str, value: Any, level: str, note: str = ""):
        t.add_row(
            metric,
            str(value),
            Text(
                (
                    "✓"
                    if level == GREEN
                    else "!"
                    if level == YELLOW
                    else "✗"
                    if level == RED
                    else "?"
                )
                + (f" {note}" if note else ""),
                style=level,
            ),
        )

    lvl = GREEN if smart_pass else RED
    add("Overall SMART", "PASSED" if smart_pass else "FAILED", lvl)
    if not smart_pass:
        triggers.append("SMART overall FAILED")

    lvl = GREEN if crit == 0 else RED
    add("Critical Warning", f"0x{crit:02x}", lvl)
    if crit != 0:
        triggers.append(f"Critical Warning flags set: 0x{crit:02x}")

    warn_thr = data.get("temperature", {}).get("warning")
    lvl = classify(temp, 70, warn_thr or 85)
    add("Temperature", f"{temp} °C", lvl)
    if lvl == RED:
        triggers.append(f"Temperature {temp}°C exceeds warning threshold")

    lvl = classify(pct_used, 50, 80)
    add("Percentage Used", f"{pct_used}%", lvl)
    if lvl != GREEN and pct_used is not None:
        triggers.append(f"SSD wear: {pct_used}% used")

    if spare is not None:
        lvl = classify(
            spare, spare_thr + 15 if spare_thr else 20, spare_thr or 5, higher_is_worse=False
        )
        add("Available Spare", f"{spare}% (threshold {spare_thr}%)", lvl)
        if lvl == RED:
            triggers.append(f"Available Spare {spare}% ≤ threshold")

    lvl = classify(media_err, 1, 11)
    add("Media & Data Integrity Errors", media_err, lvl)
    if media_err and media_err > 0:
        triggers.append(f"{media_err} media errors")

    lvl = YELLOW if (unsafe_ratio and unsafe_ratio > 0.5) else GREEN
    extra = f" ({unsafe_ratio:.0%} of power cycles)" if unsafe_ratio else ""
    add("Unsafe Shutdowns", f"{unsafe}/{cycles}{extra}", lvl)
    if lvl == YELLOW:
        triggers.append(f"High unsafe-shutdown ratio: {unsafe}/{cycles}")

    lvl = classify(poh, 20000, 40000)
    add("Power On Hours", f"{poh} h", lvl)

    add("Power Cycles", cycles, DIM)

    if tbw_bytes:
        add("Data Written (host)", human_bytes(tbw_bytes), DIM)
    if tbr_bytes:
        add("Data Read (host)", human_bytes(tbr_bytes), DIM)

    lvl = classify(err_entries, 1, 101)
    add("Error Log Entries", err_entries, lvl)

    console.print(t)


def render_ata_highlights(data: dict[str, Any], triggers: list[str]) -> None:
    smart_pass = data.get("smart_status", {}).get("passed")
    attrs = {a["id"]: a for a in data.get("ata_smart_attributes", {}).get("table", [])}
    temp = data.get("temperature", {}).get("current")
    poh = data.get("power_on_time", {}).get("hours")
    cycles = data.get("power_cycle_count")

    def raw(id_: int) -> int | None:
        a = attrs.get(id_)
        if not a:
            return None
        return a.get("raw", {}).get("value")

    realloc = raw(5)
    pending = raw(197)
    uncorr = raw(198)
    reallocated_events = raw(196)
    upl = raw(174)
    e2e = raw(184)
    rep_unc = raw(187)
    udma_crc = raw(199)
    pct_used = None
    # Some vendors store remaining life in normalized of attr 231 or 177
    a177 = attrs.get(177)
    a231 = attrs.get(231)
    for a in (a231, a177):
        if a and "value" in a:
            # normalized value often = remaining life %
            pct_used = 100 - a["value"]
            break

    t = Table(title="Health Highlights (ATA/SATA)", title_style="bold cyan")
    t.add_column("Metric")
    t.add_column("Value")
    t.add_column("Status")

    def add(m, v, lvl):
        t.add_row(
            m,
            str(v),
            Text(
                "✓" if lvl == GREEN else "!" if lvl == YELLOW else "✗" if lvl == RED else "?",
                style=lvl,
            ),
        )

    lvl = GREEN if smart_pass else RED
    add("Overall SMART", "PASSED" if smart_pass else "FAILED", lvl)
    if not smart_pass:
        triggers.append("SMART overall FAILED")

    if temp is not None:
        lvl = classify(temp, 55, 70)
        add("Temperature", f"{temp} °C", lvl)

    if pct_used is not None:
        lvl = classify(pct_used, 50, 80)
        add("Percentage Used (est.)", f"{pct_used}%", lvl)
        if lvl != GREEN:
            triggers.append(f"Estimated wear ~{pct_used}%")

    lvl = classify(realloc, 1, 11)
    add("Reallocated Sectors (5)", realloc, lvl)
    if realloc and realloc > 0:
        triggers.append(f"{realloc} reallocated sectors")

    lvl = classify(pending, 1, 1)
    add("Current Pending (197)", pending, lvl)
    if pending and pending > 0:
        triggers.append(f"{pending} pending sectors — BAD")

    lvl = classify(uncorr, 1, 1)
    add("Offline Uncorrectable (198)", uncorr, lvl)
    if uncorr and uncorr > 0:
        triggers.append(f"{uncorr} uncorrectable sectors — BAD")

    add("Reallocation Events (196)", reallocated_events, classify(reallocated_events, 1, 11))

    if upl is not None:
        ratio = (upl / cycles) if cycles else 0
        lvl = YELLOW if ratio > 0.5 else GREEN
        add("Unexpected Power Loss (174)", f"{upl}/{cycles}" if cycles else str(upl), lvl)
        if lvl == YELLOW:
            triggers.append(f"High unexpected power loss: {upl}/{cycles}")

    if e2e is not None:
        lvl = classify(e2e, 1, 11)
        add("End-to-End Error (184)", e2e, lvl)
        if e2e > 0:
            triggers.append(f"{e2e} end-to-end errors")

    if rep_unc is not None:
        lvl = classify(rep_unc, 1, 11)
        add("Reported Uncorrect (187)", rep_unc, lvl)
        if rep_unc > 0:
            triggers.append(f"{rep_unc} reported uncorrectable errors")

    if udma_crc is not None:
        lvl = classify(udma_crc, 1, 101)
        add("UDMA CRC Error (199)", udma_crc, lvl)
        if udma_crc > 0:
            triggers.append(f"{udma_crc} UDMA CRC errors (check cable)")

    lvl = classify(poh, 20000, 40000)
    add("Power On Hours", poh, lvl)
    add("Power Cycles", cycles, DIM)

    console.print(t)


def render_raw(data: dict[str, Any]) -> None:
    if "nvme_smart_health_information_log" in data:
        log = data["nvme_smart_health_information_log"]
        t = Table(title="Raw NVMe Health Log", title_style="bold dim")
        t.add_column("Field", style="dim")
        t.add_column("Value")
        for k, v in log.items():
            t.add_row(k, str(v))
        console.print(t)
    elif "ata_smart_attributes" in data:
        t = Table(title="Raw ATA Attributes", title_style="bold dim")
        for col in ["ID", "Name", "Value", "Worst", "Thresh", "Raw", "When failed"]:
            t.add_column(col)
        for a in data["ata_smart_attributes"].get("table", []):
            t.add_row(
                str(a.get("id")),
                a.get("name", ""),
                str(a.get("value", "")),
                str(a.get("worst", "")),
                str(a.get("thresh", "")),
                str(a.get("raw", {}).get("string", a.get("raw", {}).get("value", ""))),
                a.get("when_failed", "-") or "-",
            )
        console.print(t)


def render_verdict(triggers: list[str]) -> None:
    if not triggers:
        console.print(
            Panel(
                "[green bold]✅ Drive is healthy — all key metrics within normal range[/green bold]",
                title="Verdict",
            )
        )
        return
    critical = [
        t
        for t in triggers
        if any(w in t.lower() for w in ("failed", "pending", "uncorrectable", "critical"))
    ]
    style = "red bold" if critical else "yellow bold"
    prefix = "❌ Do not buy / serious issues:" if critical else "⚠️  Warnings:"
    body = f"[{style}]{prefix}[/{style}]\n" + "\n".join(f"  • {t}" for t in triggers)
    console.print(Panel(body, title="Verdict"))


def print_smart(data: dict[str, Any], fallback_size: int = 0) -> tuple[list[str], bool]:
    """Render the full SMART report; return (triggers, smart_passed)."""
    render_identity(data, fallback_size=fallback_size)
    triggers: list[str] = []
    if "nvme_smart_health_information_log" in data:
        render_nvme_highlights(data, triggers)
    elif "ata_smart_attributes" in data:
        render_ata_highlights(data, triggers)
    else:
        console.print("[yellow]No recognizable SMART section in output[/yellow]")
    render_raw(data)
    render_verdict(triggers)
    smart_passed = bool(data.get("smart_status", {}).get("passed"))
    return triggers, smart_passed


@dataclass
class RunSummary:
    smart_triggers: list[str]
    smart_passed: bool
    selftest: str  # 'passed' | 'failed' | 'inferred' | 'unknown'
    bench_mb_s: float | None


def _render_combined_summary(disk: DiskInfo, s: RunSummary) -> None:
    red_words = ("failed", "pending", "uncorrectable", "critical", "bad")
    has_red = (
        (not s.smart_passed)
        or s.selftest == "failed"
        or any(any(w in t.lower() for w in red_words) for t in s.smart_triggers)
    )
    has_yellow = bool(s.smart_triggers) and not has_red

    if has_red:
        banner = "[red bold]❌ FAIL — do not trust this drive[/red bold]"
    elif has_yellow:
        banner = "[yellow bold]⚠️  WARN — review the notes below[/yellow bold]"
    else:
        banner = "[green bold]✅ PASS — drive looks healthy[/green bold]"

    lines = [
        banner,
        "",
        f"Device:     {disk.device}  {disk.model}  {disk.size_human}",
        f"SMART:      {'PASSED' if s.smart_passed else 'FAILED'}"
        + (f" — {len(s.smart_triggers)} trigger(s)" if s.smart_triggers else ""),
        f"Self-test:  {s.selftest}",
        f"Benchmark:  {s.bench_mb_s:.0f} MB/s aggregate" if s.bench_mb_s else "Benchmark:  n/a",
    ]
    if s.smart_triggers:
        lines.append("")
        lines.append("Triggers:")
        for t in s.smart_triggers:
            lines.append(f"  • {t}")
    console.print(Panel("\n".join(lines), title="Combined Summary"))


def run_all_except_full(disk: DiskInfo) -> None:
    """Orchestrator: SMART + short self-test + benchmark, then combined summary."""
    console.rule("[bold]1/3  SMART[/bold]")
    data = smart_fetch(disk.device)
    triggers, smart_passed = print_smart(data, fallback_size=disk.size_bytes)

    console.rule("[bold]2/3  Short self-test[/bold]")
    selftest = short_self_test(disk.device)

    console.rule("[bold]3/3  Benchmark (8 GB, 4 streams)[/bold]")
    bench = benchmark(disk.device)

    console.rule("[bold]Summary[/bold]")
    _render_combined_summary(disk, RunSummary(triggers, smart_passed, selftest, bench))


def _report_self_test_result(
    device: str, log: dict[str, Any], is_nvme: bool, before: dict[str, int] | None = None
) -> str:
    """Print and return status: 'passed' | 'failed' | 'inferred' | 'unknown'.
    Fallback 1: smartctl text output. Fallback 2: diff SMART error counters before/after."""
    latest = None
    passed: bool | None = None
    res_str: str | None = None

    if is_nvme:
        entries = log.get("table") or log.get("entries") or []
        if entries:
            latest = entries[0]
            result = latest.get("self_test_result", {})
            res_str = result.get("string") or str(result.get("value", "?"))
            passed = result.get("value") == 0 or "completed without error" in res_str.lower()
    else:
        tbl = log.get("standard", {}).get("table", [])
        if tbl:
            latest = tbl[0]
            status = latest.get("status", {})
            passed = (
                status.get("passed", False) or "without error" in status.get("string", "").lower()
            )
            res_str = status.get("string", "?")

    if latest is not None and passed is not None:
        style = "green bold" if passed else "red bold"
        verdict = "✅ PASSED" if passed else "❌ FAILED"
        console.print(f"[{style}]{verdict}[/{style}] — {res_str}")
        return "passed" if passed else "failed"

    # Fallback 1: text output (some drives format log differently)
    console.print("[dim]No parseable JSON log entry; checking smartctl text output…[/dim]")
    r = run(["sudo", "smartctl", "-l", "selftest", device])
    txt = r.stdout.strip()
    low = txt.lower()
    if "completed without error" in low:
        console.print("[green bold]✅ PASSED[/green bold] (from text log)")
        return "passed"
    if "failed" in low and "failed in" in low:
        console.print("[red bold]❌ FAILED — review text:[/red bold]")
        console.print(txt)
        return "failed"

    # Fallback 2: diff SMART error counters (for drives that don't persist self-test log)
    if before is not None:
        after = _health_snapshot(device)
        deltas = {k: after[k] - before[k] for k in before}
        grew_errors = deltas["media_errors"] > 0 or deltas["num_err_log_entries"] > 0
        crit_now = after["critical_warning"] != 0
        still_passed = after["smart_passed"] == 1
        if still_passed and not grew_errors and not crit_now:
            console.print(
                "[green bold]✅ PASSED (inferred)[/green bold]\n"
                f"[dim]Drive does not persist self-test log. SMART still PASSED, "
                f"no new media_errors (+{deltas['media_errors']}) or error log entries "
                f"(+{deltas['num_err_log_entries']}), critical_warning=0.[/dim]"
            )
            return "inferred"
        msg = []
        if not still_passed:
            msg.append("SMART overall now FAILED")
        if grew_errors:
            msg.append(
                f"errors grew: media +{deltas['media_errors']}, log +{deltas['num_err_log_entries']}"
            )
        if crit_now:
            msg.append(f"critical_warning now 0x{after['critical_warning']:02x}")
        console.print(f"[red bold]❌ Problem detected:[/red bold] {'; '.join(msg)}")
        return "failed"

    console.print("[yellow]Unable to determine self-test result[/yellow]")
    console.print(txt or "[dim](empty log)[/dim]")
    return "unknown"


def _health_snapshot(device: str) -> dict[str, int]:
    """Snapshot key error counters so we can diff after a self-test."""
    data = smart_fetch(device)
    log = data.get("nvme_smart_health_information_log", {})
    return {
        "media_errors": log.get("media_errors", 0),
        "num_err_log_entries": log.get("num_err_log_entries", 0),
        "critical_warning": log.get("critical_warning", 0),
        "smart_passed": 1 if data.get("smart_status", {}).get("passed") else 0,
    }


def short_self_test(device: str) -> str:
    """Run short self-test; returns status: 'passed' | 'failed' | 'inferred' | 'unknown'."""
    console.print(f"[cyan]Starting short self-test on {device}...[/cyan]")
    before = _health_snapshot(device)
    run(["sudo", "smartctl", "-t", "short", device])
    console.print("Polling self-test status (Ctrl-C to stop polling; test continues on device)...")
    try:
        while True:
            time.sleep(15)
            r = run(["sudo", "smartctl", "-l", "selftest", "-j", device])
            try:
                j = json.loads(r.stdout)
            except json.JSONDecodeError:
                console.print(r.stdout[-500:])
                continue
            # NVMe
            nvme_log = j.get("nvme_self_test_log")
            if nvme_log is not None:
                st = nvme_log.get("current_self_test_operation", {})
                op = st.get("value")
                if op == 0:
                    console.print("[green]Self-test finished.[/green]")
                    return _report_self_test_result(device, nvme_log, is_nvme=True, before=before)
                console.print(f"  in progress ({st.get('string', f'op={op}')})…")
                continue
            # ATA
            ata_log = j.get("ata_smart_self_test_log")
            if ata_log is not None:
                tbl = ata_log.get("standard", {}).get("table", [])
                if tbl:
                    latest = tbl[0]
                    status = latest.get("status", {}).get("string", "")
                    console.print(f"  {status}")
                    if "in progress" not in status.lower() and "remaining" not in status.lower():
                        return _report_self_test_result(
                            device, ata_log, is_nvme=False, before=before
                        )
    except KeyboardInterrupt:
        console.print("[dim]Stopped polling — test continues on device.[/dim]")
        return "unknown"


def _raw_device(device: str) -> str:
    """/dev/diskN → /dev/rdiskN (raw char device, bypasses buffer cache)."""
    if device.startswith("/dev/disk"):
        return "/dev/r" + device[len("/dev/") :]
    return device


def benchmark(device: str, gb: int = 8, streams: int = 4) -> float | None:
    """Multi-stream sequential read benchmark. Returns aggregate MB/s, or None on failure."""
    raw = _raw_device(device)
    per_stream_mb = (gb * 1024) // streams
    console.print(
        f"[cyan]Sequential read benchmark on {raw}: "
        f"{streams} parallel streams × {per_stream_mb} MB (total {gb} GB, read-only)[/cyan]"
    )
    procs = []
    t0 = time.time()
    for i in range(streams):
        offset_mb = i * per_stream_mb
        procs.append(
            subprocess.Popen(
                [
                    "sudo",
                    "dd",
                    f"if={raw}",
                    "of=/dev/null",
                    "bs=1m",
                    f"count={per_stream_mb}",
                    f"iseek={offset_mb}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )
    rcs = [p.wait() for p in procs]
    dt = time.time() - t0
    if any(rc != 0 for rc in rcs):
        console.print(f"[red]dd failed (return codes: {rcs})[/red]")
        return None
    mb_s = (gb * 1024) / dt
    console.print(
        f"[bold]~{mb_s:.0f} MB/s[/bold] aggregate ({gb} GB in {dt:.2f}s, {streams} streams)"
    )
    console.print(
        "[dim]Note: macOS dd via /dev/rdisk is not the best benchmark tool. "
        "For definitive numbers use Blackmagic Disk Speed Test or `fio`.[/dim]"
    )
    return mb_s


def full_read(device: str, size_bytes: int, streams: int = 4) -> None:
    """Read every byte of the device via N parallel threads on disjoint regions.
    Progress bar + ETA from aggregate throughput. On read error: count, skip chunk, continue.
    Ctrl-C stops cleanly and shows partial result."""
    raw = _raw_device(device)
    gb = size_bytes / 1024**3
    # empirical estimate: parallel read through TB3 bridge ~1.5-2 GB/s
    est_gbs = 1.5
    est_min = (gb / est_gbs) / 60 if gb else 0
    prompt = (
        f"Full read of {raw} (~{gb:.0f} GB, ETA ≈ {est_min:.0f} min at ~{est_gbs} GB/s)? Read-only."
    )
    if not questionary.confirm(prompt, default=False).ask():
        return

    if size_bytes <= 0:
        console.print("[red]Device size unknown — cannot partition for parallel read.[/red]")
        return

    chunk = 4 * 1024 * 1024  # 4 MiB per read
    region_size = size_bytes // streams
    boundaries = [
        (i * region_size, (i + 1) * region_size if i < streams - 1 else size_bytes)
        for i in range(streams)
    ]

    total_read = 0
    errors_log: list[tuple[int, str]] = []
    stop_flag = threading.Event()
    lock = threading.Lock()

    def worker(start: int, end: int) -> None:
        nonlocal total_read
        try:
            fh = open(raw, "rb", buffering=0)
        except OSError as e:
            with lock:
                errors_log.append((start, f"open failed: {e}"))
            return
        try:
            fh.seek(start)
            pos = start
            while pos < end and not stop_flag.is_set():
                to_read = min(chunk, end - pos)
                try:
                    data = fh.read(to_read)
                except OSError as e:
                    with lock:
                        errors_log.append((pos, str(e)))
                    pos += to_read
                    with lock:
                        total_read += to_read
                    try:
                        fh.seek(pos)
                    except OSError:
                        break
                    continue
                if not data:
                    break
                pos += len(data)
                with lock:
                    total_read += len(data)
        finally:
            fh.close()

    progress = Progress(
        TextColumn("[bold cyan]{task.description}"),
        BarColumn(bar_width=None),
        DownloadColumn(),
        TransferSpeedColumn(),
        TextColumn("•"),
        TimeElapsedColumn(),
        TextColumn("/"),
        TimeRemainingColumn(),
        console=console,
        transient=False,
    )

    threads = [threading.Thread(target=worker, args=b, daemon=True) for b in boundaries]
    interrupted = False
    try:
        with progress:
            task = progress.add_task(f"reading ({streams} streams)", total=size_bytes)
            for t in threads:
                t.start()
            last = 0
            while any(t.is_alive() for t in threads):
                time.sleep(0.25)
                with lock:
                    cur = total_read
                progress.update(task, advance=cur - last)
                last = cur
            # Final flush
            with lock:
                cur = total_read
            progress.update(task, advance=cur - last)
    except KeyboardInterrupt:
        interrupted = True
        stop_flag.set()
        console.print("[yellow]Stopping workers…[/yellow]")
        for t in threads:
            t.join(timeout=5)

    console.print(f"[dim]Read {human_bytes(total_read)} of {human_bytes(size_bytes)}[/dim]")
    if interrupted:
        console.print("[yellow bold]⚠️  Interrupted — surface read incomplete[/yellow bold]")
    elif not errors_log:
        console.print("[green bold]✅ Full surface read completed — no I/O errors[/green bold]")
    else:
        console.print(f"[red bold]❌ {len(errors_log)} read errors detected[/red bold]")
        for offset, msg in errors_log[:10]:
            console.print(f"  at offset {human_bytes(offset)}: {msg}")
        if len(errors_log) > 10:
            console.print(f"  ... and {len(errors_log) - 10} more")


def _guard_internal(disk: DiskInfo, action: str) -> bool:
    """For internal/system drives, require explicit confirmation before I/O-heavy ops."""
    if not disk.internal:
        return True
    console.print(
        f"[yellow]⚠️  {disk.device} is the INTERNAL system drive.[/yellow] "
        f"'{action}' will read from it at full speed and may impact system responsiveness."
    )
    return bool(questionary.confirm("Proceed anyway?", default=False).ask())


def interactive_actions(disk: DiskInfo) -> None:
    while True:
        action = questionary.select(
            "Next action:",
            choices=[
                questionary.Choice("Re-read SMART", "smart"),
                questionary.Choice("Short self-test (~2 min)", "short"),
                questionary.Choice("Benchmark seq read (8 GB)", "bench"),
                questionary.Choice("Run all (except full read) ~3 min", "all"),
                questionary.Choice(f"Full surface read (~{disk.size_human}, slow)", "full"),
                questionary.Choice("Quit", "quit"),
            ],
        ).ask()
        if action in (None, "quit"):
            return
        if action == "smart":
            print_smart(smart_fetch(disk.device), fallback_size=disk.size_bytes)
        elif action == "short":
            if _guard_internal(disk, "short self-test"):
                short_self_test(disk.device)
        elif action == "bench":
            if _guard_internal(disk, "benchmark"):
                benchmark(disk.device)
        elif action == "all":
            if _guard_internal(disk, "full test run"):
                run_all_except_full(disk)
        elif action == "full":
            if _guard_internal(disk, "full surface read"):
                full_read(disk.device, disk.size_bytes)


def main() -> None:
    ap = argparse.ArgumentParser(description="SSD health check (SMART + optional tests)")
    ap.add_argument("device", nargs="?", help="/dev/diskN (if omitted — interactive menu)")
    ap.add_argument(
        "--allow-internal", action="store_true", help="Show internal system drive in menu"
    )
    ap.add_argument(
        "--list",
        action="store_true",
        dest="list_only",
        help="List enumerated disks and exit (no sudo/smartctl needed)",
    )
    ap.add_argument(
        "--run-all",
        action="store_true",
        help="Run SMART + self-test + benchmark without interactive menu",
    )
    args = ap.parse_args()

    if args.list_only:
        disks = list_disks(include_internal=True)
        if not disks:
            console.print("[yellow]No physical disks found[/yellow]")
            return
        for d in disks:
            console.print(d.label())
        return

    require_smartctl()

    if args.device:
        disks = list_disks(include_internal=True)
        disk = next((d for d in disks if d.device == args.device), None)
        if not disk:
            console.print(
                f"[yellow]Device {args.device} not found in diskutil; querying anyway[/yellow]"
            )
            disk = DiskInfo(
                device=args.device,
                model="?",
                size_bytes=0,
                protocol="?",
                internal=False,
                removable=False,
            )
    else:
        disks = list_disks(include_internal=args.allow_internal)
        disk = select_disk(disks)
        if not disk:
            return

    console.rule(f"[bold]{disk.device}  {disk.model}  {disk.size_human}[/bold]")
    if args.run_all:
        run_all_except_full(disk)
        return
    print_smart(smart_fetch(disk.device), fallback_size=disk.size_bytes)
    interactive_actions(disk)


if __name__ == "__main__":
    main()
