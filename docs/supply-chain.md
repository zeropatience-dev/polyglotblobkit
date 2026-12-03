# Dependency and build maintenance

## Dependency scopes

| Scope | Sources and policy |
|---|---|
| Python library | `pyproject.toml` supports Python 3.10+ and has no mandatory runtime packages. Its optional SDK, security, HTTP and test dependencies retain their supported version ranges. |
| Server deployment | `requirements/deployment-requirements.txt` locks the full graph of the HTTP, Azure and S3 extras for CPython 3.13. MinIO uses the same boto3 dependency as S3. |
| Local build backend | `requirements/build-requirements.txt` pins pip and setuptools for Docker and CI. The library still declares its supported backend range in `pyproject.toml`. |
| Browser smoke test | `requirements/browser-requirements.txt` pins Playwright and its transitive Python dependencies. Playwright selects the browser revision. The CI runner still supplies operating-system packages. |
| JavaScript modules | The modules use browser and Node built-ins. There is no npm package dependency graph or npm installation step. |

The deployment graph includes FastAPI and its Starlette, AnyIO and Pydantic
dependencies, Uvicorn, PyJWT with cryptography, Azure Storage Blob and Azure Core,
and boto3 with botocore and s3transfer. The lock lists all resolved versions and
SHA-256 hashes, including platform-specific wheels for the supported container
targets. It is not the constraints file for the Python 3.10 library test job.
Library CI resolves the declared ranges on both Python 3.10 and 3.13.

## Refreshing the locks

Use uv 0.13.12, CPython 3.13.18 for deployment and browser, and 3.10.22 for build tooling. Run
these commands from the repository root. Add `--upgrade` for a planned refresh
or `--upgrade-package PACKAGE` for a targeted update. Update the Python version
in the commands when intentionally moving the Docker base to a new patch.

```sh
uv pip compile --index-url https://pypi.org/simple --python-version 3.13.18 \
  --universal --only-binary=:all: --generate-hashes --no-header \
  --extra http --extra azure --extra s3 pyproject.toml \
  -o requirements/deployment-requirements.txt
uv pip compile --index-url https://pypi.org/simple --python-version 3.10.22 \
  --universal --only-binary=:all: --generate-hashes --no-header \
  requirements/build-requirements.in -o requirements/build-requirements.txt
uv pip compile --index-url https://pypi.org/simple --python-version 3.13.18 \
  --universal --only-binary=:all: --generate-hashes --no-header \
  requirements/browser-requirements.in -o requirements/browser-requirements.txt
```

Review the version and hash changes together. Check wheel availability and
hashes for Linux amd64 and arm64. Run the tests on both supported CI versions,
and run the image build and audit again. Apply the same review to Dependabot
pull requests. Dependabot proposes updates for pip, the Docker base, and Actions.
The repository configuration does not enable automatic merging or publishing.

## Container and CI

The Dockerfile pins the official Python Linux image's multi-platform index.
Do not replace it with a single-platform manifest digest. Verify an update
against the registry and inspect the amd64 and arm64 entries, for example with
`docker buildx imagetools inspect python:3.13-slim`. Verify Azurite pins the
same way against Microsoft Container Registry. Actions use full commit SHAs
resolved from official release tags. Update the SHA and its version comment
together. Review the dated Debian security archive and exact package pins
when changing the base or refreshing its OS fixes. Remove an explicit upgrade
once a new base already contains that fix or a later version.

Docker installs checked wheels before building the local project with the
pinned backend and no index, build isolation or dependency resolution for the
local build step. It removes setuptools, pip and the bundled pip bootstrap wheel from the
runtime filesystem after the installation and dependency check.
The context allowlist admits explicit source files and
required build inputs. If a Python module or required package-data file is
added, update the allowlist. Runtime uses UID and GID 10001, with application
files owned by root. The image does not need build-time credentials.
Pinning fixes dependency and base-image inputs for a selected platform.
Runner images, OS updates, source timestamps and build metadata can still
affect the final bytes.

GitHub Actions has read-only contents permission and checkout does not persist
its credentials. Azurite uses a generated and masked test key, with the emulator
port bound to loopback. Diagnostics report container state without dumping logs.

## Vulnerability review

Run pip-audit from a separate tools environment. Audit the exact lock entries
instead of resolving another set of versions. Repeat the command for each lock,
and audit the packages actually installed in the library test environments.

```sh
pip-audit --strict --vulnerability-service pypi --no-deps --disable-pip   -r requirements/deployment-requirements.txt
```

