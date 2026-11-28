"""Oracle example rules require deployment-scoped, time-covered observations."""
from check_rules import enum_state, number_above, ratio


def evaluate(check, data):
    if check == "availability":
        return enum_state(data, "availability_state", {"unavailable"}, {"available"})
    if check == "resource_pressure":
        return ratio(data, "utilization", "effective_limit")
    if check == "blocking":
        return number_above(data, "blocked_sessions", "blocked_limit")
    if check == "data_guard":
        if data.get("role") != "standby" or data.get("data_fresh") is not True:
            return "unknown", {}, "standby_role_or_fresh_data_required"
        return number_above(data, "lag_seconds", "lag_limit_seconds")
    return "unknown", {}, "unsupported_check"
