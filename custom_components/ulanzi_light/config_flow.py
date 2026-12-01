"""Config flow for Ulanzi lights."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import (
    CONF_POLL_INTERVAL,
    CONF_TARGET_BRIGHTNESS,
    CONF_TARGET_TEMPERATURE,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    MAX_POLL_INTERVAL,
)

# With passive scanning Home Assistant often never sees the light's name
# (it is in the scan response), so the manufacturer id is matched as well.
MANUFACTURER_ID = 0xFF0F


def _is_ulanzi(info: BluetoothServiceInfoBleak) -> bool:
    return (info.name or "").lower().startswith("ulanzi") or (
        MANUFACTURER_ID in info.manufacturer_data
    )


def _title(address: str, name: str | None = None) -> str:
    if name and name.lower().startswith("ulanzi"):
        return name
    return f"Ulanzi Light ({address.replace(':', '')[-4:]})"


class UlanziConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._discovery: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, str] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return UlanziOptionsFlow()

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._discovery = discovery_info
        self.context["title_placeholders"] = {
            "name": _title(discovery_info.address, discovery_info.name)
        }
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._discovery is not None
        title = _title(self._discovery.address, self._discovery.name)
        if user_input is not None:
            return self.async_create_entry(
                title=title, data={CONF_ADDRESS: self._discovery.address}
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm", description_placeholders={"name": title}
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=self._discovered.get(address, _title(address)),
                data={CONF_ADDRESS: address},
            )

        configured = self._async_current_ids()
        for info in async_discovered_service_info(self.hass, connectable=True):
            if info.address in configured or info.address in self._discovered:
                continue
            if _is_ulanzi(info):
                self._discovered[info.address] = _title(info.address, info.name)

        if self._discovered:
            selector: Any = vol.In(
                {a: f"{n} ({a})" for a, n in self._discovered.items()}
            )
        else:
            # Nothing recognised: let the user type the Bluetooth address.
            selector = str
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): selector}),
        )


class UlanziOptionsFlow(OptionsFlow):
    """State read interval and the dawn scene's target helpers."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_POLL_INTERVAL: int(user_input[CONF_POLL_INTERVAL]),
                    CONF_TARGET_BRIGHTNESS: user_input.get(CONF_TARGET_BRIGHTNESS),
                    CONF_TARGET_TEMPERATURE: user_input.get(
                        CONF_TARGET_TEMPERATURE
                    ),
                }
            )
        current = self.config_entry.options.get(
            CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
        )
        return self.async_show_form(
            step_id="init",
            description=(
                "Leave a target helper empty to use the built-in default "
                "(dawn ends at 100 % / 4500 K). The helper is read when the "
                "scene starts: a brightness or colour temperature given in "
                "the service call itself always wins."
            ),
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_POLL_INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=0,
                            max=MAX_POLL_INTERVAL,
                            step=1,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                    vol.Optional(
                        CONF_TARGET_BRIGHTNESS,
                        default=self.config_entry.options.get(
                            CONF_TARGET_BRIGHTNESS
                        ),
                    ): EntitySelector(EntitySelectorConfig(domain="input_number")),
                    vol.Optional(
                        CONF_TARGET_TEMPERATURE,
                        default=self.config_entry.options.get(
                            CONF_TARGET_TEMPERATURE
                        ),
                    ): EntitySelector(EntitySelectorConfig(domain="input_number")),
                }
            ),
        )
