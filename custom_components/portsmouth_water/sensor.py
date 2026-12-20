"""Latest daily usage, cost, standing charge, and reading date."""
from datetime import datetime
from decimal import Decimal
from homeassistant.components.sensor import SensorEntity,SensorDeviceClass
from homeassistant.helpers import entity_registry as er
from .const import DOMAIN, DEFAULT_CURRENCY
from .entity import MeterEntity
from .data import usage_value, cost_value
async def async_setup_entry(hass,entry,async_add_entities):
    c=hass.data[DOMAIN][entry.entry_id]
    registry=er.async_get(hass)
    for serial in c.data:
        unique_id=f"{entry.data['account']}_{serial}_daily"
        entity_id=registry.async_get_entity_id("sensor", DOMAIN, unique_id)
        if entity_id and (entity := registry.async_get(entity_id)):
            # Refresh the integration suggestion; explicit sensor display-unit
            # overrides remain in the separate sensor options and take priority.
            private_options=dict(entity.options.get("sensor.private", {}))
            private_options["suggested_unit_of_measurement"]=c.unit
            registry.async_update_entity_options(entity_id, "sensor.private", private_options)
    async_add_entities([cls(c,s) for s in c.data for cls in (DailyUsage,DailyCost,DailyConsumptionCost,DailyStandingCharge,ReadingDate)])
class DailyUsage(MeterEntity,SensorEntity):
    _attr_device_class=SensorDeviceClass.WATER
    def __init__(self,c,s):
        super().__init__(c,s,"daily","Latest daily usage")
        self._attr_native_unit_of_measurement=c.unit
        self._attr_suggested_unit_of_measurement=c.unit
        self._attr_suggested_display_precision=0 if c.unit == "L" else 3
    @property
    def native_value(self): return usage_value(self.latest["value"], self.coordinator.unit) if self.latest else None
    @property
    def extra_state_attributes(self):
        return {
            "reading_date": datetime.fromisoformat(self.latest["start"]).date().isoformat() if self.latest else None,
            "water_dashboard_statistic": self.readings["statistic_id"],
            "hourly_water_dashboard_statistic": self.readings["hourly_statistic_id"],
        }
class DailyCost(MeterEntity,SensorEntity):
    _attr_device_class=SensorDeviceClass.MONETARY
    _attr_suggested_display_precision=2
    def __init__(self,c,s):
        super().__init__(c,s,"daily_cost","Latest daily cost")
        self._attr_native_unit_of_measurement=c.data[s].get("currency", DEFAULT_CURRENCY)
    @property
    def native_value(self):
        amount=cost_value(self.latest, include_standing=True)
        return float(amount) if amount is not None else None
    @property
    def extra_state_attributes(self):
        latest=self.latest or {}
        return {
            "reading_date": datetime.fromisoformat(latest["start"]).date().isoformat() if latest else None,
            "consumption_cost": float(Decimal(latest["consumption_cost"])) if latest.get("consumption_cost") is not None else None,
            "standing_charge": float(Decimal(latest["standing_cost"])) if latest.get("standing_cost") is not None else None,
            "water_dashboard_cost_statistic": self.readings["cost_statistic_id"],
            "hourly_water_dashboard_cost_statistic": self.readings["hourly_cost_statistic_id"],
        }
class DailyConsumptionCost(MeterEntity,SensorEntity):
    _attr_device_class=SensorDeviceClass.MONETARY
    _attr_suggested_display_precision=2
    def __init__(self,c,s):
        super().__init__(c,s,"daily_consumption_cost","Latest daily consumption cost")
        self._attr_native_unit_of_measurement=c.data[s].get("currency", DEFAULT_CURRENCY)
    @property
    def native_value(self):
        amount=cost_value(self.latest, include_standing=False)
        return float(amount) if amount is not None else None
    @property
    def extra_state_attributes(self):
        latest=self.latest or {}
        unit_rate_m3=None
        unit_rate_l=None
        if latest.get("consumption_cost") is not None and latest.get("value") is not None:
            volume=Decimal(latest["value"])
            if volume > 0:
                rate=Decimal(latest["consumption_cost"]) / volume
                unit_rate_m3=round(float(rate), 4)
                unit_rate_l=round(float(rate / Decimal(1000)), 6)
        return {
            "reading_date": datetime.fromisoformat(latest["start"]).date().isoformat() if latest else None,
            "unit_rate_per_m3": unit_rate_m3,
            "unit_rate_per_litre": unit_rate_l,
        }
class DailyStandingCharge(MeterEntity,SensorEntity):
    _attr_device_class=SensorDeviceClass.MONETARY
    _attr_suggested_display_precision=2
    def __init__(self,c,s):
        super().__init__(c,s,"daily_standing_charge","Daily standing charge")
        self._attr_native_unit_of_measurement=c.data[s].get("currency", DEFAULT_CURRENCY)
    @property
    def native_value(self):
        latest=self.latest or {}
        return float(Decimal(latest["standing_cost"])) if latest.get("standing_cost") is not None else None
    @property
    def extra_state_attributes(self):
        return {"reading_date": datetime.fromisoformat(self.latest["start"]).date().isoformat() if self.latest else None}
class ReadingDate(MeterEntity,SensorEntity):
    _attr_device_class=SensorDeviceClass.DATE
    def __init__(self,c,s): super().__init__(c,s,"date","Latest reading date")
    @property
    def native_value(self): return datetime.fromisoformat(self.latest["start"]).date() if self.latest else None
