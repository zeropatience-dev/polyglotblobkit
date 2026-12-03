# PolyglotBlobKit

PolyglotBlobKit is an independent, MIT-licensed toolkit for preserving
international filenames in object storage and validating uploads. It is an
**experimental beta** for synthetic data in isolated test environments.
Microsoft, Amazon and MinIO do not maintain this project.

Applications often use the same string for a storage key, a URL component and a
display filename. These contexts have different escaping, path and normalization
rules. PolyglotBlobKit assigns each new object a random UUIDv4 key, represented as
32 lowercase hexadecimal characters without a suffix. The original filename,
including its extension, is stored separately as Base64 of its exact UTF-8 bytes.
A download uses that metadata to recover the name. The library preserves
combining marks, emoji sequences and distinct Unicode normalization forms as
provided. It performs no normalization, transliteration or renaming.

## Quickstart without a cloud account

From a source checkout, use Python 3.10 or later and create a virtual environment.

```sh
python -m venv .venv
```

Activate it with `.venv\Scripts\Activate.ps1` in Windows PowerShell or
`source .venv/bin/activate` in a POSIX shell. Then install the local package.

```sh
python -m pip install .
```

The Python core has no runtime package dependencies. The legacy
`blob_filename_fix` import remains available. Remove an older, separately
installed `universal-blob-filename-fix` distribution before using the same
environment to avoid overlapping files.

```python
from polyglotblobkit import decode_filename, encode_filename, new_key

name = 'Example_合同_👩‍💻.pdf'
key = new_key()
metadata_value = encode_filename(name)
assert decode_filename(metadata_value) == name
```

To try the browser demo, serve just the `web` directory and open
`http://127.0.0.1:8000/`.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory web
```

Choose files with the picker or drop synthetic files onto the page. Select one
of eight interface languages, adjust the size limit or enable strict filename
checks. Files are inspected locally in the browser. The demo sends no uploads
and has no tracking. The demo defaults to 5 MB and the Python library to 50 MB.
Both use decimal megabytes and accept an exact boundary value.

## Storage adapters and shared configuration

| Provider | Install from the checkout | Adapter |
| --- | --- | --- |
| Azure Blob Storage | `python -m pip install '.[azure]'` | `AzureFilenameStorage` |
| Amazon S3 | `python -m pip install '.[s3]'` | `S3FilenameStorage` |
| MinIO | `python -m pip install '.[minio]'` | `MinioFilenameStorage` with a trusted boto3 endpoint |

New writes are conditional. S3 and MinIO require conditional single PUT support.
The adapters support explicit legacy reads. Automatic renaming, migration and
legacy writes are outside their scope. The integrating application authorizes
direct adapter calls and tracks object ownership. See the [integration quickstart](docs/quickstart.md)
for provider examples.

Use [config.example.json](config.example.json) as a server-owned policy starting
point. `Config.load()` reads UTF-8 JSON. `Config.browser_policy()` exports the
UI settings for a browser preflight. Browser settings do not override the
server. A direct adapter can use `from_config(...)` to apply the policy.
Use `UploadSizeLimiter.checked()` for standalone Python stream validation
or `validateConfiguredFiles()` from `web/config.mjs` for browser preflight.

`filename_unicode_policy` defaults to `"compatible"`. Set it to `"strict"`
to reject explicit bidi embeddings, overrides and isolates in new upload names
(U+202A–U+202E and U+2066–U+2069). Ordinary RTL text, combining marks, emoji
joiners and language-specific join controls remain valid. Both modes apply the
existing path, C0/C1 control and 1024-byte UTF-8 checks on the server. Strict
mode does not cover every form of Unicode spoofing, including lookalike letters.

## Experimental HTTP gateway

Install `.[http]` and the selected provider extra for a source-based evaluation.
The [gateway guide](docs/integration-preview.md) describes the Bearer JWT,
required deployment settings and raw binary upload contract. The bundled
factory checks RS256 signatures with a configured public key and verifies
issuer, audience and time claims. It does not rotate keys automatically or
provide a token revocation service. Configure distinct storage resources and
scoped credentials for each tenant. Grants apply to a tenant, so an authorized
reader can read any known object key in that tenant.

The upload receive deadline defaults to 300 seconds. Set
`PBK_UPLOAD_RECEIVE_TIMEOUT_SECONDS` in the bundled factory or pass
`upload_receive_timeout_seconds` to a custom app factory. It covers receipt
and staging after an upload slot is acquired. Reverse proxy, connection,
infrastructure and provider transfer timeouts are separate. Upload concurrency
and request rate limits are per process.

An HTTP upload to a built-in adapter uses one complete application spool.
It normally spills to disk above 1 MiB. The gateway and adapter still apply
their own size checks. SDK, ASGI and proxy buffering is separate. This reduction
in copies has no measured throughput or cost result.

Docker uses the [fixed deployment dependencies and build inputs](docs/supply-chain.md).
The container image is an evaluation deployment. Keep it off the public Internet
and use synthetic fixtures.

## Filename privacy and verification

`original_filename_b64` is reversible metadata. **Base64 is not encryption.**
Anyone with metadata read access can decode the original name. Restrict access,
omit unnecessary personal information from filenames and keep filename headers
out of logs and traces. Preserve the metadata and ownership references when
copying or backing up objects. A recovered filename remains untrusted as a
filesystem path. Downloads preserve the name and extension and use
`application/octet-stream` rather than the original MIME type. See
[filename confidentiality](docs/integration-preview.md#filename-confidentiality-and-reversibility).

The [compatibility matrix](docs/compatibility.md) separates local tests, SDK
contracts, emulator tests and live-provider gaps. Live Azure, AWS S3 and MinIO
validation, independent security review and production benchmarks remain open.
The [supply-chain review](docs/supply-chain.md#review-on-2026-12-03) records
open container findings. See the [v0.9.0-beta.2 release notes](docs/release-0.9.0-beta.2.md)
for this unpublished release candidate. The Python package and API metadata
use version `0.9.0b2`.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md),
[CHANGELOG.md](CHANGELOG.md) and [PHILOSOPHY.md](PHILOSOPHY.md). Use private
reporting for vulnerabilities and synthetic data for public reproductions.
See [MIT](LICENSE) for redistribution terms.
