"""Configure a gateway from the owner's private LAN credentials."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.helpers import selector

from .const import CONF_DEVICE_ID, CONF_LOCAL_KEY, DOMAIN
from .lan import AuthenticationError, BettaGateway, GatewayError


class BettaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            # An empty key keeps the stored one; a new key replaces it after a
            # successful read (the gateway issues a new key when re-paired).
            key = user_input.get(CONF_LOCAL_KEY) or entry.data[CONF_LOCAL_KEY]
            if not host:
                errors["base"] = "invalid_input"
            else:
                try:
                    status = await BettaGateway(host, key).status()
                    if not {"106", "111", "122", "123"}.issubset(status):
                        errors["base"] = "unsupported_device"
                    else:
                        return self.async_update_reload_and_abort(
                            entry, data_updates={CONF_HOST: host, CONF_LOCAL_KEY: key}
                        )
                except AuthenticationError:
                    errors["base"] = "invalid_auth"
                except GatewayError:
                    errors["base"] = "cannot_connect"
                except ValueError:
                    errors["base"] = "invalid_key"
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str,
                    vol.Optional(CONF_LOCAL_KEY): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            try:
                await BettaGateway(
                    entry.data[CONF_HOST], user_input[CONF_LOCAL_KEY]
                ).status()
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except GatewayError:
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_key"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCAL_KEY): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = {
                k: v.strip() if k != CONF_LOCAL_KEY else v
                for k, v in user_input.items()
            }
            if not data[CONF_DEVICE_ID] or not data[CONF_HOST]:
                errors["base"] = "invalid_input"
            else:
                await self.async_set_unique_id(data[CONF_DEVICE_ID])
                self._abort_if_unique_id_configured()
                try:
                    status = await BettaGateway(
                        data[CONF_HOST], data[CONF_LOCAL_KEY]
                    ).status()
                    if not {"106", "111", "122", "123"}.issubset(status):
                        errors["base"] = "unsupported_device"
                    else:
                        return self.async_create_entry(
                            title="Betta Neo Local", data=data
                        )
                except AuthenticationError:
                    errors["base"] = "invalid_auth"
                except GatewayError:
                    errors["base"] = "cannot_connect"
                except ValueError:
                    errors["base"] = "invalid_key"
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_DEVICE_ID): str,
                vol.Required(CONF_LOCAL_KEY): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