### Review on 2026-12-03

[pip-audit](https://github.com/pypa/pip-audit) 2.10.1 queried the
[PyPI advisory service](https://docs.pypi.org/api/json/). The 31 deployment
packages, two build tools and two browser packages in the final locks had no
known matches. The newly created Python 3.10 environment initially bundled
pip 23.0.1 and setuptools 79.0.1. The affected tools were replaced by pip
26.3 and setuptools 84.2.1 using the hash-checked build lock. Library runtime
requirements and version ranges are unchanged.

- pip 23.0.1 matched CVE-2023-5752, CVE-2025-8869, CVE-2026-1703,
  CVE-2026-3219, CVE-2026-6357, CVE-2026-8643 and CVE-2026-13346.
  [PyPA advisory database](https://github.com/pypa/advisory-database/tree/main/vulns/pip)
- setuptools 79.0.1 matched CVE-2026-59890 and GHSA-xmj3-9gf7-h52w.
  [CVE-2026-59890](https://www.cve.org/CVERecord?id=CVE-2026-59890) ·
  [GHSA-xmj3-9gf7-h52w](https://github.com/advisories/GHSA-xmj3-9gf7-h52w)

[Trivy](https://trivy.dev/) 0.77.0 scanned the pinned Debian 13 base on Linux
amd64 and arm64. Each scan reported 232 package/advisory entries covering 103
unique CVEs, with 54 high-severity entries and no critical entries. Trivy
reported fixed versions for two CVEs. The Dockerfile explicitly applies the
Debian fixes from the dated, signed security archive on both architectures.

| Advisory | Pinned Debian updates |
|---|---|
| [CVE-2026-124851](https://security-tracker.debian.org/tracker/CVE-2026-124851) | `libzstd1=1.5.7+dfsg-1+deb13u1` |
| [CVE-2026-135901](https://security-tracker.debian.org/tracker/CVE-2026-135901) | `login.defs=1:4.17.4-2+deb13u1` and `passwd=1:4.17.4-2+deb13u1` |

The other base-image entries did not have fixed versions reported for this
release in the scan, including the deferred OpenSSL issues
[CVE-2026-107494](https://security-tracker.debian.org/tracker/CVE-2026-107494)
and [CVE-2026-124709](https://security-tracker.debian.org/tracker/CVE-2026-124709).
See the finished-image assessment below for separate runtime evidence. The Debian archive indexes were
checked for both architectures. Docker was still unavailable locally during
final review. The Docker CI job builds the release candidate, checks UID and
GID 10001 and the HTTP factory and storage SDK imports, then scans the finished
image for OS and Python package advisories with a checksum-pinned Trivy binary.
The CI job reports findings for manual triage.

The Azurite 3.35.0 candidate used end-of-support Alpine 3.21 and had 103 OS
package/advisory matches, including two critical entries. The CI pin uses
Azurite 3.38.0 on Alpine 3.23. Its Linux amd64 scan reported 28 OS matches
(seven high and zero critical) and two Node-package matches (CVE-2026-128080, CVE-2026-41907).
Known OS findings in that official CI-only image include
[CVE-2026-140044](https://www.cve.org/CVERecord?id=CVE-2026-140044),
[CVE-2026-107494](https://www.cve.org/CVERecord?id=CVE-2026-107494) and
[CVE-2026-124709](https://www.cve.org/CVERecord?id=CVE-2026-124709).
The job uses the published emulator image unchanged and binds it to loopback.
The emulator is separate from the server image.

The [GitHub Advisory Database](https://docs.github.com/rest/security-advisories/global-advisories)
returned no matches for the three exact Action versions. The audit JSON supplied
with the review records the package versions, advisory IDs and scanner scopes.

A clean advisory result is limited to the packages, versions and advisory data
available at scan time. It does not cover every vulnerability, container OS
package, application behavior or pipeline setting.

## Finished image assessment for beta.2

On 2026-12-03, the [diagnostic CI run](https://github.com/zeropatience-dev/polyglotblobkit/actions/runs/47180414289)
reproduced three setuptools 70.3.0 findings in the image and in its exported
filesystem. Python found no importable setuptools module or installed
distribution metadata. The pip vendor manifest and CycloneDX SBOM identified
setuptools 70.3.0 as the source of the bundled `pkg_resources` code. The bundled
`ensurepip` wheel also contained that vendored code. This explains the package
matches without assuming that all advisory-affected modules were shipped or
reachable. [CVE-2025-47273](https://github.com/pypa/setuptools/security/advisories/GHSA-5rjg-fvgr-3xxf)
· [CVE-2026-59890](https://github.com/pypa/setuptools/security/advisories/GHSA-h35f-9h28-mq5c)
· [GHSA-xmj3-9gf7-h52w](https://github.com/advisories/GHSA-xmj3-9gf7-h52w)

The Docker build removes both pip and its bootstrap wheel from the runtime
filesystem after checking installed dependencies. In the
[rebuilt Linux amd64 image](https://github.com/zeropatience-dev/polyglotblobkit/actions/runs/47181330139),
CI verified UID/GID 10001, server and storage imports, and the absence of
importable pip and setuptools, setuptools metadata, vendored
`pkg_resources`, and bundled installer wheels in the exported filesystem.
Trivy 0.77.0 reported zero Python findings in both scans, without suppressions.

Both scans reported **229 Debian matches, 53 high and zero critical**.
The high matches cover **13 CVEs across seven source packages**. On the review
date, the Debian tracker marked all 13 open for Trixie, with some fixes
deferred or scheduled for a point update. Comparing the 21 affected amd64
binary packages against the `trixie`, `trixie-updates` and `trixie-security`
indexes found no newer indexed version. The pinned fixes for CVE-2026-124851
and CVE-2026-135901 were installed and both advisories were absent from the
scan. [Debian Security Tracker](https://security-tracker.debian.org/tracker/)
· [Debian archive](https://deb.debian.org/debian/dists/trixie/)
· [Debian security archive](https://security.debian.org/debian-security/dists/trixie-security/)

| Source package | High matches | Affected binaries | Open advisories | Runtime context |
|---|---:|---|---|---|
| `acl` | 1 | `libacl1` | [CVE-2026-54369](https://security-tracker.debian.org/tracker/CVE-2026-54369) | The shared ACL library remains present. |
| `ncurses` | 4 | `libncursesw6`, `libtinfo6`, `ncurses-base`, `ncurses-bin` | [CVE-2025-69720](https://security-tracker.debian.org/tracker/CVE-2025-69720) | Terminal libraries and utilities remain present. The service runs without an interactive terminal. |
| `openssl` | 6 | `libssl3t64`, `openssl`, `openssl-provider-legacy` | [CVE-2026-107494](https://security-tracker.debian.org/tracker/CVE-2026-107494), [CVE-2026-124709](https://security-tracker.debian.org/tracker/CVE-2026-124709) | Python links its TLS module to OpenSSL and the storage SDKs use HTTPS. The QUIC advisory needs separate reachability analysis. |
| `perl` | 1 | `perl-base` | [CVE-2026-9538](https://security-tracker.debian.org/tracker/CVE-2026-9538) | The base runtime includes Perl. The application does not invoke it directly. |
| `sqlite3` | 3 | `libsqlite3-0` | [CVE-2026-119373](https://security-tracker.debian.org/tracker/CVE-2026-119373), [CVE-2026-119374](https://security-tracker.debian.org/tracker/CVE-2026-119374), [CVE-2026-119379](https://security-tracker.debian.org/tracker/CVE-2026-119379) | Python exposes SQLite through its standard library. The server does not require a SQLite backend. |
| `systemd` | 2 | `libsystemd0`, `libudev1` | [CVE-2026-16742](https://security-tracker.debian.org/tracker/CVE-2026-16742) | Shared libraries are present. Uvicorn is the service process. |
| `util-linux` | 36 | `bsdutils`, `libblkid1`, `liblastlog2-2`, `libmount1`, `libsmartcols1`, `libuuid1`, `login`, `mount`, `util-linux` | [CVE-2026-76642](https://security-tracker.debian.org/tracker/CVE-2026-76642), [CVE-2026-78408](https://security-tracker.debian.org/tracker/CVE-2026-78408), [CVE-2026-78409](https://security-tracker.debian.org/tracker/CVE-2026-78409), [CVE-2026-78410](https://security-tracker.debian.org/tracker/CVE-2026-78410) | Base utilities and shared libraries remain present. The upload and download paths do not directly invoke mount or namespace utilities. |

Package presence and direct usage only describe part of the exposure. The
review did not establish exploitability for the individual Debian findings.
The finished-image evidence applies to Linux amd64. A finished arm64 build and
scan and live cloud validation remain open.

An experimental beta is acceptable for isolated, non-root evaluation with
synthetic data if the maintainer accepts the documented Debian findings.
Defer public-facing or confidential-data production deployments pending
further validation and review of Debian updates and runtime exposure.
