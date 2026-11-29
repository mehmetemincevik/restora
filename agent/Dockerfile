FROM python:3.12-slim
# yazı tipi (PDF) + OpenCV'nin çalışma kitaplığı (yüz/plaka bulanıklaştırma)
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app/agent
COPY pyproject.toml .
COPY restora_agent ./restora_agent
RUN pip install --no-cache-dir .
ENV DATA_DIR=/app/data STORAGE_DIR=/app/storage
EXPOSE 8001
HEALTHCHECK --interval=10s --timeout=5s --retries=12 CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8001/health')"
CMD ["uvicorn", "restora_agent.main:app", "--host", "0.0.0.0", "--port", "8001"]
