import json,csv,math,time
import numpy as np
from .config import DATA,WORK
from .security import Actor

def rank_pages(hits):
    return list(dict.fromkeys(r["page"] for r in hits))

def metrics(ranked,relevant):
    rel=set(relevant)
    recall=len(set(ranked[:5])&rel)/len(rel)
    dcg=sum((1/math.log2(i+2)) for i,p in enumerate(ranked[:5]) if p in rel)
    ideal=sum(1/math.log2(i+2) for i in range(min(5,len(rel))))
    mrr=next((1/(i+1) for i,p in enumerate(ranked[:10]) if p in rel),0.)
    return {"Recall@5":recall,"nDCG@5":dcg/ideal,"MRR@10":mrr}

def evaluate(rag,actor=Actor("evaluation","reader")):
    from sklearn.linear_model import LogisticRegression
    examples=json.loads((DATA/"evaluation.json").read_text())
    train_pages={2,3,4}; val_pages={1,6,8,9}
    test_pages={5,7}
    assert not(train_pages&val_pages or train_pages&test_pages or val_pages&test_pages)
    def get_features(split,pages):
        X=[];y=[]
        for e in examples:
            if e["split"]!=split: continue
            hits=rag.search(e["question"],actor,limit=30,mode="cross",allowed_pages=pages)
            for h in hits:
                X.append(h["features"]); y.append(int(h["page"] in e["pages"]))
        if not X or len(set(y))!=2: raise RuntimeError("Not enough positive and negative labels in "+split)
        return np.asarray(X),np.asarray(y)
    X,y=get_features("train",train_pages)
    vx,vy=get_features("validation",val_pages)
    trials=[]
    for c in [.01,.1,1,10]:
        m=LogisticRegression(C=c,max_iter=500,random_state=42,class_weight="balanced").fit(X,y)
        trials.append((float(m.score(vx,vy)),c,m))
    _,c,model=max(trials,key=lambda t:t[0])
    adapted={"coef":model.coef_[0].tolist(),"intercept":float(model.intercept_[0]),"C":c,
              "train_pairs":len(y),"validation_pairs":len(vy),"method":"supervised linear reranker calibration (not neural weight fine-tuning)"}
    (WORK/"adapted_reranker.json").write_text(json.dumps(adapted,indent=2))
    rows=[]
    for e in examples:
        if e["split"]!="test": continue
        for mode in ["rrf","cross","adapted"]:
            t=time.monotonic()
            hits=rag.search(e["question"],actor,limit=30,mode=mode,adapted=adapted)
            ranked=rank_pages(hits)
            rows.append({"question":e["question"],"mode":mode,"expected_pages":str(e["pages"]),
                         "ranked_pages":str(ranked),"seconds":round(time.monotonic()-t,3),**metrics(ranked,e["pages"])})
    summary={mode:{key:round(float(np.mean([r[key] for r in rows if r["mode"]==mode])),4)
                       for key in ["Recall@5","nDCG@5","MRR@10","seconds"]} for mode in ["rrf","cross","adapted"]}
    result={"summary":summary,"adaptation":adapted,"test_questions":sum(e["split"]=="test" for e in examples),
            "scope":"Page-level labels, one fictional manual, small author-annotated pilot; test questions and gold pages excluded from reranker training."}
    (WORK/"retrieval_metrics.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    with (WORK/"retrieval_details.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    with (WORK/"answer_review.csv").open("w",newline="",encoding="utf8") as f:
        cols=["question","expected","generated_answer","citations","citation_structural_valid","human_correctness_0_1","human_citation_support_0_1","reviewer_notes"]
        w=csv.DictWriter(f,fieldnames=cols);w.writeheader()
        for e in examples:
            if e["split"]=="test": w.writerow({"question":e["question"],"expected":e["expected"]})
    try:
        import mlflow
        mlflow.set_tracking_uri("sqlite:///"+str(WORK/"mlflow.sqlite"))
        mlflow.set_experiment("MaintiDoc retrieval")
        with mlflow.start_run():
            mlflow.log_params({"train_pairs":len(y),"validation_pairs":len(vy),"test_questions":result["test_questions"],"C":c})
            for mode,ms in summary.items():
                mlflow.log_metrics({mode+"_"+key.replace("@","_at_"):v for key,v in ms.items()})
            mlflow.log_artifact(str(WORK/"retrieval_details.csv"));mlflow.log_artifact(str(WORK/"adapted_reranker.json"))
        result["mlflow"]="logged"
    except Exception as exc:
        result["mlflow"]="not logged: "+str(exc)[:250]
    (WORK/"retrieval_metrics.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    return result
