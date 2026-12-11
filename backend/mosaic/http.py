"""One shared HTTP client with a polite retry for rate limits and server errors."""

from __future__ import annotations

import asyncio

import httpx

RETRY_STATUS = {429, 500, 502, 503, 504}


def make_client(user_agent: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(20.0, connect=10.0),
        headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"},
        follow_redirects=True,
    )


async def request(
    client: httpx.AsyncClient, method: str, url: str, *, retries: int = 2, **kwargs
) -> httpx.Response:
    """Send a request, retrying rate limits and 5xx with a short backoff. Raises on final failure."""
    delay = 1.0
    for attempt in range(retries + 1):
        resp = await client.request(method, url, **kwargs)
        if resp.status_code not in RETRY_STATUS or attempt == retries:
            resp.raise_for_status()
            return resp
        await asyncio.sleep(delay)
        delay *= 2
    raise AssertionError("unreachable")
