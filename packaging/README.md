# Packaging

Artefacts for distributing `ssd-check` outside this repo.

## PyPI

Releases are published automatically from `.github/workflows/release.yml` on a `v*` tag, using PyPI Trusted Publishing (OIDC). Setup steps once:

1. Reserve the project name on PyPI: <https://pypi.org/manage/projects/>.
2. Configure trusted publisher (Project → Settings → Publishing):
   - Owner: your GitHub user/org
   - Repository: `ssd-check`
   - Workflow: `release.yml`
   - Environment: `pypi`
3. Tag a release: `git tag v0.1.0 && git push --tags`. The `release` workflow builds wheels and uploads to PyPI without storing any token.

## Homebrew tap

Brew formulas live in a separate repository named `homebrew-tap` (so that `brew tap USERNAME/tap` resolves correctly). To bootstrap:

1. Create a public repo `USERNAME/homebrew-tap` on GitHub.
2. Copy `Formula/ssd-check.rb` from this folder into the root of that repo, under `Formula/ssd-check.rb`.
3. After the first PyPI release, fill in the `sha256` of the sdist and each Python dependency's sdist. The fastest way is `brew install pypi-resources` or run:
   ```sh
   pip install homebrew-pypi-poet
   poet -f ssd-check >> Formula/ssd-check.rb
   ```
   then merge the generated `resource` blocks into the formula stub here.
4. `brew tap USERNAME/tap && brew install --build-from-source ssd-check` to verify locally.
5. Push the tap repo. End users now run:
   ```sh
   brew tap USERNAME/tap
   brew install ssd-check
   ```

## pipx (no extra setup)

After PyPI release, users can install without Brew:

```sh
pipx install ssd-check
```
