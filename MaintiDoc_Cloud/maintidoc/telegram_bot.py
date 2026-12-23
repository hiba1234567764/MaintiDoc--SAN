"""Optional read-only Telegram channel; allow one explicitly configured chat.
Run separately from Streamlit (use a separate MD_WORK_DIR or Qdrant service).
"""
import asyncio, os
from dotenv import load_dotenv
load_dotenv()
import httpx
from .rag import RAG
from .llm import VLM
from .demo import ask
from .security import Actor

async def main():
    token=os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id=int(os.environ["TELEGRAM_ALLOWED_CHAT_ID"])
    rag=RAG();rag.index();vlm=VLM()
    actor=Actor("telegram:"+str(chat_id),"reader")
    offset=0
    async with httpx.AsyncClient(timeout=45) as c:
        while True:
            response=await c.get(f"https://api.telegram.org/bot{token}/getUpdates",params={"timeout":30,"offset":offset})
            response.raise_for_status()
            for upd in response.json().get("result",[]):
                offset=upd["update_id"]+1
                msg=upd.get("message",{})
                if msg.get("chat",{}).get("id")!=chat_id or not msg.get("text"): continue
                try:
                    state,_,_=await ask(rag,vlm,actor,msg["text"][:1000])
                    a=state["answer"];reply=a["answer"]+"\n"+", ".join(x["id"] for x in a["citations"])
                except Exception: reply="Service temporairement indisponible."
                await c.post(f"https://api.telegram.org/bot{token}/sendMessage",json={"chat_id":chat_id,"text":reply[:4000]})
if __name__=="__main__": asyncio.run(main())
