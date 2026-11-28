"""Shared example lifecycle; domain checks and recommendations are injected."""
from event_store import validate_request


class RunbookExecutor:
    """Run a pinned list of checks using the supplied scenario functions."""
    def __init__(self, store, tools, execute_check, next_step):
        self.store = store
        self.tools = tools
        self.execute_check = execute_check
        self.next_step = next_step

    def start(self, request, runbook):
        validate_request(request)
        validate_runbook(runbook)
        event_id = self.store.create(request, runbook)
        return self.resume(event_id)

    def resume(self, event_id):
        request, runbook, state, checks = self.store.load(event_id)
        if state in ("PENDING", "REPORTED", "ESCALATED"):
            return self.report(event_id)
        if state != "DIAGNOSING":
            self.store.transition(event_id, "DIAGNOSING", "resume interrupted legacy event")
        if not self.tools.authorized(request):
            self.store.transition(event_id, "PENDING", "target not authorized")
            return self.report(event_id)
        for step in runbook["steps"]:
            self.store.save_check(event_id, step["id"], self.execute_check(step, request, self.tools))
        _, _, _, checks = self.store.load(event_id)
        incomplete = any(checks[s["id"]]["assessment"] == "unknown" for s in runbook["steps"] if s["required"])
        self.store.transition(event_id, "PENDING", "required evidence missing" if incomplete else "required checks evaluated")
        return self.report(event_id)

    def report(self, event_id):
        request, runbook, state, checks = self.store.load(event_id)
        hypotheses = [{"hypothesis": step["hypothesis"], **checks[step["id"]]}
                      for step in runbook["steps"] if step["id"] in checks]
        incomplete = any(step["required"] and (step["id"] not in checks or checks[step["id"]]["assessment"] == "unknown")
                         for step in runbook["steps"])
        outcome = "needs_review" if incomplete or state == "ESCALATED" else "diagnosis_reported"
        return {"event_id": event_id, "state": "PENDING" if state in ("REPORTED", "ESCALATED") else state,
                "outcome": outcome, "request": request,
                "runbook": {"id": runbook["id"], "version": runbook["version"]},
                "hypotheses": hypotheses, "recovery": "not_verified",
                "next_step": self.next_step(outcome, checks)}


def validate_runbook(runbook):
    """Reject malformed definitions before creating an event or running checks."""
    if not isinstance(runbook, dict):
        raise ValueError("runbook must be an object")
    if not all(isinstance(runbook.get(key), str) and runbook[key].strip() for key in ("id", "version")):
        raise ValueError("runbook id and version are required")
    steps = runbook.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("runbook must contain at least one check")
    seen = set()
    for step in steps:
        if not isinstance(step, dict) or not all(isinstance(step.get(key), str) and step[key].strip() for key in ("id", "version", "hypothesis")):
            raise ValueError("each check requires id, version, and hypothesis")
        if type(step.get("required")) is not bool or step["id"] in seen:
            raise ValueError("each check requires a boolean required flag and a unique id")
        seen.add(step["id"])
    if not any(step["required"] for step in steps):
        raise ValueError("runbook must contain a required check")
