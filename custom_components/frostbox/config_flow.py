"""Set up a FrostBox household from its connection key."""

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import FrostBoxApi, FrostBoxError
from .const import DOMAIN

SCHEMA = vol.Schema({
    vol.Required(CONF_URL): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
    vol.Required(CONF_API_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
})


class FrostBoxConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Connect to a single FrostBox household."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._connect("user", user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._connect("reauth_confirm", user_input)

    async def _connect(self, step, user_input):
        errors = {}
        if user_input is not None:
            try:
                api = FrostBoxApi(
                    async_get_clientsession(self.hass), user_input[CONF_URL], user_input[CONF_API_TOKEN],
                )
                info = await api.request("GET", "connection")
            except ValueError:
                errors[CONF_URL] = "invalid_url"
            except FrostBoxError as error:
                errors["base"] = "invalid_auth" if error.status in (401, 403) else "cannot_connect"
            else:
                data = {CONF_URL: api.url, CONF_API_TOKEN: user_input[CONF_API_TOKEN].strip()}
                await self.async_set_unique_id(info["household_id"])
                if step == "reauth_confirm":
                    self._abort_if_unique_id_mismatch()
                    return self.async_update_reload_and_abort(self._get_reauth_entry(), data=data)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=info["name"], data=data)
        return self.async_show_form(step_id=step, data_schema=SCHEMA, errors=errors)
