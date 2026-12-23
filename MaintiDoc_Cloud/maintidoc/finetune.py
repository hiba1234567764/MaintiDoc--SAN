"""Optional targeted neural reranker adaptation for Kaggle GPU.
Page annotations are weak labels, not 800–1,500 independently judged triplets.
Train only on pages 2–4; select epoch on validation pages 1,6,8,9.
Evaluate on held-out questions from pages 5,7 against the full index.
"""
import json,random,time
import numpy as np
from .config import DATA,WORK,RERANK_MODEL
from .security import Actor
from .evaluate import metrics,rank_pages

def finetune(rag,epochs=1):
    import torch
    from transformers import AutoModelForSequenceClassification,AutoTokenizer
    if not torch.cuda.is_available():
        raise RuntimeError("The optional neural adaptation requires a Kaggle GPU")
    torch.manual_seed(42);random.seed(42)
    try: torch.cuda.manual_seed_all(42)
    except Exception: pass
    actor=Actor("evaluation","reader")
    examples=json.loads((DATA/"evaluation.json").read_text())
    def pairs(split,pages):
        out=[]
        for ex in examples:
            if ex["split"]!=split: continue
            hits=rag.search(ex["question"],actor,limit=30,mode="cross",allowed_pages=pages)
            # Select hard negatives among high-ranked candidates, balance with positives.
            pos=[h for h in hits if h["page"] in ex["pages"]][:4]
            neg=[h for h in hits if h["page"] not in ex["pages"]][:4]
            for h in pos+neg: out.append((ex["question"],h["text"],float(h["page"] in ex["pages"])))
        return out
    train=pairs("train",{2,3,4}); val=pairs("validation",{1,6,8,9})
    assert train and val and len({p[2] for p in train})==2 and len({p[2] for p in val})==2
    tokenizer=AutoTokenizer.from_pretrained(RERANK_MODEL)
    model=AutoModelForSequenceClassification.from_pretrained(RERANK_MODEL).to("cuda:0")
    for p in model.base_model.parameters(): p.requires_grad=False
    # Keep the classification head + final transformer block trainable.
    layers=getattr(getattr(model.base_model,"encoder",None),"layer",None)
    if layers is not None:
        for p in layers[-1].parameters(): p.requires_grad=True
    params=[p for p in model.parameters() if p.requires_grad]
    assert params and model.config.num_labels==1
    optimizer=torch.optim.AdamW(params,lr=2e-5)
    criterion=torch.nn.BCEWithLogitsLoss()
    def batch(rows):
        inputs=tokenizer([x[0] for x in rows],[x[1] for x in rows],max_length=384,truncation=True,padding=True,return_tensors="pt").to("cuda:0")
        y=torch.tensor([x[2] for x in rows],dtype=torch.float32,device="cuda:0")
        return inputs,y
    history=[]; best=float("inf"); best_state=None
    for epoch in range(epochs):
        model.train();random.shuffle(train);losses=[]
        for j in range(0,len(train),4):
            inputs,y=batch(train[j:j+4]);optimizer.zero_grad()
            logits=model(**inputs).logits.view(-1);loss=criterion(logits,y)
            loss.backward();torch.nn.utils.clip_grad_norm_(params,1.0); optimizer.step()
            losses.append(loss.item())
        model.eval();vl=[]
        with torch.inference_mode():
            for j in range(0,len(val),4):
                inputs,y=batch(val[j:j+4]);vl.append(criterion(model(**inputs).logits.view(-1),y).item())
        val_loss=float(np.mean(vl))
        history.append({"epoch":epoch+1,"train_loss":float(np.mean(losses)),"validation_loss":val_loss})
        if val_loss<best:
            best=val_loss
            best_state={n:p.detach().cpu().clone() for n,p in model.named_parameters() if p.requires_grad}
    with torch.no_grad():
        for n,p in model.named_parameters():
            if n in best_state:p.copy_(best_state[n].to(p.device))
    # Save the small adapted parameter subset, not the entire base model.
    path=WORK/"reranker_delta.pt"
    torch.save(best_state,path)
    rows=[]
    model.eval()
    for ex in examples:
        if ex["split"]!="test": continue
        hits=rag.search(ex["question"],actor,limit=30,mode="cross")
        scores=[]
        with torch.inference_mode():
            for j in range(0,len(hits),4):
                inp,_=batch([(ex["question"],h["text"],0.) for h in hits[j:j+4]])
                scores.extend(model(**inp).logits.view(-1).cpu().tolist())
        ranked=rank_pages([h for _,h in sorted(zip(scores,hits),key=lambda x:x[0],reverse=True)])
        rows.append({"question":ex["question"],"ranked_pages":ranked,**metrics(ranked,ex["pages"])})
    result={"train_pairs":len(train),"validation_pairs":len(val),"epochs":history,
            "trainable_parameters":sum(p.numel() for p in params),"base_model":RERANK_MODEL,
            "test":{k:float(np.mean([r[k] for r in rows])) for k in ["Recall@5","nDCG@5","MRR@10"]},
            "details":rows,"note":"Weak page labels; not definitive quality or independently verified examples."}
    (WORK/"neural_reranker_metrics.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    try:
        import mlflow
        mlflow.set_tracking_uri("sqlite:///"+str(WORK/"mlflow.sqlite"))
        mlflow.set_experiment("MaintiDoc neural reranker")
        with mlflow.start_run():
            mlflow.log_params({"base_model":RERANK_MODEL,"train_pairs":len(train),"epochs":epochs})
            mlflow.log_metrics({k.replace("@","_at_"):v for k,v in result["test"].items()})
            mlflow.log_artifact(str(WORK/"neural_reranker_metrics.json"))
    except Exception: pass
    del model,optimizer,params,best_state
    torch.cuda.empty_cache()
    return result
