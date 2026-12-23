"""Kaggle: local HF Qwen VLM on GPU. Deployment: configurable vision-capable API."""
import io, base64, json, os, threading
from PIL import Image
from .config import VLM_MODEL

class VLM:
    def __init__(self):
        self.backend=os.getenv("MD_LLM_BACKEND","hf")
        self.name=os.getenv("MD_API_MODEL",VLM_MODEL) if self.backend=="api" else VLM_MODEL
        self.model=None; self.processor=None; self.lock=threading.RLock()
    def identity(self):
        return {"backend":self.backend,"model":self.name,"revision":getattr(self,"revision",None)}
    def _load(self):
        import torch
        from transformers import Qwen3VLForConditionalGeneration,AutoProcessor
        if not torch.cuda.is_available():
            raise RuntimeError("Enable a Kaggle GPU, or configure the remote vision API.")
        dtype=torch.bfloat16 if torch.cuda.get_device_capability(0)[0]>=8 and torch.cuda.is_bf16_supported() else torch.float16
        revision=os.getenv("MD_VLM_REVISION","main")
        self.processor=AutoProcessor.from_pretrained(self.name,revision=revision)
        self.model=Qwen3VLForConditionalGeneration.from_pretrained(self.name,revision=revision,torch_dtype=dtype,
                         device_map={"":0},attn_implementation="sdpa").eval()
        self.revision=getattr(self.model.config,"_commit_hash",revision)
    def generate(self,prompt,images=(),max_tokens=500):
        images=[im.convert("RGB").copy() for im in images]
        for im in images: im.thumbnail((640,640))
        with self.lock:
            if self.backend=="api":
                from openai import OpenAI
                if not os.getenv("MD_API_MODEL") or not os.getenv("MD_API_KEY"):
                    raise RuntimeError("Configure MD_API_MODEL and MD_API_KEY in deployment secrets.")
                client=OpenAI(api_key=os.environ["MD_API_KEY"],base_url=os.getenv("MD_API_BASE","https://openrouter.ai/api/v1"),timeout=90,max_retries=1)
                content=[{"type":"text","text":prompt}]
                for im in images:
                    f=io.BytesIO(); im.save(f,format="JPEG",quality=85)
                    content.append({"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+base64.b64encode(f.getvalue()).decode()}})
                result=client.chat.completions.create(model=self.name,messages=[{"role":"user","content":content}],max_tokens=max_tokens,temperature=0)
                return result.choices[0].message.content or ""
            if self.backend!="hf": raise ValueError("Unknown LLM backend")
            import torch
            if self.model is None: self._load()
            content=[{"type":"image","image":im} for im in images]+[{"type":"text","text":prompt}]
            inputs=self.processor.apply_chat_template([{"role":"user","content":content}],tokenize=True,add_generation_prompt=True,
                                                        return_dict=True,return_tensors="pt").to(self.model.device)
            with torch.inference_mode():
                output=self.model.generate(**inputs,max_new_tokens=max_tokens,do_sample=False)
            return self.processor.batch_decode(output[:,inputs.input_ids.shape[1]:],skip_special_tokens=True)[0]

def json_object(text):
    # Accept fenced JSON, never eval a generated string.
    decoder=json.JSONDecoder()
    for i,ch in enumerate(text):
        if ch=="{":
            try:
                obj,_=decoder.raw_decode(text[i:])
                if isinstance(obj,dict): return obj
            except json.JSONDecodeError: continue
    raise ValueError("Model did not return JSON")
