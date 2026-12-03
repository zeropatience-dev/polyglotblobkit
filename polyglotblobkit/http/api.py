"""Opt-in REST gateway. Authentication and policy precede body consumption."""
from contextlib import contextmanager
from threading import BoundedSemaphore
import logging

from fastapi import FastAPI, Request
from starlette.responses import JSONResponse, StreamingResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from anyio import CancelScope, create_task_group, current_time, get_cancelled_exc_class

from blob_filename_fix import UnicodeFilenameError
from blob_filename_fix.limits import _upload_spool

from polyglotblobkit import (
    UploadTooLargeError, __version__, content_disposition, decode_filename, validate_key,
)
from polyglotblobkit.security import TenantGateway, SecurityError, AuthenticationError

_LOG = logging.getLogger(__name__)
DEFAULT_UPLOAD_RECEIVE_TIMEOUT_SECONDS = 300

class RequestRejected(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def bearer(request):
    value = request.headers.get('authorization', '')
    scheme, sep, token = value.partition(' ')
    if not sep or scheme.lower() != 'bearer' or not token or len(token) > 16384 or any(c.isspace() for c in token):
        raise AuthenticationError('Invalid access token')
    return token


def error_response(status, code, **extra):
    headers = {'Cache-Control': 'no-store'}
    if status == 401:
        headers['WWW-Authenticate'] = 'Bearer'
    return JSONResponse({'code': code, **extra}, status_code=status, headers=headers)


class _DownloadStreamingFailed(RuntimeError):
    def __init__(self):
        super().__init__('Download streaming failed')


class _RedactUnhandledHTTPErrors:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return

        response_started = False

        async def track_response(message):
            nonlocal response_started
            if message['type'] == 'http.response.start':
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, track_response)
        except Exception as exc:
            # Starlette's general error handler re-raises after sending a response.
            # Handle errors here, before they can reach the ASGI server.
            _LOG.warning('HTTP operation failed; exception type=%s; response_started=%s',
                         type(exc).__name__, response_started)
            if response_started:
                # The server has to stop the response without logging the original error.
                if isinstance(exc, _DownloadStreamingFailed):
                    raise
                raise RuntimeError('HTTP response interrupted') from None
            await error_response(503, 'OPERATION_FAILED')(scope, receive, send)


@contextmanager
def _redact_storage_errors():
    try:
        yield
    except (SecurityError, UploadTooLargeError, UnicodeFilenameError, RequestRejected):
        raise
    except Exception as exc:
        # A handled HTTP error keeps the original provider exception out of ASGI logs.
        _LOG.warning('HTTP storage operation failed; exception type=%s', type(exc).__name__)
        raise RequestRejected(503, 'OPERATION_FAILED') from None


def signature_matches(filename, head):
    """Optional shallow signature check for a small allowlist; not malware detection."""
    ext = filename.rpartition('.')[2].lower() if '.' in filename else ''
    signatures = {'pdf': (b'%PDF-',), 'png': (b'\x89PNG\r\n\x1a\n',),
                  'jpg': (b'\xff\xd8\xff',), 'jpeg': (b'\xff\xd8\xff',)}
    return ext in signatures and head.startswith(signatures[ext])


class ManagedDownload(StreamingResponse):
    def __init__(self, body, filename):
        self._body = body
        try:
            headers = {'Content-Disposition': content_disposition(filename),
                       'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store'}
            if callable(getattr(body, 'chunks', None)):
                chunks = body.chunks()
            elif callable(getattr(body, 'iter_chunks', None)):
                chunks = body.iter_chunks(chunk_size=64 * 1024)
            elif isinstance(body, bytes):
                chunks = iter((body,))
            else:
                raise TypeError('Unsupported download body')
            super().__init__(chunks, media_type='application/octet-stream', headers=headers)
        except BaseException:
            self._close()
            raise

    def _close(self):
        close = getattr(self._body, 'close', None)
        if callable(close):
            close()

    async def __call__(self, scope, receive, send):
        try:
            try:
                await super().__call__(scope, receive, send)
            finally:
                with CancelScope(shield=True):
                    await run_in_threadpool(self._close)
        except Exception:
            # Headers may already be sent. Interrupt the response with a safe error.
            raise _DownloadStreamingFailed() from None


