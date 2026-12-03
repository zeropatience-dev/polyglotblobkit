# PolyglotBlobKit v0.9.0-beta.2

**Experimental beta, prepared and unpublished.** Use synthetic files in an
isolated evaluation environment. The Python package and FastAPI metadata use
version `0.9.0b2`. The planned Git tag is `v0.9.0-beta.2`, pending release
approval and the checks below.

## New capabilities

- Configurable HTTP upload receive deadline. The default is 300 seconds after
  acquisition of an upload slot, covering body receipt and temporary staging.
  Signature inspection and provider transfers are outside that deadline.
- Optional strict Unicode filename policy for the explicit bidi format-control
  ranges. Compatibility remains the default. Accepted filenames, including
  extensions and exact Unicode spelling, are preserved. The built-in Azure, S3
  and MinIO adapters use random UUID object keys and recover the original names
  from exact UTF-8 bytes in Base64 metadata.

## Fixes and efficiency

- FastAPI uses the Python package version for its API metadata.
- Translation-catalog tests explicitly read UTF-8 and exercise different
  Python UTF-8 modes.
- Successful HTTP uploads through the built-in Azure, S3 and MinIO adapters
  use one complete application spool instead of three. Gateway and adapter
  byte limits still apply. The change reduces full staging copies. No
  throughput or cost improvement has been measured.

## Security and delivery

- Expanded Git ignore rules cover local environments, credentials, development
  artifacts and caches while keeping public examples and fixtures available.
- HTTP errors preserve stable response codes and suppress sensitive exception
  text before it reaches ASGI server logs. Unexpected errors return a neutral
  503 before response start. A failure during streaming interrupts the response
  with fixed error text. Audit events exclude original filenames.
- Local review exports and root Git bundles are ignored. The security policy
  documents private reporting and coordinated vulnerability disclosure.
- Deployment and build packages are locked with verified hashes. Docker
  uses a pinned multiarchitecture base, selected Debian security fixes,
  an allowlisted build context and a non-root runtime.
- GitHub Actions use verified commit SHAs, read-only contents access and
  temporary masked emulator credentials. Dependabot proposes updates for
  Python, Docker and Actions.

## Documentation and coverage

- Updated setup, integration, Unicode, filename privacy and supply-chain
  guidance, with previous milestone reports marked as historical.
- Removed the separate stale version label from the no-upload browser demo.
  Clarified filename checks and the keyboard-accessible file picker.
- Added regression coverage across these changes for ASGI and storage,
  cleanup, Unicode parity, error handling and browser interactions. The Python
  source distribution includes the JSON example and fixtures its tests need.

## Known limitations

- Use isolated test environments with synthetic files. An independent
  security review and live Azure, AWS S3 and MinIO validation remain open.
  Emulator, SDK-contract and simulated tests cover different subsets of
  behavior. See [verification](compatibility.md).
- The bundled JWT verifier has no automatic key rotation or revocation.
  Tenant rate limits and upload capacity are per process.
- The receive deadline begins only after admission to the handler. Reverse
  proxy, ASGI and provider timeouts and resource limits need separate
  configuration.
- Base64 is reversible metadata, and the strict Unicode policy covers only
  specific formatting controls. Original filenames remain retrievable by
  authorized metadata readers.
- CI built and scanned the finished Linux amd64 image and verified non-root
  execution and imports. The image and exported filesystem scans reported no
  Python advisory matches. Debian still had 53 high-severity matches covering
  13 open CVEs. The finished arm64 image has yet to be verified. See the
  [finished image assessment](supply-chain.md#finished-image-assessment-for-beta2).
  Limit beta use to isolated evaluation with synthetic data. Defer production
  use with confidential data pending further validation and security review.
