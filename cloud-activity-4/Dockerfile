# ---------------------------------------------------------------------------
# Base image: only what production needs.
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS base

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# pyproject.toml carries the [tool.aerich] config; migrations/ carries the
# generated migration files. Both are needed by the aerich CLI in-container.
COPY pyproject.toml .
COPY migrations ./migrations
COPY app ./app

EXPOSE 80
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]

# ---------------------------------------------------------------------------
# Dev image: adds tooling + hot reload.
# ---------------------------------------------------------------------------
FROM base AS dev

COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80", "--reload"]
