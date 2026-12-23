import json, sqlite3, datetime
from .config import WORK

def connect():
    c = sqlite3.connect(WORK / "audit.sqlite", timeout=30)
    c.execute("""CREATE TABLE IF NOT EXISTS audit (
      id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, role TEXT NOT NULL,
      run_id TEXT NOT NULL, event TEXT NOT NULL, payload TEXT NOT NULL)""")
    return c

def record(actor, run_id, event, payload):
    with connect() as c:
        c.execute("INSERT INTO audit(at,actor,role,run_id,event,payload) VALUES (?,?,?,?,?,?)",
                  (datetime.datetime.now(datetime.timezone.utc).isoformat(), actor.user, actor.role,
                   run_id, event, json.dumps(payload, ensure_ascii=False, default=str)))

def export(actor):
    with connect() as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT * FROM audit WHERE actor=? ORDER BY id",(actor.user,)).fetchall()
    return [{**dict(row), "payload": json.loads(row["payload"])} for row in rows]
