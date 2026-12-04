"""Client for the Checkmate REST API."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import aiohttp

API_PREFIX = "/api/v1"
REQUEST_TIMEOUT = 15
API_KEY_PREFIX = "ckm_"
# The scope /monitors/team/status needs. "*:read" grants it too.
REQUIRED_SCOPE = "monitors:read"


class CheckmateError(Exception):
    """Base error for the Checkmate client."""


class CheckmateConnectionError(CheckmateError):
    """Checkmate could not be reached, or answered with a server error."""


class CheckmateSslError(CheckmateConnectionError):
    """The TLS certificate of the Checkmate instance was rejected."""


class CheckmateUnsupportedError(CheckmateError):
    """The instance runs a Checkmate version without API keys."""


class CheckmateAuthError(CheckmateError):
    """The API key is wrong, expired or deleted (HTTP 401)."""


class CheckmateScopeError(CheckmateAuthError):
    """The API key is valid but may not read monitors (HTTP 403)."""


@dataclass(frozen=True, slots=True)
class CheckmateKeyInfo:
    """What /api-keys/current says about the key and the instance."""

    version: str
    team_id: str
    name: str
    scopes: tuple[str, ...]

    @property
    def can_read_monitors(self) -> bool:
        """Whether the key may call /monitors/team/status."""
        return REQUIRED_SCOPE in self.scopes or "*:read" in self.scopes


@dataclass(frozen=True, slots=True)
class CheckmateMonitor:
    """Current state of one Checkmate monitor."""

    id: str
    name: str
    type: str
    status: str
    response_time: int | float | None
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


def is_api_key(value: str) -> bool:
    """Whether the value looks like a Checkmate API key rather than a login token."""
    return value.strip().startswith(API_KEY_PREFIX)


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _monitor(raw: dict[str, Any]) -> CheckmateMonitor:
    status = raw.get("status") or ""
    uptime = _number(raw.get("uptimePercentage"))
    response_time = _number(raw.get("lastResponseTime"))
    # Checkmate records 0 ms for a failed check; report no value rather than a fake 0.
    if status == "down" or response_time == 0:
        response_time = None
    return CheckmateMonitor(
        id=raw["id"],
        name=raw.get("name") or raw["id"],
        type=raw.get("type") or "",
        status=status,
        response_time=response_time,
        # Checkmate stores uptime as a fraction from 0 to 1.
        uptime=None if uptime is None else round(uptime * 100, 2),
    )


class CheckmateClient:
    """Reads monitor state from one Checkmate instance."""

    def __init__(self, session: aiohttp.ClientSession, url: str, api_key: str) -> None:
        self._session = session
        self.base_url = normalize_url(url)
        self._api_key = api_key.strip()

    def monitor_page_url(self, monitor: CheckmateMonitor) -> str:
        """Link to the monitor in the Checkmate web app."""
        section = "infrastructure" if monitor.type == "hardware" else "uptime"
        return f"{self.base_url}/{section}/{monitor.id}"

    async def _get(self, path: str) -> Any:
        """GET an API path and return the `data` field of the response envelope."""
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._session.get(
                    f"{self.base_url}{API_PREFIX}{path}",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Accept": "application/json",
                    },
                )
                async with response:
                    if response.status == 401:
                        raise CheckmateAuthError("The API key is wrong, expired or deleted")
                    if response.status == 403:
                        raise CheckmateScopeError(f"The API key may not call {path}")
                    if response.status == 404:
                        raise CheckmateUnsupportedError(f"{path} does not exist on this instance")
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

    async def async_get_key_info(self) -> CheckmateKeyInfo:
        """Describe the API key and the instance.

        Raises CheckmateUnsupportedError on a Checkmate version without API keys.
        """
        data = await self._get("/api-keys/current")
        if not isinstance(data, dict) or not isinstance(data.get("teamId"), str):
            raise CheckmateConnectionError("Unexpected response for /api-keys/current")
        scopes = data.get("scopes") if isinstance(data.get("scopes"), list) else []
        return CheckmateKeyInfo(
            version=str(data.get("version") or ""),
            team_id=data["teamId"],
            name=str(data.get("name") or ""),
            scopes=tuple(s for s in scopes if isinstance(s, str)),
        )

    async def async_get_monitors(self) -> dict[str, CheckmateMonitor]:
        """Return every monitor of the key's team, keyed by monitor id."""
        data = await self._get("/monitors/team/status")
        if not isinstance(data, list):
            raise CheckmateConnectionError("Unexpected response for /monitors/team/status")
        return {
            raw["id"]: _monitor(raw)
            for raw in data
            if isinstance(raw, dict) and isinstance(raw.get("id"), str)
        }
