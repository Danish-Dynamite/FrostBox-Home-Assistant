"""FrostBox integration for Home Assistant."""

from pathlib import Path

import voluptuous as vol

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_API_TOKEN, CONF_URL, Platform
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service

from .api import FrostBoxApi, FrostBoxError
from .const import DOMAIN, LAST_SYNC
from .coordinator import FrostBoxCoordinator

PLATFORMS = (Platform.SENSOR, Platform.TODO)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
STATIC_URL = "/frostbox-assets"
SCRIPT_URL = f"{STATIC_URL}/frostbox-inventory.js"
BASE = {
    vol.Optional("config_entry_id"): cv.string,
    vol.Optional("request_id"): vol.Match(r"^[A-Za-z0-9_-]{1,200}$"),
    vol.Required("quantity"): vol.All(vol.Coerce(float), vol.Range(min=0, min_included=False, max=1e9)),
}
ADD_SCHEMA = vol.Schema({
    **BASE, vol.Required("location_id"): cv.string, vol.Optional("name"): cv.string,
    vol.Optional("product_id"): cv.string, vol.Optional("unit"): cv.string,
    vol.Optional("best_before"): cv.string, vol.Optional("frozen_on"): cv.string,
})
REMOVE_SCHEMA = vol.Schema({
    **BASE, vol.Required("item_id"): vol.Match(r"^(freezer|pantry|fridge)\.[A-Za-z0-9_-]{1,200}$"),
    vol.Required("version"): cv.string, vol.Required("reason"): cv.string,
})


def _coordinator(hass, entry_id):
    entries = [
        entry for entry in hass.config_entries.async_entries(DOMAIN)
        if getattr(entry, "runtime_data", None) is not None
        and (entry_id is None or entry.entry_id == entry_id)
    ]
    if len(entries) != 1:
        raise HomeAssistantError("Vælg en aktiv FrostBox-forbindelse.")
    return entries[0].runtime_data


async def async_setup(hass, config):
    hass.data[DOMAIN] = set()
    await hass.http.async_register_static_paths([
        StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), False),
    ])

    async def inventory_action(call):
        body = dict(call.data)
        coordinator = _coordinator(hass, body.pop("config_entry_id", None))
        request_id = body.pop("request_id", None)
        if call.service == "add_inventory":
            result = await coordinator.mutate("inventory_add", "POST", "inventory/add", body, request_id)
        else:
            path = f"inventory/{body.pop('item_id')}/remove"
            result = await coordinator.mutate("inventory_remove", "POST", path, body, request_id)
        return result if call.return_response else None

    for service, schema in (("add_inventory", ADD_SCHEMA), ("remove_inventory", REMOVE_SCHEMA)):
        async_register_admin_service(hass, DOMAIN, service, inventory_action, schema, SupportsResponse.OPTIONAL)
    websocket_api.async_register_command(hass, websocket_inventory)
    websocket_api.async_register_command(hass, websocket_products)
    return True


async def async_setup_entry(hass, entry):
    api = FrostBoxApi(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_API_TOKEN])
    coordinator = FrostBoxCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if "inventory_read" in coordinator.scopes:
        card_entries = hass.data[DOMAIN]
        if not card_entries:
            add_extra_js_url(hass, SCRIPT_URL)
        card_entries.add(entry.entry_id)
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        entry.runtime_data = None
        card_entries = hass.data[DOMAIN]
        if entry.entry_id in card_entries:
            card_entries.remove(entry.entry_id)
            if not card_entries:
                remove_extra_js_url(hass, SCRIPT_URL)
        return True
    return False


def _read_access(hass, connection, msg):
    coordinator = _coordinator(hass, msg.get("config_entry_id"))
    entry_id = coordinator.config_entry.entry_id
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry_id}_{LAST_SYNC}")
    if "inventory_read" not in coordinator.scopes or not entity_id or not (
        connection.user.is_admin or connection.user.permissions.check_entity(entity_id, POLICY_READ)
    ):
        raise HomeAssistantError("Du har ikke læseadgang til FrostBox-lageret.")
    return coordinator


@websocket_api.websocket_command({
    vol.Required("type"): "frostbox/inventory",
    vol.Optional("config_entry_id"): str,
})
@websocket_api.async_response
async def websocket_inventory(hass, connection, msg):
    try:
        coordinator = _read_access(hass, connection, msg)
    except HomeAssistantError as error:
        connection.send_error(msg["id"], "frostbox_access", str(error))
        return
    data = coordinator.data
    connection.send_result(msg["id"], {
        "config_entry_id": coordinator.config_entry.entry_id,
        "online": coordinator.last_update_success,
        "last_sync": data[LAST_SYNC].isoformat(),
        "locations": data["locations"], "items": data["inventory"],
        "can_add": connection.user.is_admin and "inventory_add" in coordinator.scopes,
        "can_remove": connection.user.is_admin and "inventory_remove" in coordinator.scopes,
    })


@websocket_api.websocket_command({
    vol.Required("type"): "frostbox/products",
    vol.Optional("config_entry_id"): str,
    vol.Required("query"): vol.All(str, vol.Length(min=1, max=250)),
})
@websocket_api.async_response
async def websocket_products(hass, connection, msg):
    try:
        coordinator = _read_access(hass, connection, msg)
        products = await coordinator.api.request("GET", "products", params={"query": msg["query"]})
    except (HomeAssistantError, FrostBoxError) as error:
        connection.send_error(msg["id"], "frostbox_products", str(error))
        return
    connection.send_result(msg["id"], products)
