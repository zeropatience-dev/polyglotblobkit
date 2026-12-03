# HTTP gateway integration (experimental)

This is the current integration guide for the beta checkout.
The notes below record where the original HTTP preview came from.

The integration branch starts from the 0.7 storage preview and retains its history.
The source of the earlier 0.5 REST prototype was unavailable; the HTTP module is a
new implementation, not a verified merge or backward-compatible API replacement.
The existing library and browser imports remain independent. Install the optional
HTTP module with `pip install '.[http,test]'` (add `azure` or `s3` for live providers).

## HTTP contract

`polyglotblobkit.http.api.create_app(gateway)` accepts a trusted, preconfigured
`TenantGateway`. No anonymous upload routes, user-supplied endpoints, policies,
credentials or grants. The API never issues tokens. All file operations require an
API-specific Bearer access token. TLS must be supplied by the deployment.

| Method | Path | Behavior |
|---|---|---|
| GET | `/health` | process liveness only |
| GET | `/v1/tenants/{tenant}/policy` | authorized browser policy |
| POST | `/v1/tenants/{tenant}/files` | raw binary upload, returns key and byte count |
| GET | `/v1/tenants/{tenant}/files/{key}` | streaming attachment |
| DELETE | `/v1/tenants/{tenant}/files/{key}` | authorized deletion (204) |

POST uses `Content-Type: application/octet-stream` and `X-PBK-Filename-B64`
with standard padded Base64 of the exact UTF-8 filename. The header avoids
putting filenames in URLs; it is not encryption. Do not log this header or the
Authorization header. No multipart or compressed request bodies are accepted.
Example (after configuring the server; use real TLS in deployment):

```python
import base64, os, httpx
filename = 'Rechnung_東京.pdf'
headers = {'Authorization': 'Bearer '+os.environ['PBK_ACCESS_TOKEN'],
           'Content-Type': 'application/octet-stream',
           'X-PBK-Filename-B64': base64.b64encode(filename.encode('utf-8')).decode('ascii')}
with open('local.pdf','rb') as f:
    r = httpx.post('https://YOUR-GATEWAY/v1/tenants/company-a/files', headers=headers, content=f)
r.raise_for_status()
key = r.json()['key']
```

Stable JSON error codes include 401 UNAUTHENTICATED, 403 ACCESS_DENIED,
408 UPLOAD_RECEIVE_TIMEOUT, 413 UPLOAD_TOO_LARGE (with limit_bytes),
429 RATE_LIMIT_EXCEEDED, 415 for
unsupported body/signature, and 503 OPERATION_FAILED for unexpected provider
errors (including missing objects in this preview). The caller should map
UPLOAD_RECEIVE_TIMEOUT to the locale catalog and use limit_bytes when formatting
UPLOAD_TOO_LARGE. No provider
error details are returned; after streaming headers are sent, a download failure
can only interrupt the response, not change the HTTP status. No idempotency key
or automatic retry; an ambiguous provider timeout can leave an orphan object.

### Optional Unicode filename policy

Set `filename_unicode_policy` to `"strict"` in the tenant JSON policy, or supply
the same option when constructing a built-in storage adapter directly. The
default, `"compatible"`, preserves the existing acceptance rules. Strict HTTP
uploads return 400 with `UNSAFE_UNICODE_FILENAME` for explicitly disallowed
formatting. The browser policy advertises strict mode when active. The web demo
can test it independently of the size check.

