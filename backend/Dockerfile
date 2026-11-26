FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY backend /app/backend
COPY mcp_server /app/mcp_server
COPY sample_data /app/sample_data
RUN useradd --create-home onto && mkdir -p /app/.ontobridge && chown onto /app/.ontobridge
USER onto
CMD ["python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8000"]

