"""MongoDB example rules; observations and thresholds are supplied by tools."""
from check_rules import enum_state, number_above, ratio


def evaluate(check, data):
    if check == "connections":
        return ratio(data, "current", "effective_limit")
    if check == "replica_health":
        return enum_state(data, "replica_state", {"unhealthy"}, {"healthy"})
    if check == "operation_latency":
        return number_above(data, "latency_ms", "latency_limit_ms")
    return "unknown", {}, "unsupported_check"