Both server and strict browser preflight reject paths, C0 and C1 controls,
invalid Unicode and filenames exceeding 1024 UTF-8 bytes. Strict mode also
rejects U+202A–U+202E (embeddings, overrides and their terminator) and
U+2066–U+2069 (isolates and their terminator). These controls can influence
the displayed order of spans, including the apparent extension. Ordinary RTL
letters and local directional marks ALM, LRM and RLM remain valid, as do
ZWJ, ZWNJ, variation selectors and other format characters outside the
two rejected ranges. See [Unicode UAX #9](https://www.unicode.org/reports/tr9/).

The policy applies when accepting new uploads. Accepted filenames are preserved
byte-for-byte in UTF-8 metadata. Downloads and legacy reads of objects with the
original-name metadata return the exact name, including any extension. HTTP attachment headers continue to percent-encode
UTF-8; clients decode those bytes and control the final display. The demo
isolates each name and shows potentially misleading display controls as visible
Unicode escapes in both modes. API error responses and audit logs do not echo
rejected names. Compatibility preflight in the demo still checks file size only.

This targeted policy does not detect all Unicode spoofing. Visually confusable
letters, mixed scripts, other invisible characters and downstream rendering
remain relevant when users interpret or approve filenames.

### Application staging and validation

| Upload path | Complete application spools before | Complete application spools now |
|---|---:|---:|
| HTTP to built-in Azure, S3 or MinIO with adapter limit enabled | 3 | 1 |
| Gateway stream to a built-in adapter with adapter limit enabled | 2 | 1 |
| Direct built-in adapter with a caller-provided stream and limit enabled | 1 | 1 |
| Direct or gateway upload from immutable bytes | 0 | 0 |

Counts are for successful uploads. Each spool starts in RAM and normally spills
above 1 MiB. An oversized stream is rejected before the over-limit chunk is
staged. Failed, timed-out, and interrupted uploads may leave a partially written
spool until cleanup. With a custom storage adapter, HTTP and the gateway can
still create separate spools, and the adapter can buffer further. The gateway
preserves the ordinary temporary binary stream for custom adapters and subclasses.
Azure's explicit trusted opt-out keeps its existing behavior: the adapter adds no
staging or size check when the limit is disabled. A tenant gateway still requires
its own size limit.

The HTTP handler enforces header and actual-byte checks and optional file
signatures before handing off to storage. The gateway verifies identity,
tenant permission and rate before receipt. It also checks the filename, its
tenant byte limit and the returned key. Built-in adapters still validate the
filename before encoding it in metadata, enforce their configured size
limit when enabled and use the same conditional writes. A borrower can only reuse an active
spool sealed by the staging context, and must apply its own byte limit to the
recorded size. That context owns the spool and closes it after all synchronous SDK
work returns, including on failure. A caller-provided stream is validated from
its current position and remains owned by the caller.

These counts exclude ASGI chunks, library and transport buffers, and upstream
proxy buffering. Azure's SDK can materialize a single PUT body in memory or buffer
individual blocks. The boto3/botocore path can read or buffer parts of the body
for transport and checksums, including for MinIO. The optimization does not
change those SDK behaviors. Provision temporary storage and memory for the active
uploads, SDK buffers, and overhead. The default HTTP upload concurrency limit
is four per process. Rate and concurrency limits are local to each worker.
Reverse proxies and hosting layers need independent request size, header size,
connection, timeout, disk and unauthenticated rate limits. Do not bypass the
gateway with unrestricted SAS or storage credentials.

### Upload receive deadline

The HTTP app allows 300 seconds by default to receive and stage the full request
body after admission to an upload slot. Five minutes allows a 50 MB upload at
roughly 1.33 Mbit/s before accounting for overhead. Choose a value appropriate
for the configured size limits and expected client bandwidth. Set
`upload_receive_timeout_seconds` in a custom app factory, or set
`PBK_UPLOAD_RECEIVE_TIMEOUT_SECONDS` in the bundled deployment factory.
The accepted range is greater than zero and at most 86400 seconds. The
deadline is total elapsed time and is not reset when a chunk arrives.

FastAPI does not bind or parse a body for this route. The handler rejects
multipart and starts consuming the raw ASGI stream after authorization and
header checks. An expired deadline returns 408 if the connection is still open.
Local staging is closed and the slot is released on exit. An in-progress spool
write may have to finish before cleanup. Signature checks and provider transfers
have separate lifecycles. The receive deadline cannot expire a provider write
or turn a successful storage operation into a 408.

The deadline starts at application admission. It does not cover connection
setup, request headers, or uploads buffered at a reverse proxy before forwarding.
Configure connection, header and body timeouts and size limits at the edge,
including a total body deadline where supported. Also configure ASGI server
connection limits and infrastructure resource quotas. A keep-alive timeout
governs idle connections between requests. Provider I/O timeouts and retries
depend on the SDK and deployment settings, and a stalled provider can still hold
an upload slot. A client disconnect cannot guarantee cancellation or rollback
once the provider write has started.

`check_signatures=True` is an optional small PDF/PNG/JPEG extension/signature
allowlist. It is off by default to avoid restricting existing supported formats.
It is not a parser, MIME verification or malware scan. Downloads are intentionally
`application/octet-stream` with `nosniff`. The attachment header preserves the
original name and extension. Inline preview and original MIME persistence are
outside the current scope. The HTTP API exposes no raw legacy key or path.

## Docker evaluation image

`docker build -t polyglotblobkit:local .` builds the optional HTTP image.
See [dependency and build maintenance](supply-chain.md) for the locked inputs and audit notes.
The default factory `polyglotblobkit.http.deploy:create_app` is a **single-tenant,
single-granted-identity example**, not a production deployment or dynamic tenant
admin API. A multi-tenant installation supplies its own trusted factory with distinct
storage and scoped credentials per tenant. Configure TLS, network isolation and
resource quotas before using it outside a test environment. Container process is
non-root, access logging disabled, one worker. Do not expose the service directly
to the Internet. No private key or cloud credential should be included in the image.

Required environment: `PBK_TENANT`, `PBK_ISSUER`, `PBK_AUDIENCE`, `PBK_SUBJECT`,
`PBK_PUBLIC_KEY_FILE` (mounted PEM public key), `PBK_CONFIG` (mounted JSON policy),
`PBK_PROVIDER` (`azure`, `s3` or `minio`), `PBK_RESOURCE_ID` (canonical physical
resource label), `PBK_PERMISSIONS` (comma-separated subset of upload,download,delete,policy).
For Azure set `AZURE_STORAGE_CONNECTION_STRING` and `PBK_CONTAINER` using secure
runtime secrets; for S3/MinIO set `PBK_BUCKET` and approved boto credential provider;
for MinIO also `PBK_S3_ENDPOINT`. Optional settings include
`PBK_REQUESTS_PER_MINUTE`, `PBK_CONCURRENT_UPLOADS` and
`PBK_UPLOAD_RECEIVE_TIMEOUT_SECONDS`.
The factory checks a configured RS256 public key, issuer, audience and token
time claims. Tokens come from the deployment issuer. The factory has no automatic
JWKS discovery, JWT key rotation or token revocation. Coordination across
processes and production identity lifecycle remain deployment responsibilities.

## Filename confidentiality and reversibility

| Surface | Filename exposure |
|---|---|
| HTTP upload | `X-PBK-Filename-B64` carries the original UTF-8 name for validation and optional signature checks. |
| Azure, S3 and MinIO | New object keys are UUIDs. The provider persists `original_filename_b64` as user-defined metadata and may return it to a caller with metadata access without returning the content. |
| HTTP upload response | Returns the UUID key and byte count. |
| Authorized download | The adapter reads the exact name, including the extension, from metadata. The API uses it for `Content-Disposition` and sends `Cache-Control: no-store`. The original name is unnecessary for streaming the bytes. |
| Audit and errors | Gateway audit records contain action, configured tenant, outcome and any stable error code. The HTTP boundary suppresses provider exception text. A failure during streaming still interrupts the response. |
| Web demo | Displays the local file name and runs preflight in the browser. The demo has no upload or persistence step. |

Base64 is a reversible encoding, not encryption. A caller with metadata access
can recover a stored name using
`base64.b64decode(metadata['original_filename_b64']).decode('utf-8')`.

TLS protects each configured transport leg in transit. A TLS-terminating proxy
and the server can still read the upload header. Server-side encryption protects
stored data within the provider's stated scope. Azure Storage encrypts metadata
at rest. Amazon S3 SSE-S3 covers object data and excludes object metadata.
MinIO protections depend on the deployment. Encryption at rest does not hide
readable metadata from an authorized provider request.
See [RFC 4648](https://www.rfc-editor.org/rfc/rfc4648.html#section-12),
[Azure Storage encryption](https://learn.microsoft.com/en-us/azure/storage/common/storage-service-encryption)
and [Amazon S3 SSE-S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingServerSideEncryption.html).

Avoid unnecessary personal information in filenames supplied to this workflow.
Restrict who can retrieve object metadata, and exclude filename headers from
proxy traces, SDK debug logs and other telemetry. Direct SDK callers receive
native provider exceptions and control how they log them. Local clients,
existing provider copies, previous logs, legacy object names and the file
content can also disclose identifying information. Preserve original-name
metadata during backup and copy when exact restoration is required.

Objects created with the short-lived omission marker `pbk_filename_omitted`
without an original name cannot recover that name from storage. Normal
downloads require the original-name metadata, and this change does not
rewrite or delete existing objects.

## Verification and remaining work

See the [compatibility matrix](compatibility.md) for what has been run and
which gaps remain. The HTTP suite exercises direct ASGI events and in-process
requests. The boto3 suite tests the SDK contract with a Stubber. The local
Azurite suite exercises an emulator, and the Chromium smoke test serves the
browser demo locally. Live Azure, AWS S3 and MinIO validation and an independent
security review remain open. The simulated parallel test is a regression test
for data integrity and does not establish production throughput.
