# Compatibility and verification matrix

The table describes the checkout prepared for the unpublished beta.2 draft.
It separates what each test exercises from the environments it cannot verify.
For exact hosted CI results, inspect the run for the commit being evaluated.

| Area | Local verification | Remaining gaps |
| --- | --- | --- |
| Python | Python 3.10 and 3.13 unit, ASGI and SDK contract suites, including UTF-8 mode off | Other interpreters and application environments |
| JavaScript and demo | Node tests; Chromium desktop and narrow mobile-viewport checks, including keyboard focus and Arabic RTL | Firefox, Safari, physical mobile devices and independent accessibility review |
| Filenames | Exact UTF-8 metadata round trips including extensions, combining marks, bidi policy and emoji | Downstream client/filesystem rules, confusable characters and other Unicode spoofing |
| Azure | Mocked SDK calls and a local Azurite emulator | Live Azure account, RBAC and network policy |
| S3 and MinIO | In-memory providers and boto3 SDK contract tests | Live AWS S3 and real MinIO endpoint tests, including deployment policy and versioning |
| HTTP | In-process ASGI tests for authorization, streaming, timeout, cancellation and errors | Proxy, network failure and real provider response behavior |
| Docker and supply chain | Locked wheels verified for Linux amd64 and arm64; pinned base OS and emulator scanned | Local final-image build/runtime verification and remaining container findings |
| Security | JWT signature tests, simulated tenant isolation and redacted errors | Independent audit, key rotation/revocation, verified isolation in real providers |
| Resources | One application spool for built-in HTTP uploads, per-process limits, bounded body reception | Distributed quotas, provider timeout configuration, production benchmarks |
| Languages | Eight complete catalogs checked for shared keys and generated browser output | Professional translation review |

Simulation uses in-process fakes or SDK stubs. Azurite serves requests across a
local HTTP connection and approximates parts of the Azure API. Neither
establishes live cloud behavior, production reliability or performance.

Downloads preserve the original name and extension through metadata while
serving content as `application/octet-stream`. There is no malware scanning,
automatic cloud migration or dynamic tenant administration. Use isolated
environments and synthetic files. See [security policy](../SECURITY.md),
[contribution checks](../CONTRIBUTING.md), and the [dependency and container
audit](supply-chain.md#review-on-2026-12-03).
