"""Run local fixture-based examples; this is not a production tool service."""
import argparse
import json
import sys
from pathlib import Path

from scenario_engine import load_json
from skill_runner import load_tool

PROJECT = Path(__file__).resolve().parent.parent
SKILLS = PROJECT / "skills"
SCENARIOS = ("kubernetes", "mongodb", "postgresql", "oracle")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", choices=("connection", *SCENARIOS))
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--db", default=":memory:")
    parser.add_argument("--resume", help="read or resume a connection event")
    args = parser.parse_args()
    skill_name = "database-connection-troubleshooting" if args.skill == "connection" else args.skill + "-troubleshooting"
    directory = SKILLS / skill_name / "agent"
    fixture_path = args.fixture or directory / "fixture.json"
    if args.resume:
        if args.skill != "connection":
            parser.error("--resume is only supported for the connection example")
        sys.path.insert(0, str(directory))
        from checks import FixtureTools, Store, execute_check, connection_next_step
        from runbook_executor import RunbookExecutor
        fixture = load_json(fixture_path)
        store = Store(args.db)
        try:
            executor = RunbookExecutor(store, FixtureTools(fixture), execute_check, connection_next_step)
            report = executor.resume(args.resume)
        finally:
            store.db.close()
    else:
        tool = load_tool(skill_name)
        report = tool(load_json(fixture_path)["request"], db_path=args.db, fixture_path=fixture_path)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
