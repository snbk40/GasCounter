"""Config flow for the GasCounter integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_COUNTER_ENTITY,
    CONF_KWH_PER_M3,
    CONF_M3_PER_PULSE,
    CONF_PRICE_PER_KWH,
    COUNTER_DOMAINS,
    DEFAULT_KWH_PER_M3,
    DEFAULT_M3_PER_PULSE,
    DEFAULT_NAME,
    DEFAULT_PRICE_PER_KWH,
    DOMAIN,
)


def _number(unit: str, step: float | str = "any") -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            step=step,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


def _settings_schema(hass: HomeAssistant, defaults: dict[str, Any]) -> dict[Any, Any]:
    """Schema fields shared by the setup and options steps."""
    currency = hass.config.currency
    return {
        vol.Required(
            CONF_COUNTER_ENTITY, default=defaults.get(CONF_COUNTER_ENTITY, vol.UNDEFINED)
        ): selector.EntitySelector(selector.EntitySelectorConfig(domain=COUNTER_DOMAINS)),
        vol.Required(
            CONF_PRICE_PER_KWH,
            default=defaults.get(CONF_PRICE_PER_KWH, DEFAULT_PRICE_PER_KWH),
        ): _number(f"{currency}/kWh"),
        vol.Required(
            CONF_KWH_PER_M3, default=defaults.get(CONF_KWH_PER_M3, DEFAULT_KWH_PER_M3)
        ): _number("kWh/m³"),
        vol.Required(
            CONF_M3_PER_PULSE,
            default=defaults.get(CONF_M3_PER_PULSE, DEFAULT_M3_PER_PULSE),
        ): _number("m³"),
    }


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if user_input[CONF_KWH_PER_M3] <= 0:
        errors[CONF_KWH_PER_M3] = "must_be_positive"
    if user_input[CONF_M3_PER_PULSE] <= 0:
        errors[CONF_M3_PER_PULSE] = "must_be_positive"
    return errors


class GasCounterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial setup of a GasCounter."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the counter entity and the conversion factors."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                await self.async_set_unique_id(user_input[CONF_COUNTER_ENTITY])
                self._abort_if_unique_id_configured()
                name = user_input.pop(CONF_NAME)
                return self.async_create_entry(title=name, data=user_input)

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)): (
                    selector.TextSelector()
                ),
                **_settings_schema(self.hass, defaults),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> GasCounterOptionsFlow:
        """Return the options flow."""
        return GasCounterOptionsFlow()


class GasCounterOptionsFlow(OptionsFlow):
    """Change the counter entity, price and conversion factors later."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the settings form."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(data=user_input)

        defaults = user_input or {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_settings_schema(self.hass, defaults)),
            errors=errors,
        )
