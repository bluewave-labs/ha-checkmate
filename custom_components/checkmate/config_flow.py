"""Config flow for Checkmate."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .api import (
    CheckmateAuthError,
    CheckmateClient,
    CheckmateConnectionError,
    CheckmateKeyInfo,
    CheckmateSslError,
    CheckmateUnsupportedError,
    is_api_key,
    normalize_url,
)
from .const import DOMAIN, LOGGER

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
        vol.Required(CONF_API_KEY): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
        vol.Required(CONF_VERIFY_SSL, default=True): bool,
    }
)

REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class CheckmateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a Checkmate instance."""

    VERSION = 1

    async def _validate(
        self, url: str, api_key: str, verify_ssl: bool, errors: dict[str, str]
    ) -> CheckmateKeyInfo | None:
        """Try the key. Return what Checkmate says about it, or fill `errors`."""
        if not is_api_key(api_key):
            errors[CONF_API_KEY] = "not_api_key"
            return None
        client = CheckmateClient(
            async_get_clientsession(self.hass, verify_ssl=verify_ssl), url, api_key
        )
        try:
            info = await client.async_get_key_info()
        except CheckmateAuthError:
            errors["base"] = "invalid_auth"
        except CheckmateUnsupportedError:
            errors["base"] = "unsupported_version"
        except CheckmateSslError:
            errors["base"] = "ssl_error"
        except CheckmateConnectionError:
            errors["base"] = "cannot_connect"
        except Exception:  # noqa: BLE001 - shown to the user as "unknown"
            LOGGER.exception("Unexpected error while connecting to Checkmate")
            errors["base"] = "unknown"
        else:
            if info.can_read_monitors:
                return info
            errors["base"] = "missing_scope"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the instance URL and API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                url = normalize_url(user_input[CONF_URL])
            except ValueError:
                errors[CONF_URL] = "invalid_url"
            else:
                info = await self._validate(
                    url, user_input[CONF_API_KEY], user_input[CONF_VERIFY_SSL], errors
                )
                if info is not None:
                    # One entry per Checkmate team, however its address is typed.
                    await self.async_set_unique_id(info.team_id)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=urlsplit(url).netloc,
                        data={
                            CONF_URL: url,
                            CONF_API_KEY: user_input[CONF_API_KEY].strip(),
                            CONF_VERIFY_SSL: user_input[CONF_VERIFY_SSL],
                        },
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start reauthentication when Checkmate rejects the API key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            info = await self._validate(
                entry.data[CONF_URL],
                user_input[CONF_API_KEY],
                entry.data[CONF_VERIFY_SSL],
                errors,
            )
            if info is not None:
                # A key from another team would silently swap every monitor.
                await self.async_set_unique_id(info.team_id)
                self._abort_if_unique_id_mismatch(reason="wrong_team")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY].strip()}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            description_placeholders={"url": entry.data[CONF_URL]},
            errors=errors,
        )
