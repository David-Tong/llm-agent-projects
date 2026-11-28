"""Run the local Skill through its registered tool, without interpreting Markdown."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent / "skills" / "database-connection-troubleshooting"
SKILL_PATH = SKILL_DIR / "SKILL.md"
REGISTRY = {
    "database-connection-troubleshooting": "diagnose_database_connection",
    "kubernetes-troubleshooting": "diagnose_kubernetes",
    "mongodb-troubleshooting": "diagnose_mongodb",
    "postgresql-troubleshooting": "diagnose_postgresql",
    "oracle-troubleshooting": "diagnose_oracle",
}


def load_skill(path=SKILL_PATH):
    text = Path(path).read_text(encoding="utf-8")
    parts = text.split("---", 2)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError("invalid Skill frontmatter")
    metadata = {}
    for line in parts[1].splitlines():
        if not line.strip():
            continue
        key, separator, value = line.partition(":")
        if not separator or key.strip() in metadata:
            raise ValueError("invalid Skill metadata")
        metadata[key.strip()] = value.strip()
    if metadata.get("name") not in REGISTRY or metadata.get("tool") != REGISTRY[metadata["name"]]:
        raise ValueError("Skill tool is not registered")
    return metadata


def load_tool(skill_name):
    """Load the registered local tool, never a path supplied by Skill text."""
    if skill_name not in REGISTRY:
        raise ValueError("Skill tool is not registered")
    tool_file = HERE.parent / "skills" / skill_name / "agent" / "tool.py"
    tool_dir = str(tool_file.parent)
    if tool_dir not in sys.path:
        sys.path.insert(0, tool_dir)
    spec = importlib.util.spec_from_file_location("local_" + skill_name.replace("-", "_"), tool_file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, REGISTRY[skill_name])


def run_skill(arguments, *, db_path, skill_path=SKILL_PATH):
    skill = load_skill(skill_path)
    result = load_tool(skill["name"])(arguments, db_path=db_path)
    return {"skill": skill["name"], "tool": skill["tool"], "result": result}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=":memory:")
    parser.add_argument("--skill", choices=REGISTRY, default="database-connection-troubleshooting")
    args = parser.parse_args()
    try:
        result = run_skill(json.load(sys.stdin), db_path=args.db,
                           skill_path=HERE.parent / "skills" / args.skill / "SKILL.md")
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
