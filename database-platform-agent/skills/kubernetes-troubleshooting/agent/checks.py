"""Kubernetes scenario rules applied to authorized, sanitized observations."""
from check_rules import enum_state


def evaluate(check, data):
    rules = {
        "scheduling": ("scheduling_state", {"unschedulable", "pvc_unbound"}, {"scheduled"}),
        "container_exit": ("container_state", {"crash_loop", "image_pull_error"}, {"running"}),
        "readiness": ("readiness_state", {"not_ready"}, {"ready"}),
        "endpoints": ("endpoint_state", {"no_ready_endpoints"}, {"ready_endpoints"}),
    }
    if check not in rules:
        return "unknown", {}, "unsupported_check"
    field, abnormal, normal = rules[check]
    return enum_state(data, field, abnormal, normal)
