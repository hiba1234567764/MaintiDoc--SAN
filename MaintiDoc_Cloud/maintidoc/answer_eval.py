import csv,json
from .config import DATA,WORK
from .demo import ask
from .security import Actor

async def evaluate_answers(rag,vlm,limit=5):
    rows=[]
    examples=[x for x in json.loads((DATA/"evaluation.json").read_text()) if x["split"]=="test"][:limit]
    for e in examples:
        state,_,_=await ask(rag,vlm,Actor("evaluation","reader"),e["question"])
        a=state["answer"]
        rows.append({"question":e["question"],"expected":e["expected"],"generated_answer":a["answer"],
                     "status":a["status"],"citations":json.dumps(a["citations"],ensure_ascii=False),
                     "citation_structural_valid":int(a["citation_check"].startswith("exact") and bool(a["citations"])),
                     "human_correctness_0_1":"","human_citation_support_0_1":"","reviewer_notes":""})
    path=WORK/"answer_review.csv"
    with path.open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader();w.writerows(rows)
    return rows
