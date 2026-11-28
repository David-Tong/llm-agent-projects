import json
import sqlite3
import uuid
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


def timestamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return result


def validate_request(request):
    for field in ("target", "environment", "start", "end"):
        if not isinstance(request.get(field), str) or not request[field].strip():
            raise ValueError(f"missing required field: {field}")
    if timestamp(request["start"]) >= timestamp(request["end"]):
        raise ValueError("start must precede end")


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(events)")}
        if columns and not {"id", "request", "runbook", "state", "created_at"}.issubset(columns):
            self.db.close()
            raise ValueError("unsupported old demo database schema; use a new database file and retain the old file")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events
              (id TEXT PRIMARY KEY, request TEXT NOT NULL, runbook TEXT NOT NULL,
               state TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS checks
              (event_id TEXT NOT NULL, step_id TEXT NOT NULL, result TEXT NOT NULL,
               PRIMARY KEY (event_id, step_id));
            CREATE TABLE IF NOT EXISTS audit
              (id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL,
               at TEXT NOT NULL, action TEXT NOT NULL, details TEXT NOT NULL);
        """)

    def create(self, request, runbook):
        event_id = str(uuid.uuid4())
        with self.db:
            self.db.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?)",
                            (event_id, json.dumps(request), json.dumps(runbook), "DIAGNOSING", now()))
            self.audit(event_id, "created", {"state": "DIAGNOSING", "runbook": runbook["version"]})
        return event_id

    def audit(self, event_id, action, details):
        self.db.execute("INSERT INTO audit(event_id, at, action, details) VALUES (?, ?, ?, ?)",
                        (event_id, now(), action, json.dumps(details, ensure_ascii=False)))

    def transition(self, event_id, state, reason):
        with self.db:
            previous = self.db.execute("SELECT state FROM events WHERE id=?", (event_id,)).fetchone()[0]
            self.db.execute("UPDATE events SET state=? WHERE id=?", (state, event_id))
            self.audit(event_id, "transition", {"from": previous, "to": state, "reason": reason})

    def save_check(self, event_id, step_id, result):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO checks VALUES (?, ?, ?)",
                            (event_id, step_id, json.dumps(result, ensure_ascii=False)))
            self.audit(event_id, "check", {"step": step_id, "execution": result["execution"],
                                           "assessment": result["assessment"]})

    def load(self, event_id):
        row = self.db.execute("SELECT request, runbook, state FROM events WHERE id=?", (event_id,)).fetchone()
        if not row:
            raise ValueError("event not found")
        checks = {step: json.loads(result) for step, result in self.db.execute(
            "SELECT step_id, result FROM checks WHERE event_id=?", (event_id,))}
        return json.loads(row[0]), json.loads(row[1]), row[2], checks


