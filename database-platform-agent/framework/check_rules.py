"""Small validation helpers for fixture-based checks."""
import math


def ratio(data, used_key, limit_key):
    used, limit, threshold = data.get(used_key), data.get(limit_key), data.get("risk_ratio")
    if not all(type(x) in (int, float) and math.isfinite(x) for x in (used, limit, threshold)):
        return "unknown", {}, "missing_or_invalid_capacity"
    if used < 0 or limit <= 0 or not 0 < threshold <= 1:
        return "unknown", {}, "missing_or_invalid_capacity"
    obs = {used_key: used, limit_key: limit, "risk_ratio": threshold}
    return ("supported" if used / limit >= threshold else "refuted"), obs, "rule_evaluated"


def number_above(data, value_key, threshold_key):
    value, threshold = data.get(value_key), data.get(threshold_key)
    if not all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in (value, threshold)):
        return "unknown", {}, "missing_or_invalid_threshold_or_value"
    return ("supported" if value > threshold else "refuted"), {value_key: value, threshold_key: threshold}, "rule_evaluated"


def enum_state(data, field, abnormal, normal):
    value = data.get(field)
    if value in abnormal:
        return "supported", {field: value}, "rule_evaluated"
    if value in normal:
        return "refuted", {field: value}, "rule_evaluated"
    return "unknown", {}, "unknown_or_missing_state"
