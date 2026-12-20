"""Validate real meter readings and keep their original timestamps."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
import math

def _extract_costs(node):
    """Extract consumption and standing charge costs in major currency units (e.g. GBP)."""
    statistics = (node.get("metaData") or {}).get("statistics") or []
    consumption = Decimal(0)
    standing = Decimal(0)
    has_consumption = False
    has_standing = False
    currency = None
    for stat in statistics:
        kind = stat.get("type")
        if kind not in {"CONSUMPTION_COST", "STANDING_CHARGE_COST"}:
            continue
        cost = stat.get("costInclTax") or {}
        raw = cost.get("estimatedAmount")
        if raw is None:
            continue
        try:
            # Kraken returns estimatedAmount in minor currency units (pence for GBP).
            amount = Decimal(str(raw)) / Decimal(100)
        except InvalidOperation as err:
            raise ValueError("Invalid water cost") from err
        if not math.isfinite(amount) or amount < 0:
            raise ValueError("Invalid water cost")
        if cost.get("costCurrency"):
            currency = cost["costCurrency"]
        if kind == "CONSUMPTION_COST":
            consumption += amount
            has_consumption = True
        else:
            standing += amount
            has_standing = True
    if not (has_consumption or has_standing):
        return {}
    result = {"currency": currency or "GBP"}
    if has_consumption:
        result["consumption_cost"] = str(consumption)
    if has_standing:
        result["standing_cost"] = str(standing)
    result["total_cost"] = str(consumption + standing)
    return result

def normalize(nodes, hourly=False, now=None):
    now = now or datetime.now(timezone.utc)
    output = {}
    for node in nodes:
        if node.get("source") != "Amphio" or not node.get("startAt") or not node.get("endAt"):
            continue
        start = datetime.fromisoformat(node["startAt"])
        end = datetime.fromisoformat(node["endAt"])
        if start.tzinfo is None or end.tzinfo is None or end > now or end <= start:
            continue
        if not hourly and (start.hour or start.minute or start.second or end.hour or end.minute or end.second or not 23*3600 <= (end-start).total_seconds() <= 25*3600):
            continue
        if hourly and ((end-start).total_seconds() != 3600 or start.minute or start.second or start.microsecond):
            continue
        unit=node["unit"].lower()
        if unit not in {"m3", "l"}:
            raise ValueError("Unsupported water unit")
        value=Decimal(str(node["value"]))/(1000 if unit == "l" else 1)
        if not math.isfinite(value) or value < 0:
            raise ValueError("Invalid water consumption")
        key=str(int(start.timestamp()))
        record = {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "value": str(value),
            "leak": any(e["label"]=="LEAK" and e["value"]=="true" for e in (node.get("metaData") or {}).get("extras") or []),
        }
        record.update(_extract_costs(node))
        output[key] = record
    return output

def usage_value(value, unit="L"):
    """Convert canonical cubic metres to the configured volume unit."""
    if unit not in {"L", "m³"}:
        raise ValueError("Unsupported display unit")
    return float(Decimal(str(value)) * (1000 if unit == "L" else 1))

def wastewater_cost_value(
    row,
    unit_rate=0,
    return_percent=92.5,
    standing_charge=0,
    include_standing=True,
    hourly=False,
):
    """Calculate optional sewerage/wastewater cost from metered volume in major currency units."""
    if not row or row.get("value") is None:
        return None
    rate = Decimal(str(unit_rate or 0))
    ret = Decimal(str(return_percent if return_percent is not None else 92.5))
    standing_daily = Decimal(str(standing_charge or 0))
    if rate <= 0 and (not include_standing or standing_daily <= 0):
        return None
    if rate < 0 or standing_daily < 0 or ret < 0 or ret > 100:
        raise ValueError("Invalid wastewater tariff configuration")
    volume = Decimal(str(row["value"]))
    volumetric = volume * (ret / Decimal(100)) * rate
    standing = (standing_daily / Decimal(24) if hourly else standing_daily) if include_standing else Decimal(0)
    return volumetric + standing

def cost_value(
    row,
    include_standing=True,
    wastewater_unit_rate=0,
    wastewater_return_percent=92.5,
    wastewater_standing_charge=0,
    hourly=False,
):
    """Return the interval cost in major currency units, or None if unavailable."""
    if not row:
        return None
    if include_standing:
        raw = row.get("total_cost")
    else:
        raw = row.get("consumption_cost")
    if raw is None:
        return None
    total = Decimal(str(raw))
    waste = wastewater_cost_value(
        row,
        unit_rate=wastewater_unit_rate,
        return_percent=wastewater_return_percent,
        standing_charge=wastewater_standing_charge,
        include_standing=include_standing,
        hourly=hourly,
    )
    if waste is not None:
        total += waste
    return total

def cumulative(history, unit="m³"):
    total=Decimal(0)
    result=[]
    if history:
        first=history[min(history,key=int)]
        result.append({"start":datetime.fromisoformat(first["end"])-timedelta(hours=2),"state":0.0,"sum":0.0})
    for key in sorted(history,key=int):
        row=history[key]
        total+=Decimal(row["value"])
        result.append({"start":datetime.fromisoformat(row["end"])-timedelta(hours=1),"state":usage_value(row["value"], unit),"sum":usage_value(total, unit)})
    return result

def cumulative_cost(
    history,
    include_standing=True,
    wastewater_unit_rate=0,
    wastewater_return_percent=92.5,
    wastewater_standing_charge=0,
    hourly=False,
):
    """Build cumulative monetary external statistics from retained history."""
    rows = [
        (
            key,
            history[key],
            cost_value(
                history[key],
                include_standing=include_standing,
                wastewater_unit_rate=wastewater_unit_rate,
                wastewater_return_percent=wastewater_return_percent,
                wastewater_standing_charge=wastewater_standing_charge,
                hourly=hourly,
            ),
        )
        for key in sorted(history, key=int)
    ]
    rows = [(key, row, amount) for key, row, amount in rows if amount is not None]
    if not rows:
        return []
    total = Decimal(0)
    result = [{"start": datetime.fromisoformat(rows[0][1]["end"]) - timedelta(hours=2), "state": 0.0, "sum": 0.0}]
    for _, row, amount in rows:
        total += amount
        result.append({"start": datetime.fromisoformat(row["end"]) - timedelta(hours=1), "state": float(amount), "sum": float(total)})
    return result

def cumulative_wastewater_cost(
    history,
    unit_rate=0,
    return_percent=92.5,
    standing_charge=0,
    include_standing=True,
    hourly=False,
):
    """Build cumulative wastewater-only monetary external statistics from retained history."""
    rows = [
        (
            key,
            history[key],
            wastewater_cost_value(
                history[key],
                unit_rate=unit_rate,
                return_percent=return_percent,
                standing_charge=standing_charge,
                include_standing=include_standing,
                hourly=hourly,
            ),
        )
        for key in sorted(history, key=int)
    ]
    rows = [(key, row, amount) for key, row, amount in rows if amount is not None]
    if not rows:
        return []
    total = Decimal(0)
    result = [{"start": datetime.fromisoformat(rows[0][1]["end"]) - timedelta(hours=2), "state": 0.0, "sum": 0.0}]
    for _, row, amount in rows:
        total += amount
        result.append({"start": datetime.fromisoformat(row["end"]) - timedelta(hours=1), "state": float(amount), "sum": float(total)})
    return result
