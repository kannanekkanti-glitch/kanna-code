from __future__ import annotations

import asyncio
from typing import Any, Optional

import httpx


class IntegrationError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        retryable: bool = False,
        token_expired: bool = False,
        token_revoked: bool = False,
        rate_limited: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.token_expired = token_expired
        self.token_revoked = token_revoked
        self.rate_limited = rate_limited


async def request_with_retry(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    params: Optional[dict[str, Any]] = None,
    json_body: Optional[dict[str, Any]] = None,
    timeout: float = 15.0,
    max_retries: int = 2,
    idempotent: bool = True,
    client: Optional[httpx.AsyncClient] = None,
) -> dict[str, Any]:
    """Performs an HTTP request with safe retry/backoff.

    Non-idempotent write requests are NOT automatically retried on ambiguous
    network/5xx errors to avoid duplicate external actions (e.g., sending an email twice).
    """
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=timeout)
    effective_retries = max_retries if idempotent else 0

    try:
        for attempt in range(effective_retries + 1):
            try:
                response = await http_client.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params,
                    json=json_body,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < effective_retries:
                    await asyncio.sleep(0.4 * (2 ** attempt))
                    continue
                raise IntegrationError(
                    f"Network error contacting external service: {type(exc).__name__}",
                    retryable=idempotent,
                ) from exc

            if response.status_code == 401:
                raise IntegrationError(
                    "Access token expired or unauthorized. Please reconnect or refresh.",
                    status_code=401,
                    token_expired=True,
                )
            if response.status_code == 403:
                body_text = response.text.lower()
                revoked = "invalid_grant" in body_text or "revoked" in body_text
                rate_limited = "ratelimit" in body_text or "rate limit" in body_text
                if rate_limited and attempt < effective_retries:
                    await asyncio.sleep(0.8 * (2 ** attempt))
                    continue
                raise IntegrationError(
                    "Permission denied by external provider or rate limit exceeded.",
                    status_code=403,
                    token_revoked=revoked,
                    rate_limited=rate_limited,
                    retryable=rate_limited and idempotent,
                )
            if response.status_code == 429:
                if attempt < effective_retries:
                    retry_after = response.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else 0.8 * (2 ** attempt)
                    await asyncio.sleep(min(delay, 5.0))
                    continue
                raise IntegrationError(
                    "Rate limit exceeded by external provider.",
                    status_code=429,
                    rate_limited=True,
                    retryable=idempotent,
                )
            if response.status_code >= 500:
                if attempt < effective_retries:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                raise IntegrationError(
                    f"External provider returned server error {response.status_code}.",
                    status_code=response.status_code,
                    retryable=idempotent,
                )
            if response.status_code >= 400:
                raise IntegrationError(
                    f"External provider rejected request ({response.status_code}).",
                    status_code=response.status_code,
                )
            if response.status_code == 204 or not response.content:
                return {}
            return response.json()
    finally:
        if owns_client:
            await http_client.aclose()
    return {}
