import json, os, re, functools, uuid, math, threading
from pathlib import Path
import numpy as np
from PIL import Image
from .config import WORK, MANUAL, TEXT_MODEL, IMAGE_MODEL, VISUAL_QUERY_MODEL, RERANK_MODEL
from .ingest import extract, sha_file
from .security import may_read, digest

def words(s):
    return set(re.findall(r"[\w-]+",s.casefold()))

def overlap(q,t):
    a,b=words(q),words(t)
    return len(a&b)/max(len(a),1)

def rrf(lists,k=60):
    result={}
    for ranked in lists:
        for i,item in enumerate(dict.fromkeys(ranked),1):
            result[item]=result.get(item,0)+1/(k+i)
    return result

class RAG:
    def __init__(self,pdf=MANUAL,work=WORK):
        from qdrant_client import QdrantClient
        self.work=Path(work); self.work.mkdir(parents=True,exist_ok=True)
        self.pdf=Path(pdf)
        self.client=QdrantClient(url=os.environ["MD_QDRANT_URL"]) if os.getenv("MD_QDRANT_URL") else QdrantClient(path=str(self.work/"qdrant"))
        self.models={}
        self.lock=threading.RLock()
        self.meta_path=self.work/"manifest.json"
        self.records={}
        self.images_dir=WORK/"figures"
    def model(self,name,cross=False):
        if name not in self.models:
            # Community Cloud has a small RAM allowance. Keep one encoder cached;
            # model files remain on disk. Kaggle retains its original cache behavior.
            if os.getenv("MD_LOW_MEMORY")=="1":
                self.models.clear()
                import gc
                gc.collect()
                try:
                    import ctypes
                    ctypes.CDLL(None).malloc_trim(0)
                except (AttributeError,OSError):
                    pass
            from sentence_transformers import CrossEncoder, SentenceTransformer
            self.models[name]=CrossEncoder(name,device="cpu",max_length=512) if cross else SentenceTransformer(name,device="cpu")
        return self.models[name]
    def index(self,force=False):
        from qdrant_client import models
        signature=digest({"pdf":sha_file(self.pdf),"models":[TEXT_MODEL,IMAGE_MODEL,VISUAL_QUERY_MODEL],"index_schema":3})
        self.collections={"text":f"san_text_{signature[:12]}","image":f"san_image_{signature[:12]}"}
        if not force and self.meta_path.exists():
            m=json.loads(self.meta_path.read_text())
            if m.get("signature")==signature and all(self.client.collection_exists(x) for x in self.collections.values()):
                records=m["records"]
                counts_ok=all(self.client.count(self.collections[k],exact=True).count ==
                              sum((r["kind"]=="image")== (k=="image") for r in records) for k in self.collections)
                files_ok=all((self.images_dir/r["image_file"]).exists() for r in records if r["kind"]=="image")
                if counts_ok and files_ok:
                    self.records={r["id"]:r for r in records}
                    return m["summary"]|{"reused":True,"signature":signature}
        records,summary=extract(self.pdf)
        self.records={r["id"]:r for r in records}
        for key in ("text","image"):
            rs=[r for r in records if (r["kind"]=="image")== (key=="image")]
            name=self.collections[key]
            if not rs: raise RuntimeError("No records for "+key)
            if key=="text":
                vectors=self.model(TEXT_MODEL).encode(["passage: "+r["text"] for r in rs],normalize_embeddings=True,batch_size=16,show_progress_bar=True)
            else:
                ims=[]
                for r in rs:
                    with Image.open(self.images_dir/r["image_file"]) as im: ims.append(im.convert("RGB"))
                vectors=self.model(IMAGE_MODEL).encode(ims,normalize_embeddings=True,batch_size=4,show_progress_bar=True)
            # Collection is versioned by corpus and encoder signature. Rebuild only this owned version.
            if self.client.collection_exists(name): self.client.delete_collection(name)
            self.client.create_collection(name,vectors_config=models.VectorParams(size=int(vectors.shape[1]),distance=models.Distance.COSINE))
            self.client.upsert(name,points=[models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL,r["id"])),
                vector=v.astype(float).tolist(),payload=r) for r,v in zip(rs,vectors)],wait=True)
        manifest={"signature":signature,"summary":summary,"records":records,"models":[TEXT_MODEL,IMAGE_MODEL,VISUAL_QUERY_MODEL,RERANK_MODEL]}
        tmp=self.meta_path.with_suffix(".tmp"); tmp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)); tmp.replace(self.meta_path)
        return summary|{"reused":False,"signature":signature}
    def search(self,question,actor,photo=None,limit=6,mode="cross",adapted=None,allowed_pages=None):
        from qdrant_client import models
        with self.lock:
            if not self.records: self.index()
            visible={r["id"]:r for r in self.records.values() if may_read(actor,r["access_groups"]) and (allowed_pages is None or r["page"] in allowed_pages)}
            must=[models.FieldCondition(key="access_groups",match=models.MatchValue(value=actor.role))]
            if allowed_pages is not None: must.append(models.FieldCondition(key="page",match=models.MatchAny(any=list(allowed_pages))))
            filt=models.Filter(must=must)
            def query(key,vector):
                return [p.payload["id"] for p in self.client.query_points(self.collections[key],
                         query=vector.astype(float).tolist(),query_filter=filt,limit=18).points if p.payload["id"] in visible]
            tq=self.model(TEXT_MODEL).encode(["query: "+question],normalize_embeddings=True)[0]
            vq=self.model(VISUAL_QUERY_MODEL).encode([question],normalize_embeddings=True)[0]
            lexical=sorted(visible,key=lambda k:overlap(question,visible[k]["text"]),reverse=True)[:18]
            ranks=[query("text",tq),query("image",vq),lexical]
            if photo is not None:
                pv=self.model(IMAGE_MODEL).encode([photo.convert("RGB")],normalize_embeddings=True)[0]
                ranks.append(query("image",pv))
            fusion=rrf(ranks)
            keys=sorted(fusion,key=fusion.get,reverse=True)[:30]
            if not keys: return []
            if mode=="rrf":
                scores=[0.0]*len(keys)
            else:
                scores=np.asarray(self.model(RERANK_MODEL,cross=True).predict([(question,visible[k]["text"]) for k in keys],batch_size=8)).reshape(-1)
            results=[]
            for k,score in zip(keys,scores):
                feats=[float(score),overlap(question,visible[k]["text"]),float(fusion[k]*60)]
                rank_score=fusion[k] if mode=="rrf" else float(score)+4*fusion[k]
                if mode=="adapted":
                    if adapted is None:
                        raise ValueError("Adapted reranker not trained")
                    rank_score=float(adapted["intercept"]+sum(a*b for a,b in zip(adapted["coef"],feats)))
                results.append(visible[k]|{"rrf":float(fusion[k]),"cross_score":float(score),"features":feats,"rank_score":rank_score})
            ranked=sorted(results,key=lambda r:r["rank_score"],reverse=True)
            selected=ranked[:limit]
            # Keep a visual reference available to the VLM on photo queries.
            if photo is not None and selected and not any(r["kind"]=="image" for r in selected):
                best_image=next((r for r in ranked if r["kind"]=="image"),None)
                if best_image is not None: selected[-1]=best_image
            return selected
    def close(self):
        self.client.close()
