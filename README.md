# ssd-check

Quick SSD health check tool for macOS — focused on evaluating used drives before purchase or commissioning. Renders SMART in a human-readable form with colour-coded highlights, runs an optional self-test, a multi-stream read benchmark, and a parallel full-surface read with a progress bar.

All operations are **read-only**. No writes, no formatting, no secure erase.

## Install

```sh
cd ~/workplace/ssd-check
./setup.sh
```

The script:
- installs `smartmontools` via Homebrew (if missing);
- creates `.venv` and installs `rich`, `questionary`, `pytest`.

Requirements: macOS, Python 3.9+, Homebrew.

## Usage

Interactive — menu of external disks:
```sh
sudo ./.venv/bin/python ssd-check.py
```

Specific device (no menu):
```sh
sudo ./.venv/bin/python ssd-check.py /dev/disk7
```

List enumerated disks without running anything (no sudo needed):
```sh
./.venv/bin/python ssd-check.py --list
```

Include the internal system drive in the menu (hidden by default):
```sh
sudo ./.venv/bin/python ssd-check.py --allow-internal
```

Non-interactive: SMART + self-test + benchmark + combined summary:
```sh
sudo ./.venv/bin/python ssd-check.py /dev/disk7 --run-all
```

Selecting an internal drive will ask for extra confirmation before each I/O-heavy operation (self-test / benchmark / full read).

`sudo` is required for raw-device access (`/dev/rdiskN`) and `smartctl`.

## What you see

### 1. Identity
Model, serial, firmware, capacity, interface, NVMe/ATA version. Empty fields are hidden.

### 2. Health Highlights
Colour-coded key metrics:
- 🟢 OK
- 🟡 warning
- 🔴 critical

**NVMe**:

| Metric | 🟡 Yellow | 🔴 Red |
|---|---|---|
| Overall SMART | — | not passed |
| Critical Warning | — | ≠ 0 |
| Temperature | >70 °C | > warn threshold |
| Percentage Used | >50 % | >80 % |
| Available Spare | <20 % | ≤ threshold |
| Media & Data Integrity Errors | ≥1 | ≥11 |
| Unsafe Shutdowns | >50 % of power cycles | — |
| Power On Hours | >20 000 | >40 000 |
| Error Log Entries | ≥1 | ≥101 |

**SATA/ATA**:

| Metric | 🟡 | 🔴 |
|---|---|---|
| Reallocated Sectors (5) | ≥1 | ≥11 |
| Current Pending (197) | ≥1 | ≥1 |
| Offline Uncorrectable (198) | ≥1 | ≥1 |
| Reallocation Events (196) | ≥1 | ≥11 |
| Unexpected Power Loss (174) | >50 % of power cycles | — |
| End-to-End Error (184) | ≥1 | ≥11 |
| Reported Uncorrect (187) | ≥1 | ≥11 |
| UDMA CRC Error (199) | ≥1 | ≥101 |
| Percentage Used (attrs 231/177 est.) | >50 % | >80 % |
| Power On Hours | >20 000 | >40 000 |

### 3. Raw
Full NVMe health log or ATA SMART attribute table for manual inspection.

### 4. Verdict
Summary panel based on triggers:
- ✅ drive is healthy — all metrics within normal range;
- ⚠️ warnings — yellow markers (wear, unsafe shutdowns, etc.);
- ❌ do not buy — red markers (failed SMART, pending/uncorrectable sectors, critical warning).

## Extra actions (menu after SMART)

### Short self-test (~2 min)
`smartctl -t short` — built-in controller diagnostic. Result is determined via a three-layer fallback:
1. Parse `nvme_self_test_log.table[]` / `ata_smart_self_test_log.standard.table[]`.
2. Fall back to the text output of `smartctl -l selftest`.
3. For drives that do not persist self-test history (e.g. Crucial P310), diff the SMART snapshot before/after: if there are no new `media_errors`, no new `num_err_log_entries`, `critical_warning == 0`, and SMART is still PASSED → `✅ PASSED (inferred)`.

### Benchmark seq read (8 GB)
Four parallel `dd` streams on disjoint regions of `/dev/rdiskN`. Aggregate throughput is reported. A single `dd` on macOS raw-disk rarely saturates the NVMe link; multi-stream produces a number closer to the real bandwidth.

For a definitive figure use Blackmagic Disk Speed Test or `fio`.

### Run all (except full read)
Sequences SMART → short self-test → benchmark and prints a combined Summary panel with a single verdict (🟢 PASS / 🟡 WARN / 🔴 FAIL) plus triggers.

### Full surface read
Reads every byte of the device through 4 parallel Python threads on disjoint regions.
- Progress bar with aggregate speed, elapsed, and ETA.
- A chunk that raises a read error is logged (offset + message) and scanning continues from the next chunk.
- `Ctrl-C` stops workers cleanly and reports how far the scan got.

Typical time on a TB3 bridge (~1.5 GB/s aggregate):
- 512 GB ≈ 5-6 min
- 1 TB ≈ 11 min
- 4 TB ≈ 40 min

## Typical workflow for a used SSD

1. Plug in → `sudo ./.venv/bin/python ssd-check.py`.
2. Check the Verdict:
   - ❌ → return the drive.
   - ⚠️ → investigate the triggers (unsafe shutdowns on USB/TB are usually fine; reallocated/pending sectors are a reason to decline).
   - ✅ → continue.
3. Run short self-test → `✅ PASSED`.
4. Benchmark → throughput matches spec.
5. Full surface read → every sector reads without errors.
6. Before unplugging: `diskutil eject /dev/diskN`.

## Tests

```sh
.venv/bin/pytest tests/ -v
```

Covers:
- helper functions (`classify`, `_capacity_bytes`, `_raw_device`, `human_bytes`);
- NVMe + SATA highlight rendering on 6 fixtures (healthy / worn / failing × NVMe / SATA);
- verdict panel content and colour;
- SATA attribute coverage matrix — ensures IDs 5, 9, 12, 174, 177, 184, 187, 194, 196, 197, 198, 199, 231 are all referenced in `render_ata_highlights`;
- critical NVMe log fields presence;
- `list_disks()` with a synthetic `diskutil` response exercising multi-disk selection.

## Project layout

```
ssd-check/
├── setup.sh                — dependency installer
├── requirements.txt        — rich, questionary, pytest
├── ssd-check.py            — main script
├── README.md               — this file
├── README.ru.md            — Russian translation
├── tests/                  — pytest suite + fixtures/*.json
└── .venv/                  — Python venv (created by setup.sh)
```

## Safety

- Zero write operations: `smartctl -a / -t short / -l selftest`, read-only `diskutil` subcommands, `dd if=…rdiskN of=/dev/null` (benchmark) or Python-side reads (full surface).
- `subprocess` never uses `shell=True` on interpolated arguments.
- The internal system drive is hidden by default; `--allow-internal` surfaces it and each I/O-heavy action additionally prompts.
- `smartctl -t short` is non-destructive per the NVMe/ATA specification — user data is not touched.

---

[Русская версия](./README.ru.md)
