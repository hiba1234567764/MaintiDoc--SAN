import os,tempfile
from pathlib import Path
# Isolate all DBs and approval secrets from demo/published files.
_runtime=tempfile.TemporaryDirectory(prefix="maintidoc-tests-")
os.environ["MD_WORK_DIR"]=_runtime.name
os.environ["MD_SIGNING_KEY"]="test-key-only-not-for-production-00000000"
os.environ.pop("MD_MCP_URL",None)
os.environ.pop("MD_QDRANT_URL",None)
