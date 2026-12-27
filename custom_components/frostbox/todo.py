"""Expose FrostBox shopping lists as native Home Assistant to-do lists."""

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    known = set()

    @callback
    def add_lists():
        new = [key for key in coordinator.data["shopping"] if key not in known]
        known.update(new)
        if new:
            async_add_entities([FrostBoxTodo(coordinator, key) for key in new])

    add_lists()
    entry.async_on_unload(coordinator.async_add_listener(add_lists))


class FrostBoxTodo(CoordinatorEntity, TodoListEntity):
    """Keep the original FrostBox item IDs in the Home Assistant list."""

    def __init__(self, coordinator, list_id):
        super().__init__(coordinator)
        self.list_id = list_id
        self.path = f"shopping-lists/{list_id}/items"
        self._attr_name = f"FrostBox {coordinator.data['shopping'][list_id]['name']}"
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{list_id}"
        self._attr_supported_features = TodoListEntityFeature(0)
        for scope, feature in (
            ("shopping_add", TodoListEntityFeature.CREATE_TODO_ITEM),
            ("shopping_update", TodoListEntityFeature.UPDATE_TODO_ITEM),
            ("shopping_delete", TodoListEntityFeature.DELETE_TODO_ITEM),
        ):
            if scope in coordinator.scopes:
                self._attr_supported_features |= feature

    @property
    def available(self):
        return super().available and self.list_id in self.coordinator.data["shopping"]

    @property
    def todo_items(self):
        items = self.coordinator.data["shopping"].get(self.list_id, {}).get("items", [])
        return [
            TodoItem(
                uid=item["id"], summary=item["name"],
                status=TodoItemStatus.COMPLETED if item["completed"] else TodoItemStatus.NEEDS_ACTION,
                description=f"{item['quantity']:g} {item['unit']}",
            )
            for item in items
        ]

    def _item(self, uid):
        for item in self.coordinator.data["shopping"].get(self.list_id, {}).get("items", []):
            if item["id"] == uid:
                return item
        raise HomeAssistantError("Varen findes ikke længere på FrostBox-listen.")

    async def async_create_todo_item(self, item):
        await self.coordinator.mutate("shopping_add", "POST", self.path, {"name": item.summary})

    async def async_update_todo_item(self, item):
        current = self._item(item.uid)
        if item.summary is not None and item.summary != current["name"]:
            raise HomeAssistantError("Varenavne ændres i FrostBox.")
        if item.status is not None:
            await self.coordinator.mutate(
                "shopping_update", "PATCH", f"{self.path}/{item.uid}",
                {"completed": item.status == TodoItemStatus.COMPLETED, "version": current["version"]},
            )

    async def async_delete_todo_items(self, uids):
        for uid in uids:
            current = self._item(uid)
            await self.coordinator.mutate(
                "shopping_delete", "DELETE", f"{self.path}/{uid}", {"version": current["version"]},
            )
