"""Security helpers for the embedded Studio HTTP server."""

import datetime
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import threading
import time
from http.cookies import SimpleCookie


def new_access_token():
    """Create a URL-safe token with 192 bits of entropy."""
    return secrets.token_urlsafe(24)


def token_matches(candidate, expected):
    """Compare a supplied token without leaking prefix or length timing."""
    if not isinstance(candidate, str) or not isinstance(expected, str):
        return False
    return hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))


def request_has_token(headers, expected, cookie_header=""):
    """Accept a bearer token or the HttpOnly session cookie."""
    authorization = headers.get("Authorization", "") if headers else ""
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() == "bearer" and token_matches(value.strip(), expected):
        return True
    try:
        cookies = SimpleCookie()
        cookies.load(cookie_header or "")
        morsel = cookies.get("hmis_studio_token")
        return bool(morsel and token_matches(morsel.value, expected))
    except (TypeError, ValueError):
        return False


def security_headers():
    """Return response headers compatible with the embedded same-origin UI."""
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": (
            "default-src 'self'; base-uri 'self'; object-src 'self' data: blob:; "
            "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self' data:; "
            "connect-src 'self'; frame-src 'self' data: blob:; "
            "frame-ancestors 'none'; form-action 'self'"
        ),
    }


def is_non_loopback(host):
    """Recognize wildcard and non-loopback binds without DNS resolution."""
    text = str(host or "").strip().lower().rstrip(".")
    if text in ("", "localhost"):
        return text == ""
    if text in ("0.0.0.0", "::", "::0"):
        return True
    try:
        import ipaddress

        address = ipaddress.ip_address(text)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        return not address.is_loopback
    except ValueError:
        return True


def create_self_signed_certificate(host, work_dir):
    """Create a short-lived local certificate with openssl, confined to work_dir."""
    root = Path(work_dir).resolve()
    tls_dir = (root / "tls").resolve()
    if root not in tls_dir.parents:
        raise ValueError("Invalid TLS directory")
    tls_dir.mkdir(parents=True, exist_ok=True)
    cert_path = tls_dir / "studio.crt"
    key_path = tls_dir / "studio.key"
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    key_fd = os.open(str(key_path), flags, 0o600)
    os.close(key_fd)
    openssl = shutil.which("openssl")
    if not openssl:
        raise RuntimeError(
            "OpenSSL was not found. Create a certificate and key, then start with "
            "--https CERT KEY. Example: openssl req -x509 -newkey rsa:3072 "
            "-keyout studio.key -out studio.crt -days 365 -nodes "
            "-subj /CN=%s" % str(host or "localhost")
        )
    command = [
        openssl,
        "req",
        "-x509",
        "-newkey",
        "rsa:3072",
        "-keyout",
        str(key_path),
        "-out",
        str(cert_path),
        "-days",
        "365",
        "-nodes",
        "-subj",
        "/CN=" + str(host or "localhost"),
    ]
    previous_umask = os.umask(0o077)
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    finally:
        os.umask(previous_umask)
    if completed.returncode:
        raise RuntimeError("OpenSSL could not create the self-signed certificate")
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    return str(cert_path), str(key_path)


class TokenBucketLimiter:
    """Thread-safe per-client-IP token bucket with a per-minute refill rate."""

    def __init__(self, requests_per_minute=20, burst=None):
        self.rate = max(1, int(requests_per_minute or 20)) / 60.0
        self.capacity = max(
            1, int(burst if burst is not None else requests_per_minute or 20)
        )
        self._buckets = {}
        self._lock = threading.Lock()
        self._calls = 0

    def consume(self, key, amount=1):
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        with self._lock:
            self._calls += 1
            if self._calls % 128 == 0:
                cutoff = now - 600
                self._buckets = {
                    client: bucket
                    for client, bucket in self._buckets.items()
                    if bucket[1] >= cutoff
                }
            tokens, updated = self._buckets.get(str(key), (float(self.capacity), now))
            tokens = min(float(self.capacity), tokens + (now - updated) * self.rate)
            if tokens >= amount:
                self._buckets[str(key)] = (tokens - amount, now)
                return True, 0
            retry_after = max(1, int((amount - tokens) / self.rate + 0.999))
            self._buckets[str(key)] = (tokens, now)
            return False, retry_after


class AuditLog:
    """Append redacted JSON-line request records and rotate at a fixed size."""

    def __init__(self, work_dir, enabled=True, max_bytes=5 * 1024 * 1024, backups=3):
        root = Path(work_dir).resolve()
        self.path = (root / "audit.log").resolve()
        if root != self.path.parent:
            raise ValueError("Invalid audit-log path")
        self.enabled = bool(enabled)
        self.max_bytes = int(max_bytes)
        self.backups = int(backups)
        self._lock = threading.Lock()

    def _rotate(self):
        if not self.path.exists() or self.path.stat().st_size < self.max_bytes:
            return
        oldest = Path(str(self.path) + ".%d" % self.backups)
        if oldest.exists():
            oldest.unlink()
        for index in range(self.backups - 1, 0, -1):
            source = Path(str(self.path) + ".%d" % index)
            if source.exists():
                source.replace(Path(str(self.path) + ".%d" % (index + 1)))
        self.path.replace(Path(str(self.path) + ".1"))

    def write(self, client_ip, method, endpoint, status, duration_ms, report_name=None):
        if not self.enabled:
            return
        # Deliberately construct a whitelist; never accept arbitrary request data.
        safe_report_name = str(report_name) if report_name else None
        if safe_report_name and (
            len(safe_report_name) > 160
            or not re.fullmatch(r"[\w .-]+", safe_report_name, flags=re.UNICODE)
            or "://" in safe_report_name
            or any(ord(char) < 32 or ord(char) == 127 for char in safe_report_name)
        ):
            safe_report_name = None
        record = {
            "timestamp": datetime.datetime.now(datetime.timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
            "clientIp": str(client_ip or ""),
            "method": str(method or ""),
            "endpoint": str(endpoint or "").split("?", 1)[0],
            "reportName": safe_report_name,
            "status": int(status or 0),
            "durationMs": max(0, int(duration_ms or 0)),
        }
        payload = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._rotate()
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(payload)
