"""Local JSON bridge demonstrating the Skill-to-diagnostic-tool contract.

This executable uses fixture data only; it is not a network service or an
authentication boundary. A real tool service must implement authorization.
"""
import argparse
import json
import sys
from pathlib import Path

from checks import FixtureTools, HERE, Store, execute_check, connection_next_step
from runbook_executor import RunbookExecutor
from diagnostic_tools import DiagnosticTools


def diagnose_database_connection(arguments, *, db_path, fixture_path=HERE / "fixture.json", source=None):
    """Accept tool arguments and return the structured diagnostic report."""
    if not isinstance(arguments, dict):
        raise ValueError("tool arguments must be an object")
    expected = {"target", "environment", "start", "end"}
    if set(arguments) != expected:
        raise ValueError("expected exactly target, environment, start, and end")
    tools = DiagnosticTools(source) if source is not None else FixtureTools(json.loads(Path(fixture_path).read_text(encoding="utf-8")))
    runbook = json.loads((HERE / "runbook.json").read_text(encoding="utf-8"))
    store = Store(db_path)
    try:
        return RunbookExecutor(store, tools, execute_check, connection_next_step).start(arguments, runbook)
    finally:
        store.db.close()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=":memory:")
    parser.add_argument("--fixture", type=Path, default=HERE / "fixture.json")
    args = parser.parse_args()
    try:
        result = diagnose_database_connection(json.load(sys.stdin), db_path=args.db, fixture_path=args.fixture)
    except (ValueError, TypeError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
