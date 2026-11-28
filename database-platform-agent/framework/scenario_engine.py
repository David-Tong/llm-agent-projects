"""Adapt fixture-based scenario runbooks to the shared diagnostic lifecycle."""
import json
from pathlib import Path

from runbook_executor import RunbookExecutor
from event_store import Store, now, timestamp, validate_request


class FixtureTools:
    def __init__(self, fixture):
        self.fixture = fixture

    def authorized(self, request):
        return (self.fixture.get("authorized") is True and self.fixture.get("target") == request["target"]
                and self.fixture.get("environment") == request["environment"])

    def read(self, step_id, request):
        if not self.authorized(request):
            raise PermissionError("fixture target not authorized")
        return self.fixture.get("checks", {}).get(step_id)


def execute_check(step, request, tools, evaluator=None):
    result = {"step_id": step["id"], "check_version": step["version"], "target": request["target"],
              "window": {"start": request["start"], "end": request["end"]}, "observed_at": now(),
              "execution": "completed", "assessment": "unknown", "evidence_refs": []}
    try:
        data = tools.read(step["id"], request)
        if not data:
            result["reason"] = "no_data"
        elif data.get("error"):
            result.update(execution="failed", reason=data["error"])
        elif not data.get("source"):
            result["reason"] = "missing_source"
        elif timestamp(data["start"]) > timestamp(request["start"]) or timestamp(data["end"]) < timestamp(request["end"]):
            result["reason"] = "insufficient_window"
        else:
            assessment, observation, reason = evaluator(step["id"], data) if evaluator else ("unknown", {}, "missing_evaluator")
            if assessment not in ("supported", "refuted", "unknown"):
                raise ValueError("invalid assessment")
            result.update(assessment=assessment, observation=observation, reason=reason, evidence_refs=[data["source"]])
    except (PermissionError, ValueError, TypeError, KeyError):
        result.update(execution="failed", reason="invalid_data")
    return result


def next_step(outcome, checks):
    return "人工核查证据及未验证方向；未执行修复或提交工单。"


def run(runbook, fixture, db_path, evaluator=None):
    request = fixture["request"]
    validate_request(request)
    scenario = request.get("scenario")
    if not isinstance(scenario, str) or scenario not in runbook["scenarios"]:
        raise ValueError("unsupported scenario: " + str(scenario))
    steps = [{**step, "version": step.get("version", "1"), "required": step.get("required", True)}
             for step in runbook["scenarios"][scenario]]
    if not steps:
        raise ValueError("scenario has no checks")
    selected = {"id": runbook["id"], "version": runbook["version"], "scenario": scenario, "steps": steps}
    store = Store(db_path)
    try:
        def check(step, current_request, tools):
            return execute_check(step, current_request, tools, evaluator)
        report = RunbookExecutor(store, FixtureTools(fixture), check, next_step).start(request, selected)
        # Preserve the existing scenario example's result key for callers.
        report["checks"] = [{**item, "check": item["step_id"]} for item in report["hypotheses"]]
        return report
    finally:
        store.db.close()


def run_tool(arguments, runbook_path, fixture_path, db_path, evaluator=None):
    if not isinstance(arguments, dict) or set(arguments) != {"target", "environment", "start", "end", "scenario"}:
        raise ValueError("expected target, environment, start, end, and scenario")
    fixture = load_json(fixture_path)
    fixture["request"] = arguments
    return run(load_json(runbook_path), fixture, db_path, evaluator)


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
