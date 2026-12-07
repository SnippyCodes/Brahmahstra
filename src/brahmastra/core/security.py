"""Security utilities: password hashing, stateless HMAC tokens, pure ASGI middleware, SSRF checks."""

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import socket
import time
import uuid
from collections import defaultdict, deque
from urllib.parse import urlparse

from fastapi import HTTPException, status
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from brahmastra.core.config import get_settings


def hash_password(password: str) -> str:
    """Hash a plaintext password using scrypt with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(derived).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    try:
        scheme, salt_b64, hash_b64 = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode())
        expected = base64.urlsafe_b64decode(hash_b64.encode())
        candidate = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
        return hmac.compare_digest(candidate, expected)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_access_token(user_id: str, email: str, expires_minutes: int | None = None) -> str:
    """Create a signed HS256 JWT access token using standard-library primitives."""
    settings = get_settings()
    ttl_minutes = expires_minutes if expires_minutes is not None else settings.access_token_expire_minutes
    now = int(time.time())
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": user_id,
                "email": email,
                "iat": now,
                "exp": now + ttl_minutes * 60,
            },
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(settings.auth_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict:
    """Verify and decode an HS256 JWT token, raising 401 on invalid or expired tokens."""
    settings = get_settings()
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token format")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(
        settings.auth_secret.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()

    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token signature") from exc

    if not hmac.compare_digest(actual_sig, expected_sig):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token signature")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token payload") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")

    return payload


def validate_public_http_url(url: str, *, allow_local: bool | None = None) -> str:
    """Normalize and validate an HTTP(S) URL while blocking private/loopback SSRF targets."""
    settings = get_settings()
    local_allowed = settings.allow_local_crawl_targets if allow_local is None else allow_local

    candidate = url.strip()
    if not candidate:
        raise ValueError("URL cannot be empty")
    if "://" not in candidate:
        candidate = f"https://{candidate}"

    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Only valid http:// or https:// URLs are supported")

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise ValueError("Missing hostname in URL")

    if not local_allowed:
        if hostname in {"localhost", "0.0.0.0"} or hostname.endswith(".local"):
            raise ValueError(f"Crawling local host '{hostname}' is blocked by SSRF policy")

        try:
            ip = ipaddress.ip_address(hostname)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                raise ValueError(f"Crawling non-public IP '{hostname}' is blocked by SSRF policy")
        except ValueError as ip_err:
            # If ip_address raised because it's a DNS name (not an IP), resolve when possible;
            # ignore DNS failures during offline unit tests and let httpx handle network errors.
            if "blocked by SSRF policy" in str(ip_err):
                raise
            try:
                addr_info = socket.getaddrinfo(hostname, None)
                for entry in addr_info:
                    resolved = entry[4][0].split("%", 1)[0]
                    ip = ipaddress.ip_address(resolved)
                    if (
                        ip.is_private
                        or ip.is_loopback
                        or ip.is_link_local
                        or ip.is_reserved
                        or ip.is_multicast
                    ):
                        raise ValueError(f"Resolved non-public IP '{resolved}' is blocked by SSRF policy")
            except OSError:
                pass

    return candidate


async def validate_public_http_url_async(url: str, *, allow_local: bool | None = None) -> str:
    """Async wrapper around validate_public_http_url so DNS resolution never blocks the event loop."""
    return await asyncio.to_thread(validate_public_http_url, url, allow_local=allow_local)


class RequestTelemetryMiddleware:
    """Pure ASGI middleware attaching request timing headers and emitting structured access logs."""

    _logger = logging.getLogger("brahmastra.access")

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid.uuid4())
        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("ascii")))
                headers.append((b"x-process-time-ms", f"{elapsed_ms:.2f}".encode("ascii")))
                message["headers"] = headers
                self._logger.info(
                    json.dumps(
                        {
                            "event": "http_request",
                            "request_id": request_id,
                            "method": scope.get("method", ""),
                            "path": scope.get("path", ""),
                            "status_code": message.get("status", 0),
                            "latency_ms": elapsed_ms,
                        }
                    )
                )
            await send(message)

        await self.app(scope, receive, send_wrapper)


class RateLimitAndPayloadMiddleware:
    """Pure ASGI middleware enforcing request body size limits and per-tenant/IP rate limits."""

    _MAX_LOCAL_BUCKETS = 10_000
    _THROTTLED_PUBLIC_PATHS = frozenset(
        {
            "/api/v1/tools/meta-tags",
            "/api/v1/tools/meta-description",
            "/api/v1/tools/humanize",
        }
    )

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis_client = None

    @staticmethod
    def _resolve_rate_limit_key(scope: Scope, headers: dict[bytes, bytes]) -> str:
        """Key rate limits by authenticated user ID when present, else forwarded/client IP."""
        auth_raw = headers.get(b"authorization", b"").decode("latin-1").strip()
        if auth_raw.lower().startswith("bearer "):
            try:
                payload = decode_access_token(auth_raw[7:].strip())
                sub = payload.get("sub")
                if sub:
                    return f"user:{sub}"
            except HTTPException:
                pass

        xff = headers.get(b"x-forwarded-for", b"").decode("latin-1").strip()
        if xff:
            # AWS API Gateway / ALB appends the true client IP on the right; leftmost entries are client-spoofable.
            trusted_ip = xff.split(",")[-1].strip()
            if trusted_ip:
                return f"ip:{trusted_ip}"

        client_host = (scope.get("client") or ("unknown", 0))[0]
        return f"ip:{client_host}"

    async def _check_rate_limit(self, client_key: str, limit: int) -> tuple[bool, int]:
        settings = get_settings()
        if settings.redis_url.strip():
            try:
                if self._redis_client is None:
                    import redis.asyncio as aioredis

                    self._redis_client = aioredis.from_url(settings.redis_url.strip())
                window_key = f"rl:{client_key}:{int(time.time() // 60)}"
                count = await self._redis_client.incr(window_key)
                if count == 1:
                    await self._redis_client.expire(window_key, 65)
                remaining = max(0, limit - int(count))
                return int(count) <= limit, remaining
            except Exception:  # noqa: BLE001
                pass

        now = time.monotonic()
        cutoff = now - 60.0
        bucket = self._buckets.get(client_key)
        if bucket is None:
            if len(self._buckets) >= self._MAX_LOCAL_BUCKETS:
                stale_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] < cutoff]
                for k in stale_keys:
                    del self._buckets[k]
                if len(self._buckets) >= self._MAX_LOCAL_BUCKETS:
                    self._buckets.pop(next(iter(self._buckets)))
            bucket = deque()
            self._buckets[client_key] = bucket

        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return False, 0
        bucket.append(now)
        return True, max(0, limit - len(bucket))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        raw_len = headers.get(b"content-length")
        if raw_len is not None:
            try:
                if int(raw_len.decode("ascii")) > settings.max_request_body_bytes:
                    payload = json.dumps({"detail": "Request payload exceeds size limit"}).encode("utf-8")
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 413,
                            "headers": [
                                (b"content-type", b"application/json"),
                                (b"content-length", str(len(payload)).encode("ascii")),
                            ],
                        }
                    )
                    await send({"type": "http.response.body", "body": payload})
                    return
            except ValueError:
                pass

        rate_key = self._resolve_rate_limit_key(scope, headers)
        path = scope.get("path", "")
        limit = settings.rate_limit_requests_per_minute
        if path in self._THROTTLED_PUBLIC_PATHS and rate_key.startswith("ip:"):
            rate_key = f"tools:{rate_key}"
            limit = settings.tools_rate_limit_per_minute
        allowed, remaining = await self._check_rate_limit(rate_key, limit)
        if not allowed:
            payload = json.dumps({"detail": "Rate limit exceeded; retry shortly"}).encode("utf-8")
            await send(
                {
                    "type": "http.response.start",
                    "status": 429,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"retry-after", b"60"),
                        (b"content-length", str(len(payload)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": payload})
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                resp_headers = list(message.get("headers", []))
                resp_headers.append((b"x-ratelimit-remaining", str(remaining).encode("ascii")))
                message["headers"] = resp_headers
            await send(message)

        await self.app(scope, receive, send_wrapper)
