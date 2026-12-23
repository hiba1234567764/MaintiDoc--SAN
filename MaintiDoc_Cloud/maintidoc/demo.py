import uuid, json
from .security import Actor
from .workflow import build_workflow, Command
from .config import WORK

async def ask(rag,vlm,actor,question,photo=None,wants_ticket=False,memory=None,mode="cross",adapted=None):
    run_id=str(uuid.uuid4())
    graph=build_workflow(rag,vlm,actor,photo=photo,mode=mode,adapted=adapted)
    config={"configurable":{"thread_id":run_id},"recursion_limit":12}
    result=await graph.ainvoke({"question":question,"run_id":run_id,"wants_ticket":wants_ticket,"memory":memory or []},config)
    return result,graph,config

async def review(graph,config,approved):
    return await graph.ainvoke(Command(resume=approved is True),config)
