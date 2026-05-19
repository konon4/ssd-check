# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] — 2026-04-28

Initial public release.

### Added
- Interactive CLI for evaluating SSD health on macOS, primarily targeted at vetting used drives before purchase.
- `diskutil`-based disk enumeration with internal-drive guard (hidden behind `--allow-internal`, extra confirm before any I/O on the system disk).
- Human-readable rendering of NVMe and SATA SMART data via `rich`, with traffic-light highlights.
- Three-layer self-test result detection: parse `nvme_self_test_log.table` → fall back to `smartctl -l selftest` text → diff SMART error counters before/after for drives that don't persist the log.
- Multi-stream `dd` benchmark (4 parallel streams over disjoint regions) — produces realistic NVMe throughput on macOS where a single `dd` undersells the link.
- Parallel full-surface read with `rich.progress` (4 threads, aggregate ETA, bad-sector logging, clean Ctrl-C).
- "Run all (except full read)" combined verdict (PASS / WARN / FAIL).
- 27-test pytest suite: helpers (`classify`, `_capacity_bytes`, `_raw_device`, `human_bytes`); per-fixture rendering tests across 6 healthy/worn/failing JSON fixtures; verdict colour and content; SATA attribute coverage matrix (13 IDs); synthetic multi-disk enumeration; rendered-table snapshots.
- SATA attribute coverage for IDs 5, 9, 12, 174, 177, 184, 187, 194, 196, 197, 198, 199, 231.
- CLI flags: `--list`, `--run-all`, `--allow-internal`.
- English and Russian READMEs.
- MIT licence.

### Infrastructure
- `pyproject.toml` with hatchling backend and `ssd-check` console-script entry point.
- GitHub Actions CI: pytest matrix on macos-14, macos-15, ubuntu-latest × Python 3.9 / 3.11 / 3.12, plus a ruff lint job.
- GitHub Actions release workflow: PyPI publication via Trusted Publishing on `v*` tags, with GitHub release artefacts.
- Dependabot (pip + github-actions, weekly).

[Unreleased]: https://github.com/USERNAME/ssd-check/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/USERNAME/ssd-check/releases/tag/v0.1.0
