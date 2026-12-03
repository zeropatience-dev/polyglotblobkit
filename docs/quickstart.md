# Integration quickstart (beta candidate)

Start with the no-cloud Python and browser demos in [README](../README.md).
Choose only the components you need. Use synthetic data and dedicated resources.

## Azure adapter

```sh
python -m pip install '.[azure]'
```

Create a private test container first and set `PBK_CONTAINER` to its name. Set
`AZURE_STORAGE_CONNECTION_STRING` locally using the emulator or dedicated
test credentials. Keep that value out of Git and logs.

```python
import os
from azure.storage.blob import ContainerClient
from polyglotblobkit.azure import AzureFilenameStorage

filename = 'Example_合同_😀.pdf'
with ContainerClient.from_connection_string(
    os.environ['AZURE_STORAGE_CONNECTION_STRING'], os.environ['PBK_CONTAINER']
) as container:
    storage = AzureFilenameStorage(container, max_upload_mb=5)
    key = storage.upload(filename, b'synthetic data')
    try:
        name, stream = storage.download(key)
        assert name == filename
        assert stream.readall() == b'synthetic data'
    finally:
        storage.delete(key)
```

The integrating application must authorize the caller and persist the key and
ownership information. Explicit legacy reads use the exact SDK blob name rather
than a URL (`storage.download_legacy(name)`). No legacy write/delete migration.
Provider retention or versioning may prevent physical deletion.

For the Azurite suite, start the emulator as described in the
[Microsoft guide](https://learn.microsoft.com/en-us/azure/storage/blobs/use-azurite-to-run-automated-tests),
configure its local connection string, then run:

```sh
python -m unittest discover -s integration -p test_azurite.py -v
```

## S3 / MinIO (optional previews)

Install `python -m pip install '.[s3]'` for AWS S3 or
`python -m pip install '.[minio]'` for MinIO. Configure SDK credentials
for a dedicated test bucket. Set `PBK_BUCKET` and, for MinIO, set
`PBK_S3_ENDPOINT` to a trusted HTTPS endpoint. Both adapters require conditional
single PUT support. The following example uses path-style addressing for MinIO.

```python
import os

import boto3
from botocore.config import Config as SDKConfig
from polyglotblobkit import Config
from polyglotblobkit.storage import MinioFilenameStorage, S3FilenameStorage, open_download

endpoint = os.environ.get('PBK_S3_ENDPOINT')
adapter = MinioFilenameStorage if endpoint else S3FilenameStorage
settings = {'endpoint_url': endpoint, 'config': SDKConfig(s3={'addressing_style': 'path'})} if endpoint else {}
client = boto3.client('s3', **settings)
try:
    policy = Config(max_upload_mb=5, filename_unicode_policy='strict')
    storage = adapter.from_config(client, os.environ['PBK_BUCKET'], policy)
    filename = 'Example_문서_é.pdf'
    key = storage.upload(filename, b'synthetic data')
    try:
        with open_download(storage, key) as (name, chunks):
            assert name == filename
            assert b''.join(chunks) == b'synthetic data'
    finally:
        storage.delete(key)
finally:
    client.close()
```

The example reads back only a tiny synthetic file. Stream chunks to their
destination for larger objects. To run the opted-in live suite, set
`PBK_TEST_S3_BUCKET` to a dedicated test bucket and optionally set
`PBK_TEST_S3_ENDPOINT` for MinIO. Then run:

```sh
python -m unittest discover -s integration -p test_s3.py -v
```

Without the test bucket the suite skips. Do not run it against production data.
Cloud calls, retained object versions and network transfers may incur costs.

## Optional HTTP gateway

For source-based evaluation, install
`python -m pip install '.[http,azure]'` or substitute the S3 or MinIO extra.
See the [HTTP gateway guide](integration-preview.md) for endpoints, trusted
identity and storage configuration, and the optional Docker build. Docker
uses the [hash-locked deployment packages](supply-chain.md). The standalone
library and browser module do not require this service. The example factory is
single-tenant and single-grant; multi-tenant deployments need trusted bindings,
properly scoped credentials and independent isolation controls. Do not expose
this experimental gateway to the public Internet.
