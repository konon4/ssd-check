# Contributing

Bug reports, vendor SMART fixtures and PRs are all welcome.

## Dev setup

```sh
git clone https://github.com/USERNAME/ssd-check
cd ssd-check
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
```

`smartmontools` is required for live runs but **not** for tests:

```sh
brew install smartmontools  # macOS
```

## Running tests

```sh
pytest
```

The test suite uses fixture JSON dumps (`tests/fixtures/`) — you don't need a real SSD attached.

## Adding a SMART fixture

If you encounter a drive that misclassifies, drop the raw `smartctl -a -j /dev/diskN` output into `tests/fixtures/<vendor>_<state>.json` and add a test case in `tests/test_highlights.py`. Sanitise the `serial_number` field before committing.

## Code style

`ruff` enforces both lint and format. Pre-commit will run them automatically; run manually with:

```sh
ruff check .
ruff format .
```

## Commit messages

Conventional Commits are encouraged but not required. Imperative mood, short subject (≤72 chars), explanation in the body if needed.

## Releasing (maintainers)

1. Bump version in `src/ssd_check/__init__.py` and `pyproject.toml`.
2. Add a section to `CHANGELOG.md` and move `[Unreleased]` items there.
3. Commit, then `git tag vX.Y.Z && git push --tags`.
4. The `release.yml` workflow builds, publishes to PyPI via Trusted Publishing, and attaches sdist + wheel to the GitHub release.
5. Update the Homebrew tap formula (see `packaging/README.md`).