def create_app(gateway: TenantGateway, *, max_concurrent_uploads=4, check_signatures=False,
               upload_receive_timeout_seconds=DEFAULT_UPLOAD_RECEIVE_TIMEOUT_SECONDS):
    if not isinstance(gateway, TenantGateway):
        raise TypeError('A trusted tenant gateway is required')
    if type(max_concurrent_uploads) is not int or not 1 <= max_concurrent_uploads <= 1000:
        raise ValueError('Invalid concurrency limit')
    if type(check_signatures) is not bool:
        raise ValueError('check_signatures must be boolean')
    if (type(upload_receive_timeout_seconds) not in (int, float)
            or not 0 < upload_receive_timeout_seconds <= 86400):
        raise ValueError('upload_receive_timeout_seconds must be greater than 0 and at most 86400')
    slots = BoundedSemaphore(max_concurrent_uploads)
    app = FastAPI(title='PolyglotBlobKit', version=__version__, docs_url=None,
                  redoc_url=None, openapi_url=None)
    app.add_middleware(_RedactUnhandledHTTPErrors)

    @app.exception_handler(SecurityError)
    async def security_error(request, exc):
        return error_response(exc.status, exc.code)

    @app.exception_handler(UploadTooLargeError)
    async def too_large(request, exc):
        return error_response(413, exc.code, limit_bytes=exc.limit_bytes)

    @app.exception_handler(UnicodeFilenameError)
    async def unsafe_filename(request, exc):
        return error_response(400, exc.code)

    @app.exception_handler(RequestRejected)
    async def rejected(request, exc):
        return error_response(exc.status, exc.code)

    @app.exception_handler(ClientDisconnect)
    async def disconnected(request, exc):
        return error_response(400, 'UPLOAD_INTERRUPTED')

    @app.get('/health')
    def health():
        return {'status': 'alive'}  # liveness only; not storage readiness

    @app.get('/v1/tenants/{tenant}/policy')
    def policy(tenant: str, request: Request):
        return JSONResponse(gateway.browser_policy(bearer(request), tenant), headers={'Cache-Control':'no-store'})

    @app.post('/v1/tenants/{tenant}/files', status_code=201)
    async def upload(tenant: str, request: Request):
        token = bearer(request)
        # Authorization and per-tenant rate limit happen before reading request bytes.
        with gateway.upload_session(token, tenant) as (limit, write):
            if request.headers.get('content-encoding', 'identity').lower() != 'identity':
                raise RequestRejected(415, 'UNSUPPORTED_ENCODING')
            if request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/octet-stream':
                raise RequestRejected(415, 'EXPECTED_BINARY_BODY')
            names = request.headers.getlist('x-pbk-filename-b64')
            filename_policy = gateway._upload_filename_policy(tenant)
            try:
                if len(names) != 1 or len(names[0]) > 1368:
                    raise ValueError('Expected one filename')
                filename = decode_filename(names[0], filename_unicode_policy=filename_policy)
            except UnicodeFilenameError:
                raise
            except (ValueError, UnicodeError):
                raise RequestRejected(400, 'INVALID_FILENAME') from None
            declared = request.headers.get('content-length')
            if declared is not None:
                if not declared.isascii() or not declared.isdecimal() or len(declared) > 20:
                    raise RequestRejected(400, 'INVALID_CONTENT_LENGTH')
                if int(declared) > limit:
                    raise UploadTooLargeError(limit)
            if not slots.acquire(blocking=False):
                raise RequestRejected(503, 'UPLOAD_CAPACITY_EXCEEDED')
            deadline = current_time() + upload_receive_timeout_seconds
            result = None

            async def process_upload():
                nonlocal result
                try:
                    with _upload_spool() as (append, seal):
                        total = 0
                        with CancelScope(deadline=deadline) as receive_scope:
                            async for chunk in request.stream():
                                if current_time() >= deadline:
                                    break
                                total += len(chunk)
                                if total > limit:
                                    raise UploadTooLargeError(limit)
                                if chunk:
                                    await run_in_threadpool(append, chunk)
                        if receive_scope.cancel_called or current_time() >= deadline:
                            raise RequestRejected(408, 'UPLOAD_RECEIVE_TIMEOUT')
                        if declared is not None and total != int(declared):
                            raise RequestRejected(400, 'CONTENT_LENGTH_MISMATCH')
                        staged = await run_in_threadpool(seal)
                        if check_signatures:
                            head = await run_in_threadpool(staged.read, 16)
                            if not signature_matches(filename, head):
                                raise RequestRejected(415, 'FILE_SIGNATURE_REJECTED')
                            await run_in_threadpool(staged.seek, 0)
                        with _redact_storage_errors():
                            key = await run_in_threadpool(write, filename, staged)
                        result = JSONResponse({'key': key, 'size_bytes': total}, status_code=201,
                                              headers={'Cache-Control':'no-store'})
                except (Exception, get_cancelled_exc_class()) as exc:
                    # Preserve the registered FastAPI error handlers outside the task group.
                    result = exc

            try:
                # The child owns the spool. On request-task cancellation, the
                # group waits for any shielded thread work before releasing the slot.
                async with create_task_group() as tasks:
                    tasks.start_soon(process_upload)
                if isinstance(result, BaseException):
                    raise result
                return result
            finally:
                slots.release()

    def checked_key(key):
        try:
            return validate_key(key)
        except ValueError:
            raise RequestRejected(400, 'INVALID_KEY') from None

    @app.get('/v1/tenants/{tenant}/files/{key}')
    def download(tenant: str, key: str, request: Request):
        token = bearer(request)
        with _redact_storage_errors():
            filename, body = gateway.download(token, tenant, checked_key(key))
            return ManagedDownload(body, filename)

    @app.delete('/v1/tenants/{tenant}/files/{key}', status_code=204)
    def delete(tenant: str, key: str, request: Request):
        token = bearer(request)
        with _redact_storage_errors():
            gateway.delete(token, tenant, checked_key(key))
        return Response(status_code=204, headers={'Cache-Control':'no-store'})

    return app
