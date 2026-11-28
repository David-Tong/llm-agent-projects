"""kubernetes scenario tool backed by fixture data."""
import sys
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "framework"))
from scenario_engine import run_tool

spec = importlib.util.spec_from_file_location("kubernetes_checks", HERE / "checks.py")
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


def diagnose_kubernetes(arguments, *, db_path, fixture_path=HERE / "fixture.json"):
    return run_tool(arguments, HERE / "runbook.json", fixture_path, db_path, checks.evaluate)
