"""Local, read-only connection troubleshooting example (standard library only)."""
from __future__ import annotations

import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "framework"))
from event_store import Store, now, timestamp
from diagnostic_tools import DiagnosticTools, FixtureSource


class FixtureTools(DiagnosticTools):
    """Explicit allowlist and fixture-backed tools; not production authorization."""
    def __init__(self, fixture):
        super().__init__(FixtureSource(fixture))


def execute_check(step, request, tools):
    result = {"step_id": step["id"], "check_version": step["version"],
              "target": request["target"], "window": {"start": request["start"], "end": request["end"]},
              "observed_at": now(), "execution": "completed", "assessment": "unknown", "evidence_refs": []}
    try:
        data = tools.read(step["tool"], request)
        if not data:
            result["reason"] = "no_data"
            return result
        if data.get("error"):
            result.update(execution="failed", reason=data["error"])
            return result
        if not data.get("source"):
            result["reason"] = "missing_source"
            return result
        if timestamp(data["start"]) > timestamp(request["start"]) or timestamp(data["end"]) < timestamp(request["end"]):
            result["reason"] = "insufficient_window"
            return result
        result["evidence_refs"] = [data["source"]]
        if step["tool"] == "connection_capacity":
            used, limit, threshold = data.get("used"), data.get("limit"), data.get("risk_ratio")
            if (not all(isinstance(x, (float, int)) and not isinstance(x, bool) for x in (used, limit, threshold))
                    or limit <= 0 or used < 0 or not 0 < threshold <= 1):
                result["reason"] = "invalid_capacity_data"
                return result
            result["observation"] = {"used": used, "limit": limit, "risk_ratio": threshold}
            result["assessment"] = "supported" if used / limit >= threshold else "refuted"
        else:
            value = data.get("abnormal")
            if not isinstance(value, bool):
                result["reason"] = "invalid_observation"
                return result
            result["observation"] = {"abnormal": value}
            result["assessment"] = "supported" if value else "refuted"
        result["reason"] = "rule_evaluated"
    except (PermissionError, ValueError, KeyError, TypeError) as exc:
        result.update(execution="failed", reason=f"invalid_or_unavailable_data: {exc}")
    return result


def connection_next_step(outcome, checks):
    if outcome == "needs_review":
        next_step = "人工接手：补齐未完成或未知的检查；尚未创建工单。"
    elif checks["health"]["assessment"] == "supported":
        next_step = "优先交由实例支持人员检查不可用证据；恢复尚未验证。"
    elif checks["health"]["assessment"] == "refuted" and checks["capacity"]["assessment"] == "supported":
        next_step = "检查连接池和拒绝事件；容量风险不是已确认根因。"
    else:
        next_step = "结合网络和认证证据继续排查；修复与恢复尚未验证。"
    return next_step


