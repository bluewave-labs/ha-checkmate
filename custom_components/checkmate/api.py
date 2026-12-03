"""Client for the Checkmate REST API."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import aiohttp

API_PREFIX = "/api/v1"
REQUEST_TIMEOUT = 15
# /monitors/team/with-checks accepts at most 100 rows per page.
PAGE_SIZE = 100
MAX_PAGES = 50


class CheckmateError(Exception):
    """Base error for the Checkmate client."""


class CheckmateConnectionError(CheckmateError):
    """Checkmate could not be reached, or answered with a server error."""


class CheckmateSslError(CheckmateConnectionError):
    """The TLS certificate of the Checkmate instance was rejected."""


class CheckmateAuthError(CheckmateError):
    """The API key was rejected."""


@dataclass(frozen=True, slots=True)
class CheckmateMonitor:
    """Current state of one Checkmate monitor."""

    id: str
    name: str
    type: str
    url: str
    status: str
    is_active: bool
    response_time: int | float | None
    last_check: datetime | None
    uptime: float | None


def normalize_url(url: str) -> str:
    """Return the instance base URL: scheme and host, no trailing slash or API prefix.

    Raises ValueError when the input is not an http(s) URL with a host.
    """
    url = url.strip()
    if "://" not in url:
        url = f"https://{url}"
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"Not a valid URL: {url}")
    path = parts.path.rstrip("/")
    if path.endswith(API_PREFIX):
        path = path[: -len(API_PREFIX)]
    return f"{parts.scheme}://{parts.netloc}{path}"


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


class CheckmateClient:
    """Reads monitor state from one Checkmate instance."""

    def __init__(self, session: aiohttp.ClientSession, url: str, api_key: str) -> None:
        self._session = session
        self.base_url = normalize_url(url)
        self._api_key = api_key

    def monitor_page_url(self, monitor: CheckmateMonitor) -> str:
        """Link to the monitor in the Checkmate web app."""
        section = "infrastructure" if monitor.type == "hardware" else "uptime"
        return f"{self.base_url}/{section}/{monitor.id}"

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET an API path and return the `data` field of the response envelope."""
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._session.get(
                    f"{self.base_url}{API_PREFIX}{path}",
                    params=params,
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Accept": "application/json",
                    },
                )
                async with response:
                    if response.status in (401, 403):
                        raise CheckmateAuthError("The API key was rejected")
                    if response.status >= 400:
                        raise CheckmateConnectionError(
                            f"Checkmate answered {response.status} for {path}"
                        )
                    body = await response.json(content_type=None)
        except aiohttp.ClientSSLError as err:
            raise CheckmateSslError(str(err)) from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CheckmateConnectionError(str(err) or type(err).__name__) from err
        except ValueError as err:
            # Not JSON: most likely the URL points at something other than Checkmate.
            raise CheckmateConnectionError("The response was not JSON") from err

        if not isinstance(body, dict) or "data" not in body:
            raise CheckmateConnectionError("The response was not a Checkmate API response")
        return body["data"]

    async def _get_uptime(self) -> dict[str, float]:
        """Uptime % per monitor id, from the paginated with-checks endpoint."""
        uptime: dict[str, float] = {}
        seen = 0
        for page in range(MAX_PAGES):
            data = await self._get(
                "/monitors/team/with-checks",
                {"page": page, "rowsPerPage": PAGE_SIZE},
            )
            monitors = data.get("monitors") if isinstance(data, dict) else None
            if not monitors:
                break
            for monitor in monitors:
                value = _number(monitor.get("uptimePercentage"))
                if value is not None and isinstance(monitor.get("id"), str):
                    # Checkmate stores a fraction from 0 to 1.
                    uptime[monitor["id"]] = round(value * 100, 2)
            seen += len(monitors)
            count = _number(data.get("count"))
            if count is None or seen >= count:
                break
        return uptime

    async def async_get_monitors(self) -> dict[str, CheckmateMonitor]:
        """Return every monitor of the key's team, keyed by monitor id."""
        monitors = await self._get("/monitors/team")
        if not isinstance(monitors, list):
            raise CheckmateConnectionError("Unexpected response for /monitors/team")
        uptime = await self._get_uptime()

        result: dict[str, CheckmateMonitor] = {}
        for raw in monitors:
            if not isinstance(raw, dict) or not isinstance(raw.get("id"), str):
                continue
            checks = raw.get("recentChecks") or []
            # recentChecks is ordered oldest first.
            latest = checks[-1] if checks and isinstance(checks[-1], dict) else {}
            result[raw["id"]] = CheckmateMonitor(
                id=raw["id"],
                name=raw.get("name") or raw["id"],
                type=raw.get("type") or "",
                url=raw.get("url") or "",
                status=raw.get("status") or "",
                is_active=bool(raw.get("isActive", True)),
                # A failed check stores 0 ms; report no value rather than a fake 0.
                response_time=(
                    None if latest.get("status") is False else _number(latest.get("responseTime"))
                ),
                last_check=_parse_time(latest.get("createdAt")),
                uptime=uptime.get(raw["id"]),
            )
        return result
