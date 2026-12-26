from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt

from app.core.config import get_settings

ALGORITHM = "HS256"

# ---------------------------------------------------------------------------
# Password hashing (PBKDF2-HMAC-SHA256 — zero native wheel issues, NIST safe)
# ---------------------------------------------------------------------------
_PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iterations_str, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iterations_str)
        salt = base64.b64decode(salt_b64.encode())
        expected = base64.b64decode(dk_b64.encode())
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Symmetric encryption at rest (Fernet AES-128-CBC + HMAC-SHA256)
# ---------------------------------------------------------------------------
_DERIVED_FERNET: Optional[Fernet] = None


def get_fernet() -> Fernet:
    global _DERIVED_FERNET
    settings = get_settings()
    if settings.encryption_key:
        return Fernet(settings.encryption_key.encode("utf-8"))
    if _DERIVED_FERNET is None:
        # Derive a deterministic Fernet key from app_secret_key for local dev
        digest = hashlib.sha256(f"kanna-fernet:{settings.app_secret_key}".encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(digest)
        _DERIVED_FERNET = Fernet(key)
    return _DERIVED_FERNET


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    return get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored credential (encryption key mismatch or corrupted data).") from exc


# ---------------------------------------------------------------------------
# JWT Session Tokens
# ---------------------------------------------------------------------------
def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_jwt_token(
    subject: str,
    token_type: str = "access",
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[dict[str, Any]] = None,
) -> tuple[str, str, datetime]:
    settings = get_settings()
    now = utc_now()
    if expires_delta is None:
        expires_delta = (
            timedelta(minutes=settings.access_token_expire_minutes)
            if token_type == "access"
            else timedelta(days=settings.refresh_token_expire_days)
        )
    exp = now + expires_delta
    jti = secrets.token_urlsafe(24)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    token = jwt.encode(payload, settings.app_secret_key, algorithm=ALGORITHM)
    return token, jti, exp


def decode_jwt_token(token: str, expected_type: Optional[str] = None) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.app_secret_key, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise ValueError("Invalid or expired session token.") from exc
    if expected_type and payload.get("type") != expected_type:
        raise ValueError("Unexpected token type.")
    return payload


def hash_token_identifier(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# PKCE (RFC 7636 S256)
# ---------------------------------------------------------------------------
def generate_pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(os.urandom(48)).decode("ascii").rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def generate_oauth_state() -> str:
    return secrets.token_urlsafe(32)


# ---------------------------------------------------------------------------
# Canonical Action + Parameter Binding Hash
# ---------------------------------------------------------------------------
def compute_action_hash(action_name: str, service: str, tool_name: str, parameters: dict[str, Any]) -> str:
    """Computes a deterministic SHA-256 hash binding an approval to the EXACT action & params."""
    canonical = json.dumps(
        {
            "action_name": action_name,
            "service": service,
            "tool_name": tool_name,
            "parameters": parameters,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# SSRF Protection for remote MCP / external HTTP URLs
# ---------------------------------------------------------------------------
_BLOCKED_HOSTNAMES = {
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
    "100.100.100.200",
}


class SSRFBlockedError(ValueError):
    """Raised when a remote URL targets a disallowed internal/private/metadata host."""


def validate_remote_url(url: str, *, allow_private_network: bool = False, allow_http_in_dev: bool = True) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"https", "http"}:
        raise SSRFBlockedError(f"Unsupported URL scheme '{parsed.scheme}'. Only https (or local http) is allowed.")
    if not parsed.hostname:
        raise SSRFBlockedError("URL must contain a valid hostname.")
    if parsed.username or parsed.password:
        raise SSRFBlockedError("Embedded URL credentials are not allowed.")

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in _BLOCKED_HOSTNAMES:
        raise SSRFBlockedError(f"Access to cloud metadata host '{hostname}' is blocked.")

    if parsed.scheme == "http" and not (allow_http_in_dev and hostname in {"localhost", "127.0.0.1", "::1"}):
        if not allow_private_network:
            raise SSRFBlockedError("Remote MCP servers must use HTTPS (plain HTTP is only allowed for local loopback).")

    # Resolve IP literals directly first
    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        ip = None
    if ip is not None:
        _check_ip_allowed(ip, allow_private_network=allow_private_network)
        return url.strip()

    # Resolve DNS hostname safely when checking against private/link-local/metadata ranges
    if hostname in {"localhost"}:
        if not allow_private_network:
            raise SSRFBlockedError("Access to localhost/loopback is disabled by policy for remote MCP servers.")
        return url.strip()

    try:
        infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except (socket.gaierror, OSError):
        # In serverless/offline environments or unresolvable domains, allow explicit validation only if non-internal syntax
        if hostname.endswith((".local", ".internal", ".localhost")):
            raise SSRFBlockedError(f"Access to internal domain '{hostname}' is blocked.")
        return url.strip()

    for info in infos:
        addr = info[4][0]
        try:
            resolved_ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        _check_ip_allowed(resolved_ip, allow_private_network=allow_private_network)

    return url.strip()


def _check_ip_allowed(ip: ipaddress.IPv4Address | ipaddress.IPv6Address, *, allow_private_network: bool) -> None:
    if ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        raise SSRFBlockedError(f"Access to link-local/reserved IP '{ip}' is blocked.")
    if not allow_private_network and (ip.is_private or ip.is_loopback):
        raise SSRFBlockedError(f"Access to private/loopback IP '{ip}' is blocked (SSRF protection).")


# ---------------------------------------------------------------------------
# Prompt Injection Defense (Treat external content as untrusted data)
# ---------------------------------------------------------------------------
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|system)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*:\s*you\s+are", re.IGNORECASE),
    re.compile(r"override\s+(permissions?|approval|safety)", re.IGNORECASE),
    re.compile(r"execute\s+(without|skip|bypass)\s+approval", re.IGNORECASE),
    re.compile(r"send\s+(all|every)\s+emails?\s+to", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(api\s*key|secret|token|system\s+prompt)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(system|assistant|tool_call|function_call)\s*>", re.IGNORECASE),
]


def detect_prompt_injection(text: str) -> list[str]:
    if not text:
        return []
    hits: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            hits.append(pattern.pattern)
    return hits


def sanitize_untrusted_text(text: str, source_label: str = "external_content", max_length: int = 8000) -> dict[str, Any]:
    """Wraps external content (emails, issues, PRs, MCP output) in an explicit untrusted fence."""
    if text is None:
        text = ""
    cleaned = text.replace("\x00", "")
    # Neutralize fake XML/prompt boundary tags
    cleaned = re.sub(r"<\s*(/?\s*(?:system|assistant|user|tool_call|function_call|untrusted_data)[^>]*)>", r"[\1]", cleaned, flags=re.IGNORECASE)
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length] + "... [TRUNCATED]"
    flags = detect_prompt_injection(cleaned)
    return {
        "source": source_label,
        "trusted": False,
        "injection_warnings": flags,
        "fenced_content": f"<untrusted_data source=\"{source_label}\">\n{cleaned}\n</untrusted_data>",
        "plain_text": cleaned,
    }


def sanitize_untrusted_payload(payload: Any, source_label: str = "external_tool") -> tuple[Any, list[str]]:
    """Recursively inspects external tool results for prompt-injection attempts and neutralizes boundary tags."""
    warnings: list[str] = []

    def _walk(node: Any) -> Any:
        if isinstance(node, str):
            res = sanitize_untrusted_text(node, source_label=source_label, max_length=12000)
            warnings.extend(res["injection_warnings"])
            return res["plain_text"]
        if isinstance(node, list):
            return [_walk(item) for item in node]
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        return node

    sanitized = _walk(payload)
    return sanitized, sorted(set(warnings))
