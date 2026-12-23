import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WORK = Path(os.environ.get("MD_WORK_DIR", str(ROOT / "runtime"))).resolve()
WORK.mkdir(parents=True, exist_ok=True)
MANUAL = DATA / "Manuel_Maintenance_SAN_Projet_Integrateur.pdf"
TEXT_MODEL = os.getenv("MD_TEXT_MODEL", "intfloat/multilingual-e5-small")
IMAGE_MODEL = "sentence-transformers/clip-ViT-B-32"
VISUAL_QUERY_MODEL = "sentence-transformers/clip-ViT-B-32-multilingual-v1"
RERANK_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
VLM_MODEL = os.getenv("MD_VLM_MODEL", "Qwen/Qwen3-VL-2B-Instruct")
EQUIPMENT = "SAN-LAB-2000"
