"""Read tools + signed, human-approved ticket creation via actual MCP."""
import os, sqlite3, json
from mcp.server.fastmcp import FastMCP
from .config import WORK, EQUIPMENT
from .security import verify_identity, verify_approval, digest
from .audit import record

mcp = FastMCP("MaintiDoc SAN", host=os.getenv("MD_MCP_HOST","127.0.0.1"),
              port=int(os.getenv("MD_MCP_PORT","2222")))
HISTORY = [
    {"id":"INC-104","date":"2026-09-18","asset":"Fabric A","observation":"Perte temporaire de chemin HBA1 ; surveillance"},
    {"id":"INC-117","date":"2026-10-02","asset":"Disque B03","observation":"Pré-alerte ; examen du groupe de protection"},
    {"id":"INC-125","date":"2026-10-20","asset":"Volume VOL-DB","observation":"Capacité à 88 % ; analyse de tendance"},
    {"id":"INC-130","date":"2026-10-25","asset":"Contrôleur B","observation":"Événement non reproductible ; suivi"},
]
def db():
    c = sqlite3.connect(WORK / "tickets.sqlite", timeout=30)
    c.execute("""CREATE TABLE IF NOT EXISTS tickets(
      request_id TEXT PRIMARY KEY, owner TEXT, digest TEXT, equipment TEXT,
      title TEXT, description TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    return c

def authorize(auth, equipment_id):
    actor = verify_identity(auth)
    if equipment_id != EQUIPMENT:
        raise PermissionError("Equipment not authorized")
    return actor

@mcp.tool()
def get_equipment_history(equipment_id: str, auth: str, run_id: str) -> dict:
    """Read fictional maintenance interventions for the authorized SAN."""
    actor = authorize(auth, equipment_id)
    result = {"equipment":equipment_id, "source":"SAN-MAN-001 p.7 (fictional)", "history":HISTORY}
    record(actor,run_id,"mcp.history",result)
    return result

@mcp.tool()
def get_open_tickets(equipment_id: str, auth: str, run_id: str) -> dict:
    """Read tickets created by the authenticated user for the authorized SAN."""
    actor = authorize(auth,equipment_id)
    with db() as c:
        c.row_factory=sqlite3.Row
        rows = c.execute("SELECT request_id,title,description,created_at FROM tickets WHERE equipment=? AND owner=?",
                         (equipment_id,actor.user)).fetchall()
    result={"equipment":equipment_id,"tickets":[dict(r) for r in rows]}
    record(actor,run_id,"mcp.tickets",result)
    return result

@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, request_id: str,
                  auth: str, approval: str, run_id: str) -> dict:
    """Create exactly the technician-approved draft. Not an agent-accessible tool."""
    actor = authorize(auth,equipment_id)
    draft={"equipment_id":equipment_id,"title":title,"description":description,"request_id":request_id}
    verify_approval(actor,draft,approval)
    if not title.strip() or not description.strip() or len(title)>160 or len(description)>4000 or len(request_id)>100:
        raise ValueError("Invalid draft")
    d=digest(draft)
    with db() as c:
        c.execute("INSERT OR IGNORE INTO tickets(request_id,owner,digest,equipment,title,description) VALUES(?,?,?,?,?,?)",
                  (request_id,actor.user,d,equipment_id,title,description))
        row=c.execute("SELECT owner,digest FROM tickets WHERE request_id=?",(request_id,)).fetchone()
        if row != (actor.user,d):
            raise PermissionError("Conflicting request ID")
    result={"ticket_id":request_id,"status":"open","title":title}
    record(actor,run_id,"mcp.create_ticket",result)
    return result

if __name__=="__main__":
    mcp.run(transport=os.getenv("MD_MCP_TRANSPORT","stdio"))
