FROM python:3.12-slim AS build
WORKDIR /opt/ai
COPY pyproject.toml uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.13.15 \
    && uv sync --locked --no-cache --no-dev --no-install-project --no-python-downloads

FROM python:3.12-slim
WORKDIR /opt/ai
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/ai/.venv/bin:${PATH}"
COPY --from=build /opt/ai/.venv .venv
COPY app app
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
