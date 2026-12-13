# Backend image for Azure Container Apps. Build from the repository root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

# Only what the API reads at runtime. See .dockerignore for what stays out.
COPY backend ./backend
COPY templates ./templates
COPY ScopePilot_documentation_v04/mockdata ./ScopePilot_documentation_v04/mockdata

# Run state (files under runs/). Lost when the container restarts; see ADR-069.
RUN mkdir -p /app/runs

EXPOSE 8000
CMD ["uvicorn", "scopepilot.api:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
