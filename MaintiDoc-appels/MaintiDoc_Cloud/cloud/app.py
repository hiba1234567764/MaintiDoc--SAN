"""Community Cloud entrypoint. Run the original app with cloud-specific settings."""
import os
import sys
import runpy
from pathlib import Path

import streamlit as st

# Access secrets explicitly before importing the application or its config module.
# Values are received through the private hosting settings, never stored in Git.
for key in (
    "MD_SIGNING_KEY", "MD_READER_PASSWORD", "MD_TECH_PASSWORD",
    "MD_LLM_BACKEND", "MD_API_BASE", "MD_API_MODEL", "MD_API_KEY",
    "GEMINI_API_KEY", "GEMINI_LIVE_MODEL", "GEMINI_VOICE",
    "SIMLI_API_KEY", "SIMLI_FACE_ID", "SIMLI_MAX_SECONDS",
    "MD_STT_MODEL", "MD_STT_LANG", "MD_TTS_VOICE",
):
    try:
        value = st.secrets.get(key)
    except (FileNotFoundError, KeyError):
        value = None
    if value is not None:
        os.environ[key] = str(value)

os.environ["MD_LOW_MEMORY"] = "1"
os.environ.setdefault("MD_LLM_BACKEND", "api")
os.environ.setdefault("MD_WORK_DIR", "/tmp/maintidoc_runtime")
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
root = Path(__file__).resolve().parents[1]
if str(root) not in sys.path:
    sys.path.insert(0, str(root))
runpy.run_path(str(root / "app.py"), run_name="__main__")
