# ssd-check

> **SSD health check for macOS — before you Venmo the eBay seller.**

[![CI](https://github.com/USERNAME/ssd-check/actions/workflows/ci.yml/badge.svg)](https://github.com/USERNAME/ssd-check/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/ssd-check.svg)](https://pypi.org/project/ssd-check/)
[![Python versions](https://img.shields.io/pypi/pyversions/ssd-check.svg)](https://pypi.org/project/ssd-check/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

An opinionated SMART reader. CrystalDiskInfo on Windows tells you whether to trust a used drive in 5 seconds; on macOS the standard advice is "install smartmontools and read the raw output." `ssd-check` closes that gap: it reads SMART, runs an optional self-test, benchmarks read throughput, and gives you one of three answers — **✅ healthy**, **⚠️ warnings**, or **❌ do not buy** — with the triggers spelled out.

## 60-second buyer's checklist

```sh
# 1. Plug in the drive (USB / Thunderbolt enclosure is fine).
# 2. Run:
sudo ssd-check
# 3. Read the verdict panel. Done.
# 4. Optional: ~3 minutes of full battery of tests
sudo ssd-check --run-all
```

If the verdict is ✅, the drive is good. If ⚠️, read the listed triggers — most are non-fatal (unsafe shutdowns over USB are common). If ❌, return the drive.

## Demo

> _A recorded asciinema cast goes here. To regenerate after a change:_
>
> ```sh
> asciinema rec docs/demo.cast --idle-time-limit 1
> #   then run: ssd-check, run --run-all, demo full surface read briefly, exit
> agg docs/demo.cast docs/demo.svg
> ```

![demo](docs/demo.svg)

## Install

### Homebrew (recommended on macOS)
```sh
brew tap USERNAME/tap
brew install ssd-check
```

### pipx (cross-platform)
```sh
pipx install ssd-check
```

### From source
```sh
git clone https://github.com/USERNAME/ssd-check
cd ssd-check
pip install -e .
brew install smartmontools  # external dependency
```

## Usage

```sh
sudo ssd-check                    # interactive menu of external disks
sudo ssd-check /dev/disk7         # specific device, skip menu
sudo ssd-check --run-all /dev/disk7   # SMART + self-test + benchmark, no menu
ssd-check --list                  # enumerate disks (no sudo, no smartctl call)
sudo ssd-check --allow-internal   # include the system drive in the menu
```

`sudo` is required because raw-device access (`/dev/rdiskN`) and `smartctl` need root.

## How `ssd-check` decides

### NVMe

| Metric | 🟡 yellow at | 🔴 red at |
|---|---|---|
| Overall SMART | — | not passed |
| Critical Warning | — | ≠ 0 |
| Temperature | >70 °C | ≥ warning threshold |
| Percentage Used | >50 % | >80 % |
| Available Spare | <20 % | ≤ threshold |
| Media & Data Integrity Errors | ≥1 | ≥11 |
| Unsafe Shutdowns | >50 % of power cycles | — |
| Power On Hours | >20 000 | >40 000 |
| Error Log Entries | ≥1 | ≥101 |

### SATA / ATA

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
| Estimated wear (attrs 231 / 177) | >50 % | >80 % |

The verdict is the union of all triggers, classified by keyword (`failed`, `pending`, `uncorrectable`, `critical`, `bad` → red; everything else → yellow).

## Engineering notes

Three implementation details that make this more than a `smartctl` wrapper:

### Three-layer self-test result detection
NVMe drives are supposed to keep a self-test history in log page 06h, but a non-trivial fraction don't (Crucial P310, several USB-bridge enclosures). When `ssd-check` finds an empty `nvme_self_test_log.table`:
1. It falls back to `smartctl -l selftest` text output and matches `completed without error` / `failed in`.
2. If both JSON and text are silent, it diffs a SMART snapshot taken before the test against the post-test state. If `smart_status.passed` is still true, `media_errors` and `num_err_log_entries` haven't increased, and `critical_warning == 0`, the test is reported as **✅ PASSED (inferred)** with the diagnostic shown.

### Multi-stream `dd` benchmark
A single `dd if=/dev/rdiskN of=/dev/null bs=8m` on macOS hits ~600–700 MB/s on a modern NVMe drive that should do 2.5+ GB/s. The character-device path through xnu doesn't queue requests deeply enough for one process. `ssd-check` spawns 4 parallel `dd` streams over disjoint regions and reports the aggregate — much closer to real bandwidth.

### Parallel surface read with bad-sector continuation
Full-surface reads use 4 Python threads on disjoint regions, with `rich.progress` for live MB/s and ETA. A read error on a chunk doesn't kill the scan: the offset and exception are logged, the worker `seek()`s past the bad chunk, and scanning continues. At the end you get the list of failing offsets, not a `dd` exit code with no context.

## Compared to alternatives

|                         | DriveDx | smartmontools CLI | QDiskInfo | **ssd-check** |
|---                      |---|---|---|---|
| macOS native            | ✅ | ✅ | ❌ | ✅ |
| Open source             | ❌ | ✅ | ✅ | ✅ |
| Buyer-focused verdict   | partial | ❌ | ❌ | ✅ |
| Self-test inferred PASS | ❌ | ❌ | ❌ | ✅ |
| Multi-stream bench      | ❌ | ❌ | ❌ | ✅ |
| Surface read with ETA   | ❌ | ❌ | ❌ | ✅ |
| Cost                    | $$$ | free | free | free |

## Tests

```sh
pip install -e ".[dev]"
pytest
```

Coverage includes unit tests for `classify`, `_capacity_bytes`, `_raw_device`, `human_bytes`; rendering tests for both NVMe and SATA on healthy / worn / failing fixtures; verdict-panel content checks; an attribute-coverage matrix that fails if any of 13 critical SATA SMART IDs are removed; a synthetic `diskutil` test for multi-disk enumeration; and snapshot-style assertions on the rendered tables.

## Project layout

```
ssd-check/
├── pyproject.toml
├── src/ssd_check/
│   ├── __init__.py
│   ├── __main__.py
│   └── cli.py            # everything lives here (single-file design)
├── tests/                # pytest suite + fixtures/*.json
├── packaging/            # Homebrew formula stub + publishing notes
├── .github/workflows/    # CI + release pipelines
├── README.md
├── README.ru.md          # Russian translation
├── CHANGELOG.md
├── CONTRIBUTING.md
└── LICENSE
```

## Safety

- Zero write operations: `smartctl -a / -t short / -l selftest`, read-only `diskutil`, `dd if=…rdiskN of=/dev/null` (benchmark), Python-side reads from the raw device (full surface).
- `subprocess` is never invoked with `shell=True` on interpolated arguments.
- The internal system drive is hidden by default; `--allow-internal` surfaces it and each I/O-heavy operation additionally prompts.
- `smartctl -t short` is non-destructive per the NVMe and ATA specifications — user data is not touched.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). New SMART vendor fixtures and edge-case bug reports are especially welcome.

## License

[MIT](LICENSE).

---

[Русская версия](./README.ru.md)
