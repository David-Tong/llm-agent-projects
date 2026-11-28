"""PostgreSQL example rules use historical coverage supplied by adapters."""
from check_rules import enum_state, number_above, ratio


def evaluate(check, data):
    if check == "connection_pressure":
        return ratio(data, "connections", "effective_limit")
    if check == "blocking":
        return number_above(data, "blocked_sessions", "blocked_limit")
    if check == "replication":
        return enum_state(data, "replication_state", {"unhealthy"}, {"healthy"})
    return "unknown", {}, "unsupported_check"
