"""Bronnen kiezen bij de installatie, en later wijzigen."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector
import voluptuous as vol

from . import const as c

VERPLICHT = {
    c.CONF_EXPORT: "sensor",
    c.CONF_IMPORT: "sensor",
    c.CONF_P1: "sensor",
    c.CONF_LIMIET: "number",
    c.CONF_SCHAKELAAR: "switch",
}
OPTIONEEL = {
    c.CONF_PRIJSLIJST: "sensor",
    c.CONF_PRODUCTIE: "sensor",
    c.CONF_ACCU_SOC: "sensor",
    c.CONF_ACCU_VERMOGEN: "sensor",
    c.CONF_ACCU_MAXIMUM: "number",
    c.CONF_ACCU_MODUS: "select",
    c.CONF_ACCU_OPDRACHT: "sensor",
}


def _kies(domein: str) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domein))


def _schema(nu: dict[str, Any]) -> vol.Schema:
    def voorstel(k: str) -> dict[str, Any]:
        return {"suggested_value": nu.get(k)}

    return vol.Schema(
        {
            **{
                vol.Required(k, description=voorstel(k)): _kies(d)
                for k, d in VERPLICHT.items()
            },
            **{
                vol.Optional(k, description=voorstel(k)): _kies(d)
                for k, d in OPTIONEEL.items()
            },
            vol.Optional(
                c.CONF_MELDING, description=voorstel(c.CONF_MELDING)
            ): selector.TextSelector(),
        }
    )


class PVpilotConfigFlow(ConfigFlow, domain=c.DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=c.NAAM, data=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PVpilotOptionsFlow()


class PVpilotOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            # Leeggemaakte velden vastleggen, anders komt de oude waarde terug.
            leeg = dict.fromkeys((*OPTIONEEL, c.CONF_MELDING))
            return self.async_create_entry(data={**leeg, **user_input})
        nu = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_schema(nu))
