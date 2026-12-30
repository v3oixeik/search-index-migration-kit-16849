FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/workspace/workspace
WORKDIR /workspace
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY workspace/ ./workspace/
COPY db/ ./db/
COPY fixtures/ ./fixtures/
COPY instruction.md ./
CMD ["python3", "-m", "search_migrate.http_service"]
