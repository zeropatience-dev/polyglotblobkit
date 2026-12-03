"""Storage-independent upload size validation (decimal megabytes)."""
from contextlib import contextmanager
from tempfile import SpooledTemporaryFile

BYTES_PER_MB = 1_000_000
DEFAULT_MAX_UPLOAD_MB = 50
_CHUNK_SIZE = 64 * 1024
_SPOOL_THRESHOLD = 1024 * 1024


class UploadTooLargeError(ValueError):
    """Map to HTTP 413 in a web application, if appropriate."""
    code = "UPLOAD_TOO_LARGE"

    def __init__(self, limit_bytes: int):
        self.limit_bytes = limit_bytes
        super().__init__(f'Upload exceeds the {limit_bytes}-byte limit')


# Only active, internally sealed spools are registered. No caller-supplied
# flags, size attributes or stream methods establish provenance.
_SEALED_UPLOADS = {}


class _UploadReader:
    """Read-only, seekable view. The staging context owns the underlying file."""

    __slots__ = ()

    @property
    def closed(self):
        return self not in _SEALED_UPLOADS

    def __active_file(self):
        registered = _SEALED_UPLOADS.get(self)
        if registered is None:
            raise ValueError('Upload spool is not active')
        return registered[0]

    def read(self, size=-1):
        return self.__active_file().read(size)

    def seek(self, offset, whence=0):
        return self.__active_file().seek(offset, whence)

    def tell(self):
        return self.__active_file().tell()

    def seekable(self):
        return not self.closed

    def readable(self):
        return not self.closed


@contextmanager
def _upload_spool():
    """Own a spool and expose append and seal operations to trusted producers."""
    with SpooledTemporaryFile(max_size=_SPOOL_THRESHOLD, mode='w+b') as staged:
        reader = None

        def append(chunk):
            if reader is not None:
                raise RuntimeError('Upload spool is already sealed')
            staged.write(chunk)

        def seal():
            nonlocal reader
            if reader is not None:
                raise RuntimeError('Upload spool is already sealed')
            size = staged.tell()
            staged.seek(0)
            reader = _UploadReader()
            _SEALED_UPLOADS[reader] = staged, size
            return reader

        try:
            yield append, seal
        finally:
            if reader is not None:
                del _SEALED_UPLOADS[reader]


class UploadSizeLimiter:
    def __init__(self, max_upload_mb: int = DEFAULT_MAX_UPLOAD_MB):
        if type(max_upload_mb) is not int or max_upload_mb < 1:
            raise ValueError('max_upload_mb must be a positive integer')
        self.max_bytes = max_upload_mb * BYTES_PER_MB

    @contextmanager
    def checked(self, data):
        """Yield verified bytes or a temporary stream; never close caller's stream.

        Read from the current position. Stage streams locally before any remote
        write. Spill to disk above 1 MiB, and read at most limit + 1 bytes from
        compliant binary streams. Temporary storage is released on all exits.
        """
        with self._checked(data) as payload:
            yield payload

    @contextmanager
    def _checked(self, data, *, share=False):
        if type(data) is _UploadReader:
            registered = _SEALED_UPLOADS.get(data)
            if registered is None:
                raise ValueError('Upload spool is not active')
            _, size = registered
            if data.tell() == 0:
                if size > self.max_bytes:
                    raise UploadTooLargeError(self.max_bytes)
                yield data
                return
        with self._copy_checked(data, share=share) as payload:
            yield payload

    @contextmanager
    def _copy_checked(self, data, *, share=False):
        if isinstance(data, (bytes, bytearray, memoryview)):
            size = data.nbytes if isinstance(data, memoryview) else len(data)
            if size > self.max_bytes:
                raise UploadTooLargeError(self.max_bytes)
            snapshot = bytes(data)
            if len(snapshot) > self.max_bytes:
                raise UploadTooLargeError(self.max_bytes)
            yield snapshot
            return
        if not callable(getattr(data, 'read', None)):
            raise TypeError('Expected bytes or a binary stream')
        if share:
            with _upload_spool() as (append, seal):
                self._copy_stream(data, append)
                yield seal()
        else:
            with SpooledTemporaryFile(max_size=_SPOOL_THRESHOLD, mode='w+b') as staged:
                self._copy_stream(data, staged.write)
                staged.seek(0)
                yield staged

    def _copy_stream(self, data, append):
        total = 0
        while True:
            requested = min(_CHUNK_SIZE, self.max_bytes - total + 1)
            chunk = data.read(requested)
            if not isinstance(chunk, bytes):
                raise TypeError('Stream read() must return bytes')
            if not chunk:
                break
            total += len(chunk)
            if total > self.max_bytes:
                raise UploadTooLargeError(self.max_bytes)
            if len(chunk) > requested:
                raise ValueError('Stream returned more bytes than requested')
            append(chunk)
