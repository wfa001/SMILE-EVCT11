"""Validate the manufacturer's dated energy series without filling gaps."""
from datetime import date, timedelta
from math import isclose, isfinite


def energy_window(end):
    return {"dimension": "DAY", "startDate": (end - timedelta(days=6)).isoformat(),
            "endDate": end.isoformat()}


def _number(value):
    try:
        return type(value) in (int, float) and isfinite(value) and value >= 0
    except OverflowError:
        return False


def daily_energy_series(payload, params):
    """Only a complete seven-date series with a matching portal sum is usable."""
    result = {"quality": "unexpected_schema", "value": None, "days": [], "missing_dates": []}
    try:
        start, end = (date.fromisoformat(params[key]) for key in ("startDate", "endDate"))
        if params["dimension"] != "DAY" or end - start != timedelta(days=6):
            return result
    except (KeyError, TypeError, ValueError):
        return result
    dates = [(start + timedelta(days=i)).isoformat() for i in range(7)]
    result.update(start_date=dates[0], end_date=dates[-1])
    if not isinstance(payload, dict):
        return result
    stamps, amounts = payload.get("ts"), payload.get("evCharger")
    if (not isinstance(stamps, list) or not isinstance(amounts, list)
            or len(stamps) != len(amounts) or len(stamps) > 7
            or any(not isinstance(day, str) or day not in dates for day in stamps)
            or len(set(stamps)) != len(stamps)):
        return result
    received = dict(zip(stamps, amounts))
    result["missing_dates"] = [day for day in dates if day not in received]
    for day in dates:
        if day not in received:
            state, value = "missing", None
        else:
            raw = received[day]
            state = "null" if raw is None else "received" if _number(raw) else "invalid"
            value = raw if state == "received" else None
        result["days"].append({"date": day, "state": state, "kwh": value})
    if any(row["state"] == "invalid" for row in result["days"]):
        result["quality"] = "invalid_values"
    elif any(row["state"] != "received" for row in result["days"]):
        result["quality"] = "incomplete"
    else:
        summary = payload.get("summary")
        total = summary.get("evCharger") if isinstance(summary, dict) else None
        if not _number(total):
            result["quality"] = "summary_missing_or_invalid"
        else:
            try:
                matches = isclose(total, sum(amounts), rel_tol=0, abs_tol=0.000001)
            except OverflowError:
                matches = False
            if matches:
                # Use the actual portal total, not a calculated replacement counter.
                result.update(quality="complete", value=total)
            else:
                result["quality"] = "summary_mismatch"
    return result


def model_catalog_shape(payload):
    """Describe the APK's catalog schema, never grant a device capability."""
    valid = (isinstance(payload, list) and len(payload) <= 32 and all(
        isinstance(row, dict) and type(row.get("id")) in (str, int)
        and str(row["id"]).strip() and isinstance(row.get("model"), str)
        and bool(row["model"].strip()) and len(row["model"]) <= 128
        and (row.get("version") is None or isinstance(row["version"], str))
        for row in payload))
    return {"schema_matches_app": bool(valid),
            "candidate_count": len(payload) if valid else None,
            "interpretation": "catalog_only_not_control_permission_or_firmware_version"}
