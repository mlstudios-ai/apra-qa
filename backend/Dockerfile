# APRA-QA API image — FastAPI on Lambda via the AWS Lambda Web Adapter (§5).
# The SAME image runs locally (`docker run -p 8080:8080`) and on Lambda; LWA proxies the
# Function URL (RESPONSE_STREAM) to the FastAPI server on $PORT — so local == deployed.
# Container image (not zip): LangGraph + deps exceed the 250MB zip limit (§5).

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app
# Install deps first (cached layer), then the project — no dev group in the image.
# README.md is package metadata (pyproject `readme`); hatchling fails without it.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
RUN uv sync --frozen --no-dev

FROM python:3.12-slim
# Patch base-image OS CVEs (glibc/perl et al.) from the Debian security repo — the slim
# base ships known-vulnerable packages, and the deploy scan gate (CRITICAL=stop) blocks
# on them otherwise. Kept minimal: upgrade only, no new packages, clean the apt cache.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
# Lambda Web Adapter — a Lambda extension that forwards the Function URL to the web server.
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.9.1 /lambda-adapter /opt/extensions/lambda-adapter
ENV PORT=8080 \
    AWS_LWA_INVOKE_MODE=response_stream \
    PYTHONPATH=/app \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY app ./app
EXPOSE 8080
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8080"]
