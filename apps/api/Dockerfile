# Built from the top of the repository, for the lock file. .dockerignore decides what gets in.
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
RUN pip install --no-cache-dir --disable-pip-version-check uv==0.12.16
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY apps/api/pyproject.toml apps/api/
RUN uv sync --locked --no-dev --no-cache --no-python-downloads --package research-floor-api
COPY apps/api apps/api
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app/apps/api PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --system floor
USER floor
# 0.0.0.0 is inside the container only. compose.yaml publishes the port on 127.0.0.1.
CMD ["uvicorn", "floor.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
