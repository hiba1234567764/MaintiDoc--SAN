FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/home/app/.cache/huggingface MD_WORK_DIR=/home/app/runtime MD_LLM_BACKEND=api
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgomp1 curl && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 app
WORKDIR /home/app/project
COPY requirements.txt .
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision && pip install -r requirements.txt
COPY --chown=app:app . .
RUN mkdir -p /home/app/runtime /home/app/.cache/huggingface && chown -R app:app /home/app
USER app
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s CMD curl -f http://localhost:7860/_stcore/health || exit 1
CMD ["streamlit","run","app.py","--server.address=0.0.0.0","--server.port=7860","--server.headless=true","--server.maxUploadSize=5"]
