# GitHub delivery and release

## Repository model

The independent [asynckb repository](https://github.com/198lma/asynckb)
hosts the source and versioned releases. Wheel metadata links to the
matching source tag and GitHub Release.

- Protect `main`; prohibit force pushes and require the `Regression Tests`
  check before merging.
- Use pull requests for source changes.
- Keep KES credentials in the protected GitHub Environment `kes-test`.
- Publish binary artifacts through GitHub Releases, not Git commits.

## CI layers

1. `.github/workflows/tests.yml` runs static checks and KES-independent unit
   tests on GitHub-hosted runners.
2. `.github/workflows/kes-integration.yml` runs the complete three-mode suite
   on a runner labelled `self-hosted`, `linux`, `x64`, and `kes`.
3. `.github/workflows/release.yml` builds and checks the wheels. A manual
   run produces Actions artifacts only. A push of the matching version tag
   also creates a GitHub Release.
4. `.github/workflows/publish.yml` promotes the checked release wheels to
   a manually selected index using OpenID Connect (OIDC).

The self-hosted runner must be managed as a non-root service account, have
network access only to the test KES instances, and contain no production
credentials.

## GitHub Environment secrets

```text
ASYNCKB_KES_HOST
ASYNCKB_KES_USER
ASYNCKB_KES_PASSWORD
ASYNCKB_KES_DATABASE
ASYNCKB_KES_MYSQL_PORT
ASYNCKB_KES_ORACLE_PORT
ASYNCKB_KES_SQLSERVER_PORT
```

## Wheel matrix

Build standard CPython wheels on Linux x86_64 (glibc 2.17 or newer) and
Windows AMD64. The release contains exactly the following 12 wheels and
`SHA256SUMS`. Each filename is `asynckb-<version>-<tags>.whl`.
The two equivalent manylinux platform tags may appear in either order.

| Python | Linux tags | Windows tags |
| --- | --- | --- |
| 3.9 | cp39-cp39-manylinux_2_17_x86_64.manylinux2014_x86_64 | cp39-cp39-win_amd64 |
| 3.10 | cp310-cp310-manylinux_2_17_x86_64.manylinux2014_x86_64 | cp310-cp310-win_amd64 |
| 3.11 | cp311-cp311-manylinux_2_17_x86_64.manylinux2014_x86_64 | cp311-cp311-win_amd64 |
| 3.12 | cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64 | cp312-cp312-win_amd64 |
| 3.13 | cp313-cp313-manylinux_2_17_x86_64.manylinux2014_x86_64 | cp313-cp313-win_amd64 |
| 3.14 | cp314-cp314-manylinux_2_17_x86_64.manylinux2014_x86_64 | cp314-cp314-win_amd64 |

## Local builds

Start in a clean checkout with an empty `wheelhouse/`. The build host
uses Python 3.12 to run cibuildwheel. The target interpreters, architecture
and Linux image are configured in `pyproject.toml`.

On Linux x86_64, start Docker and verify access before building.

```bash
docker info
python3.12 -m venv .venv-build
.venv-build/bin/python -m pip install cibuildwheel==3.3.0
export CIBW_MANYLINUX_X86_64_IMAGE=manylinux2014
.venv-build/bin/python -m cibuildwheel --platform linux --output-dir wheelhouse
```

On Windows AMD64, install Visual Studio Build Tools with the C++ desktop
workload and Windows SDK. Run in PowerShell.

```powershell
py -3.12 -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install cibuildwheel==3.3.0
.\.venv-build\Scripts\python.exe -m cibuildwheel --platform windows --output-dir wheelhouse
```

Copy only the six top-level driver wheels from each host into a clean
`dist/` directory on Linux. Use `project.version` in `pyproject.toml`.

```bash
python3.12 -m pip install twine check-wheel-contents auditwheel
python3.12 -m twine check --strict dist/*.whl
python3.12 -m check_wheel_contents dist/*.whl
for wheel in dist/*manylinux*.whl; do
    python3.12 -m auditwheel show "$wheel"
done
python3.12 tools/release_wheels.py dist 1.0.0
cd dist
sha256sum -c SHA256SUMS
```

In each isolated target interpreter, the build imports the driver and native
extensions without SQLAlchemy or greenlet. It then installs the SQLAlchemy
extra offline, loads the registered dialect and creates an async engine
without opening a database connection. Finally it installs the Alembic extra,
runs `pip check` and executes the KES and review unit suites.

## Optional Linux ARM64

Run **Release** manually with **arm64** enabled. The native
`ubuntu-24.04-arm` runner builds six CPython 3.9 through 3.14 wheels
using manylinux2014 aarch64. The `arm64-preview` artifact has its own
`SHA256SUMS`. The matching runtime bundles are in `offline-ubuntu-24.04-arm`.
This build cannot publish a GitHub Release or enter the standard PyPI set.
For a local build on an ARM64 Docker host, set `CIBW_ARCHS_LINUX=aarch64`
before the Linux command and check a clean ARM-only directory with
`python3 tools/release_wheels.py dist 1.0.0 --arm64`.

## Offline installation

Each interpreter downloads binary dependencies for its own platform and
verifies installation with the index disabled. The separate Actions artifacts
`offline-ubuntu-latest` and `offline-windows-latest` contain the same per-target directories
as `wheelhouse/offline/` locally. Each includes the driver, SQLAlchemy 2.0,
greenlet, typing_extensions, Alembic and transitive dependencies. Python
3.9 and 3.10 also include async_timeout.

Copy the directory matching the target Python and OS to the offline machine.
Check the per-directory `SHA256SUMS` with `sha256sum -c SHA256SUMS` on Linux.
On Windows, compare `Get-FileHash -Algorithm SHA256 *.whl` with the manifest.
From that directory in a fresh virtual environment, choose the appropriate
install command and run the dependency check.

```text
python -m pip install --no-index --find-links . asynckb
python -m pip install --no-index --find-links . "asynckb[sqlalchemy]"
python -m pip install --no-index --find-links . "asynckb[alembic]"
python -m pip check
```

The runtime bundle excludes pytest and database test fixtures. See the
[wheel testing guide](kes-testing/WHEEL_INSTALLATION_TESTING.md) for the
additional test dependencies and test package.

## Release procedure

1. Update the version and URLs in `pyproject.toml`, the runtime version in
   `asynckb/_version.py`, the tag in `README.rst` and `CHANGELOG.md`.
2. Merge through a pull request after public CI passes.
3. Run `KES Integration` for `all` modes and retain its JUnit artifact.
4. Create and push a signed tag matching the package version:

   ```bash
   git tag -s v1.0.0 -m "asynckb 1.0.0"
   git push asynckb v1.0.0
   ```

5. Verify every GitHub Release asset against `SHA256SUMS`.
6. Install a release wheel in a clean environment outside the source tree and
   run the KES acceptance suite before promoting the release.

Pushing a tag does not publish to a Python index.

## License and independent-distribution review

The distribution name, Python import namespace and extension modules are
`asynckb`; the SQLAlchemy URL is `kingbase+asynckb://...`. Upstream names in
copyright headers and license attribution must not be renamed or removed.
Protocol terms, database compatibility identifiers and upstream API names
are not release branding and must not be blindly replaced.

The driver is licensed under Apache-2.0. The local `LICENSE`
retains its original text and adds a clearly separate explanatory note.
The source also includes PSF-2.0 code and the 0BSD pythoncapi_compat header;
package metadata therefore uses `Apache-2.0 AND PSF-2.0 AND 0BSD`.
This expression describes bundled components; it does not relicense them.

Before any public or customer release:

1. Retain the upstream copyright notices and author attribution. Ship
   `LICENSE`, `NOTICE`, `AUTHORS`, `LICENSES/PSF-2.0.txt`
   and `LICENSES/0BSD.txt` in every wheel. Check the built
   archives, not only the source-tree manifest.
2. Review every modified upstream file, including namespace-only renames,
   and add a prominent change notice while preserving its original legal
   header. Example: `Modified for asynckb: independent package namespace
   and KES compatibility; see CHANGELOG.md.` Use the file's comment syntax.
   For generated C, preserve generator notices and carry the attribution
   from the corresponding source. A central NOTICE or Git history alone
   does not satisfy Apache Section 4(b).
   Keep modification notices in generator templates as well, and recheck
   generated files after regeneration rather than assuming old headers
   survived.
3. Record functional changes and the upstream base version. Do not claim
   authorship of the upstream implementation or endorsement by upstream
   maintainers. Do not use upstream trademarks as release branding.
4. Confirm the legal copyright holder for project-specific changes,
   publisher account, contact details and authoritative self-hosted
   repository URL against the contract. Package metadata targets the new
   `198lma/asynckb` repository. The old CI badge was removed; add a new badge
   only after CI is running in the new repository. The existing Git remote
   alone does not establish contractual approval or copyright ownership.
   Do not invent a corporate copyright statement before ownership is
   confirmed.
5. Audit any dependencies or runtime libraries actually bundled into a
   release. This source-level notice inventory is not a complete SBOM for
   future repaired wheels, containers or offline dependency bundles.

Apache-2.0 permits modified, renamed and commercial redistribution subject
to its conditions; it does not by itself require publishing all changes
or grant trademark rights. Contractual IP and delivery obligations remain
separate. Obtain the release owner's legal approval before distribution.

## TestPyPI before production PyPI

1. Create GitHub environments `testpypi` and `pypi`. Restrict deployments to
   release tags and configure reviewers for production. Register a separate
   Trusted Publisher on each index for project `asynckb`, owner `198lma`,
   repository `asynckb`, workflow `publish.yml` and the matching environment.
2. Run **Publish wheels** on the release tag with `index=testpypi`.
   For example, use `gh workflow run publish.yml --ref v1.0.0 -f index=testpypi`.
   The verification job downloads the GitHub Release wheels and compares
   the complete regenerated manifest with the published one. Only the
   12 original driver wheels go to the OIDC job. Source archives, checksums
   and offline dependencies are excluded. No long-lived token is required.
3. In a clean environment outside the checkout, install the exact version
   from `https://test.pypi.org/simple/`. Install required dependencies from
   the approved production index separately; avoid mixing an untrusted
   `--extra-index-url` into the same resolution. Confirm the installed
   distribution/import identity, extension modules, license files,
   `kingbase+asynckb` entry point and three-mode acceptance results.
4. After approval, repeat **Publish wheels** on the same tag with `index=pypi`.
   TestPyPI and PyPI have separate accounts, project namespaces and release
   histories; availability on TestPyPI does not reserve the PyPI name.
   Uploaded filenames cannot be overwritten or reused, even after deletion.
   If changing an existing artifact, select a new version rather than
   attempting same-name/same-version replacement.

This checklist does not upload artifacts or establish that the final
project name, copyright owner or publisher authorization has been approved.
