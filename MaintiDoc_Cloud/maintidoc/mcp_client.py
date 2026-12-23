import json, os, sys
from contextlib import asynccontextmanager
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from .config import ROOT,EQUIPMENT
from .security import identity_token,approval_token
from .audit import record

@asynccontextmanager
async def session():
    url=os.getenv("MD_MCP_URL")
    if url:
        import httpx
        from mcp.client.streamable_http import streamable_http_client
        # Private service connections must not inherit environment proxy settings.
        async with httpx.AsyncClient(trust_env=False,timeout=60) as client:
            async with streamable_http_client(url,http_client=client) as (r,w,_):
                async with ClientSession(r,w) as s:
                    await s.initialize()
                    yield s
    else:
        params=StdioServerParameters(command=sys.executable,args=["-m","maintidoc.mcp_server"],
                                     env=dict(os.environ),cwd=str(ROOT))
        async with stdio_client(params) as (r,w):
            async with ClientSession(r,w) as s:
                await s.initialize()
                yield s

async def discover():
    async with session() as s:
        return [t.name for t in (await s.list_tools()).tools]

async def _call(name,args):
    async with session() as s:
        result=await s.call_tool(name,args)
    if result.isError:
        raise RuntimeError("MCP tool rejected request: "+str(result.content))
    if result.structuredContent is not None:
        return result.structuredContent
    return json.loads(result.content[0].text)

async def read_tool(actor,run_id,name):
    if name not in {"get_equipment_history","get_open_tickets"}:
        raise PermissionError("Only read tools are available to the planner")
    return await _call(name,{"auth":identity_token(actor),"equipment_id":EQUIPMENT,"run_id":run_id})

async def submit(actor,run_id,draft,confirmed):
    if confirmed is not True:
        record(actor,run_id,"human.rejected",{"request_id":draft["request_id"]})
        return {"status":"cancelled"}
    token=approval_token(actor,draft,confirmed)
    record(actor,run_id,"human.approved",{"draft":draft})
    return await _call("create_ticket",{**draft,"auth":identity_token(actor),
                                        "approval":token,"run_id":run_id})
