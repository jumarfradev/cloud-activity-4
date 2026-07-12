"""Test fixtures.

Spins up the whole stack the API needs (PostgreSQL, Redis and an S3-compatible
server) and runs the real application with uvicorn, so the suite exercises the
actual adapters rather than mocks. In CI these services are provided by the
`services:` block of the GitHub Actions workflow.
"""

import io
import os
import socket
import subprocess
import time

import httpx
import pytest
from pypdf import PdfWriter

HOST = "127.0.0.1"
API_PORT = 8000
S3_PORT = 5000


def _wait(port: int, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as s:
            if s.connect_ex((HOST, port)) == 0:
                return
        time.sleep(0.3)
    raise RuntimeError(f"nothing listening on port {port}")


@pytest.fixture(scope="session")
def env() -> dict:
    e = dict(os.environ)
    e.update(
        POSTGRES_HOST=e.get("POSTGRES_HOST", "localhost"),
        POSTGRES_USER=e.get("POSTGRES_USER", "cloud"),
        POSTGRES_PASSWORD=e.get("POSTGRES_PASSWORD", "cloud"),
        POSTGRES_DB=e.get("POSTGRES_DB", "cloud"),
        SESSION_BACKEND="redis",
        REDIS_HOST=e.get("REDIS_HOST", "localhost"),
        SESSION_TTL_SECONDS="3600",
        STORAGE_BACKEND="s3",
        S3_BUCKET="files",
        S3_ACCESS_KEY="test",
        S3_SECRET_KEY="test",
        S3_ENDPOINT_URL=f"http://{HOST}:{S3_PORT}",
        S3_PUBLIC_ENDPOINT_URL=f"http://{HOST}:{S3_PORT}",
        AUTH_BASE_URL=f"http://{HOST}:{API_PORT}",
        GENERATE_SCHEMAS="true",  # tests create their own schema
        PYTHONPATH=os.getcwd(),
    )
    return e


@pytest.fixture(scope="session", autouse=True)
def s3_server(env):
    proc = subprocess.Popen(
        ["python", "-m", "moto.server", "-p", str(S3_PORT)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    _wait(S3_PORT)
    yield
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="session", autouse=True)
def api(env, s3_server):
    proc = subprocess.Popen(
        [
            "python",
            "-m",
            "uvicorn",
            "app.main:app",
            "--port",
            str(API_PORT),
            "--log-level",
            "warning",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    _wait(API_PORT)
    yield f"http://{HOST}:{API_PORT}"
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture
def client(api):
    with httpx.Client(base_url=api, timeout=20.0) as c:
        yield c


@pytest.fixture
def pdf_bytes():
    def _make(pages: int = 1) -> bytes:
        writer = PdfWriter()
        for _ in range(pages):
            writer.add_blank_page(width=200, height=200)
        buf = io.BytesIO()
        writer.write(buf)
        return buf.getvalue()

    return _make


@pytest.fixture
def user(client):
    """Register + log in a fresh user; returns (external_id, auth headers)."""
    import uuid

    email = f"{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/register", json={"email": email, "password": "secret"})
    external_id = r.json()["external_id"]
    token = client.post("/login", json={"email": email, "password": "secret"}).json()["token"]
    return external_id, {"Auth": token}
