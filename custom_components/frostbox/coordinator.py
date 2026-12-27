"""Keep a household's integration data fresh."""

import asyncio
from datetime import timedelta
import logging

from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import FrostBoxError
from .const import DOMAIN, STOCK_TYPES

LOGGER = logging.getLogger(__name__)


class FrostBoxCoordinator(DataUpdateCoordinator):
    """Poll FrostBox and refresh promptly after writes."""

    def __init__(self, hass, entry, api) -> None:
        super().__init__(
            hass, LOGGER, name=DOMAIN, config_entry=entry,
            update_interval=timedelta(seconds=60),
        )
        self.api = api
        self.scopes = frozenset()

    async def _async_setup(self):
        try:
            connection = await self.api.request("GET", "connection")
        except FrostBoxError as error:
            if error.status == 401:
                raise ConfigEntryAuthFailed(str(error)) from error
            raise UpdateFailed(str(error)) from error
        self.scopes = frozenset(connection["scopes"])

    async def _async_update_data(self):
        try:
            locations, inventory, shopping = await asyncio.gather(
                self._locations(), self._inventory(), self._shopping(),
            )
        except FrostBoxError as error:
            if error.status == 401:
                raise ConfigEntryAuthFailed(str(error)) from error
            raise UpdateFailed(str(error)) from error
        return {
            "locations": locations, "inventory": inventory, "shopping": shopping,
            "last_sync": dt_util.utcnow(),
        }

    async def _locations(self):
        if "inventory_read" not in self.scopes:
            return []
        return (await self.api.request("GET", "storage-locations"))["locations"]

    async def _inventory(self):
        if "inventory_read" not in self.scopes:
            return []
        groups = await asyncio.gather(
            *(self.api.pages("inventory", stock_type=kind) for kind in STOCK_TYPES),
        )
        return [item for group in groups for item in group]

    async def _shopping(self):
        if "shopping_read" not in self.scopes:
            return {}
        lists = (await self.api.request("GET", "shopping-lists"))["lists"]
        # Limit the concurrent list fetches for larger households.
        semaphore = asyncio.Semaphore(4)

        async def fetch(item):
            async with semaphore:
                return await self.api.pages(f"shopping-lists/{item['id']}/items")

        results = await asyncio.gather(*(fetch(item) for item in lists))
        return {
            item["id"]: {"name": item["name"], "items": rows}
            for item, rows in zip(lists, results, strict=True)
        }

    async def mutate(self, scope, method, path, body, request_id=None):
        if not self.last_update_success:
            raise HomeAssistantError("FrostBox er utilgængelig.")
        if scope not in self.scopes:
            raise HomeAssistantError("Forbindelsen mangler skriverettighed til handlingen.")
        try:
            result = await self.api.request(method, path, body=body, request_id=request_id)
        except FrostBoxError as error:
            if error.status in (401, 403, 404, 409, 503):
                await self.async_refresh()
            raise HomeAssistantError(str(error)) from error
        await self.async_refresh()
        return result
