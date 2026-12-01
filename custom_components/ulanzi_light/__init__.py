"""Ulanzi Bluetooth lights."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_TARGET_BRIGHTNESS,
    CONF_TARGET_TEMPERATURE,
    DOMAIN,
)
from .device import UlanziDevice
from .scenes import async_setup_scenes

PLATFORMS = [Platform.LIGHT]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the dawn/dusk/plant scene services once at startup."""
    hass.data.setdefault(DOMAIN, {})
    await async_setup_scenes(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    device = UlanziDevice(hass, entry.data[CONF_ADDRESS], entry.title)
    device.target_brightness_entity = entry.options.get(CONF_TARGET_BRIGHTNESS)
    device.target_temperature_entity = entry.options.get(CONF_TARGET_TEMPERATURE)
    entry.runtime_data = device
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Options are read when the light is set up, so set it up again."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.disconnect()
    return unloaded
