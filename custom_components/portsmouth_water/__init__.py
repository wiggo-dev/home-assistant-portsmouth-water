"""Portsmouth Water consumption and historical statistics."""
from datetime import timedelta
import logging
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_add_external_statistics, async_update_statistics_metadata
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import slugify
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .api import Client, AuthError, ApiError
from .const import (
    DOMAIN,
    PLATFORMS,
    CONF_UNIT,
    DEFAULT_UNIT,
    CONF_INCLUDE_STANDING_CHARGE,
    DEFAULT_INCLUDE_STANDING_CHARGE,
    CONF_WASTEWATER_UNIT_RATE,
    DEFAULT_WASTEWATER_UNIT_RATE,
    CONF_WASTEWATER_RETURN_PERCENT,
    DEFAULT_WASTEWATER_RETURN_PERCENT,
    CONF_WASTEWATER_STANDING_CHARGE,
    DEFAULT_WASTEWATER_STANDING_CHARGE,
    DEFAULT_CURRENCY,
)
from .data import normalize, cumulative, cumulative_cost, cumulative_wastewater_cost

_LOGGER=logging.getLogger(__name__)
class Coordinator(DataUpdateCoordinator):
    def __init__(self,hass,entry):
        super().__init__(hass,_LOGGER,name="Portsmouth Water",update_interval=timedelta(hours=6),config_entry=entry)
        self.entry=entry
        self.api=Client(async_get_clientsession(hass),entry.data.get("refresh_token"),email=entry.data.get("email"),password=entry.data.get("password"))
        self.store=Store(hass,1,f"{DOMAIN}.{entry.entry_id}.readings")
        self.hourly_store=Store(hass,1,f"{DOMAIN}.{entry.entry_id}.hourly")
        self.history={}
        self.hourly_history={}
        self.unit=entry.options.get(CONF_UNIT, DEFAULT_UNIT)
        self.include_standing_charge=entry.options.get(CONF_INCLUDE_STANDING_CHARGE, DEFAULT_INCLUDE_STANDING_CHARGE)
        self.wastewater_unit_rate=entry.options.get(CONF_WASTEWATER_UNIT_RATE, DEFAULT_WASTEWATER_UNIT_RATE)
        self.wastewater_return_percent=entry.options.get(CONF_WASTEWATER_RETURN_PERCENT, DEFAULT_WASTEWATER_RETURN_PERCENT)
        self.wastewater_standing_charge=entry.options.get(CONF_WASTEWATER_STANDING_CHARGE, DEFAULT_WASTEWATER_STANDING_CHARGE)
    @property
    def wastewater_enabled(self):
        return bool(self.wastewater_unit_rate or self.wastewater_standing_charge)
    def _import_volume_statistics(self, statistic_id, name, history):
        rows=cumulative(history, self.unit)
        if rows:
            # Canonical history is kept in cubic metres; rewrite all retained
            # statistics in the selected unit after updating their metadata.
            async_update_statistics_metadata(self.hass, statistic_id, new_unit_class="volume", new_unit_of_measurement=self.unit)
            async_add_external_statistics(self.hass,{"mean_type":StatisticMeanType.NONE,"has_sum":True,"name":name,"source":DOMAIN,"statistic_id":statistic_id,"unit_class":"volume","unit_of_measurement":self.unit},rows)
    def _import_cost_statistics(self, statistic_id, name, history, currency, hourly=False, include_wastewater=True):
        rows=cumulative_cost(
            history,
            include_standing=self.include_standing_charge,
            wastewater_unit_rate=self.wastewater_unit_rate if include_wastewater else 0,
            wastewater_return_percent=self.wastewater_return_percent,
            wastewater_standing_charge=self.wastewater_standing_charge if include_wastewater else 0,
            hourly=hourly,
        )
        if rows:
            async_update_statistics_metadata(self.hass, statistic_id, new_unit_class=None, new_unit_of_measurement=currency)
            async_add_external_statistics(self.hass,{"mean_type":StatisticMeanType.NONE,"has_sum":True,"name":name,"source":DOMAIN,"statistic_id":statistic_id,"unit_class":None,"unit_of_measurement":currency},rows)
    def _import_wastewater_cost_statistics(self, statistic_id, name, history, currency, hourly=False):
        rows=cumulative_wastewater_cost(
            history,
            unit_rate=self.wastewater_unit_rate,
            return_percent=self.wastewater_return_percent,
            standing_charge=self.wastewater_standing_charge,
            include_standing=self.include_standing_charge,
            hourly=hourly,
        )
        if rows:
            async_update_statistics_metadata(self.hass, statistic_id, new_unit_class=None, new_unit_of_measurement=currency)
            async_add_external_statistics(self.hass,{"mean_type":StatisticMeanType.NONE,"has_sum":True,"name":name,"source":DOMAIN,"statistic_id":statistic_id,"unit_class":None,"unit_of_measurement":currency},rows)
    async def _async_update_data(self):
        try:
            await self.api.login()
            if self.api.refresh_token != self.entry.data["refresh_token"]:
                self.hass.config_entries.async_update_entry(self.entry,data={**self.entry.data,"refresh_token":self.api.refresh_token})
            meters=await self.api.meters(self.entry.data["account"])
            if not meters: raise ApiError("No active smart meter")
            result={}
            account=self.entry.data["account"]
            for meter in meters:
                serial=meter["serialNumber"]
                daily=normalize(await self.api.readings(account,meter,"DAY_INTERVAL"))
                history=self.history.setdefault(serial,{})
                history.update(daily)
                currency=next((r["currency"] for r in reversed(list(history.values())) if r.get("currency")), DEFAULT_CURRENCY)
                statistic_id=f"{DOMAIN}:{slugify(account + '_' + serial + '_usage')}"
                cost_statistic_id=f"{DOMAIN}:{slugify(account + '_' + serial + '_cost')}"
                supply_cost_statistic_id=f"{DOMAIN}:{slugify(account + '_' + serial + '_supply_cost')}"
                wastewater_cost_statistic_id=f"{DOMAIN}:{slugify(account + '_' + serial + '_wastewater_cost')}"
                self._import_volume_statistics(statistic_id, f"Portsmouth Water {serial} usage", history)
                self._import_cost_statistics(cost_statistic_id, f"Portsmouth Water {serial} cost", history, currency)
                if self.wastewater_enabled:
                    self._import_cost_statistics(supply_cost_statistic_id, f"Portsmouth Water {serial} supply cost", history, currency, include_wastewater=False)
                    self._import_wastewater_cost_statistics(wastewater_cost_statistic_id, f"Portsmouth Water {serial} wastewater cost", history, currency)
                hourly={}
                hourly_statistic_id=f"{DOMAIN}:{slugify(account + '_' + serial + '_hourly_usage')}"
                hourly_cost_statistic_id=f"{DOMAIN}:{slugify(account + '_' + serial + '_hourly_cost')}"
                try:
                    hourly=normalize(await self.api.readings(account,meter,"HOUR_INTERVAL"), hourly=True)
                    hourly_history=self.hourly_history.setdefault(serial,{})
                    hourly_history.update(hourly)
                    self._import_volume_statistics(hourly_statistic_id, f"Portsmouth Water {serial} hourly usage", hourly_history)
                    self._import_cost_statistics(hourly_cost_statistic_id, f"Portsmouth Water {serial} hourly cost", hourly_history, currency, hourly=True)
                except (ApiError, ValueError) as err:
                    _LOGGER.warning("Skipping hourly Portsmouth Water readings for %s: %s", serial, err)
                result[serial]={
                    "meter": meter,
                    "daily": daily,
                    "hourly": hourly,
                    "currency": currency,
                    "statistic_id": statistic_id,
                    "cost_statistic_id": cost_statistic_id,
                    "supply_cost_statistic_id": supply_cost_statistic_id,
                    "wastewater_cost_statistic_id": wastewater_cost_statistic_id,
                    "hourly_statistic_id": hourly_statistic_id,
                    "hourly_cost_statistic_id": hourly_cost_statistic_id,
                }
            await self.store.async_save(self.history)
            await self.hourly_store.async_save(self.hourly_history)
            return result
        except AuthError as err:
            raise ConfigEntryAuthFailed("Please sign in to Portsmouth Water again") from err
        except (ApiError,ValueError,KeyError) as err:
            raise UpdateFailed(str(err)) from err

async def async_setup_entry(hass,entry):
    coordinator=Coordinator(hass,entry)
    coordinator.history=await coordinator.store.async_load() or {}
    coordinator.hourly_history=await coordinator.hourly_store.async_load() or {}
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN,{})[entry.entry_id]=coordinator
    await hass.config_entries.async_forward_entry_setups(entry,PLATFORMS)
    return True
async def async_unload_entry(hass,entry):
    if await hass.config_entries.async_unload_platforms(entry,PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
        return True
    return False
