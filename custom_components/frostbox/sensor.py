"""Small FrostBox summaries and the last successful synchronization."""

from datetime import date, timedelta

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import LAST_SYNC, STOCK_TYPES


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    entities = [FrostBoxSensor(coordinator, entry, LAST_SYNC, "Sidste synkronisering")]
    if "inventory_read" in coordinator.scopes:
        entities.extend(
            FrostBoxSensor(coordinator, entry, key, label)
            for key, label in [
                ("freezer", "Varer i fryser"), ("pantry", "Varer i skab"),
                ("fridge", "Varer i køleskab"), ("expires_soon", "Varer tæt på udløb"),
            ]
        )
    async_add_entities(entities)


class FrostBoxSensor(CoordinatorEntity, SensorEntity):
    """Show synchronization and inventory counts."""

    def __init__(self, coordinator, entry, key, label):
        super().__init__(coordinator)
        self.key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_name = f"FrostBox {entry.title} {label}"
        if key == LAST_SYNC:
            self._attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def available(self):
        return self.coordinator.data is not None if self.key == LAST_SYNC else super().available

    @property
    def extra_state_attributes(self):
        if self.key == LAST_SYNC:
            return {
                "config_entry_id": self.coordinator.config_entry.entry_id,
                "frostbox_online": self.coordinator.last_update_success,
            }
        return None

    @property
    def native_value(self):
        if self.key == LAST_SYNC:
            return self.coordinator.data[LAST_SYNC]
        items = [item for item in self.coordinator.data["inventory"] if item["quantity"] > 0]
        if self.key in STOCK_TYPES:
            return sum(item["stock_type"] == self.key for item in items)
        today = dt_util.now().date()
        until = today + timedelta(days=7)
        return sum(
            today <= date.fromisoformat(item["best_before"]) <= until
            for item in items if item["best_before"]
        )
