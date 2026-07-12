"""End-to-end smoke test against a running server (Postgres + Redis + S3)."""

import io
import sys

import httpx
from pypdf import PdfWriter

BASE = "http://localhost:8000"
results: list[tuple[bool, str]] = []


def check(cond: bool, label: str) -> None:
    results.append((cond, label))
    print(f"[{'PASS' if cond else 'FAIL'}] {label}")


def make_pdf(pages: int) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


with httpx.Client(base_url=BASE, timeout=20.0) as c:
    # --- AUTH (sessions in Redis) ---
    r = c.post(
        "/register", json={"email": "alice@example.com", "password": "secret", "name": "Alice"}
    )
    check(r.status_code == 201, f"register -> 201 (got {r.status_code})")
    alice_eid = r.json().get("external_id")
    check(isinstance(alice_eid, int), f"external_id is int ({alice_eid})")
    check(
        c.post("/register", json={"email": "alice@example.com", "password": "x"}).status_code
        == 409,
        "duplicate register -> 409",
    )
    bob_eid = c.post("/register", json={"email": "bob@example.com", "password": "hunter2"}).json()[
        "external_id"
    ]

    check(
        c.post("/login", json={"email": "alice@example.com", "password": "bad"}).status_code == 401,
        "wrong password -> 401",
    )
    alice_token = c.post(
        "/login", json={"email": "alice@example.com", "password": "secret"}
    ).json()["token"]
    bob_token = c.post("/login", json={"email": "bob@example.com", "password": "hunter2"}).json()[
        "token"
    ]
    check(bool(alice_token), "login returns a token")

    r = c.get("/introspect", headers={"Auth": alice_token})
    check(
        r.status_code == 200 and r.json()["external_id"] == alice_eid,
        "introspect resolves token via Redis",
    )
    check("password" not in r.json(), "introspect never leaks password")
    check(c.get("/introspect", headers={"Auth": "nope"}).status_code == 401, "bad token -> 401")

    # --- FILES (content in S3) ---
    ah, bh = {"Auth": alice_token}, {"Auth": bob_token}
    f1 = c.post("/files", headers=ah, json={"filename": "doc1.pdf", "description": "first"}).json()[
        "id"
    ]
    f2 = c.post("/files", headers=ah, json={"filename": "doc2.pdf"}).json()["id"]
    f3 = c.post("/files", headers=ah, json={"filename": "doc3.pdf"}).json()["id"]
    check(isinstance(f1, int), "create file metadata -> id")

    r = c.get(f"/files/{f1}", headers=ah)
    check(
        r.json()["has_content"] is False and r.json()["download_url"] is None,
        "no content, no URL before upload",
    )

    for fid, pages in ((f1, 1), (f2, 2), (f3, 3)):
        rr = c.post(
            f"/files/{fid}",
            headers=ah,
            files={"file": (f"d{fid}.pdf", make_pdf(pages), "application/pdf")},
        )
        check(rr.status_code == 200, f"upload content f{fid} to S3 -> 200")

    r = c.get(f"/files/{f1}", headers=ah)
    info = r.json()
    check(info["has_content"] and info["size_bytes"] > 0, "size read back from S3")
    url = info["download_url"]
    check(bool(url) and "X-Amz-Signature" in url, "pre-signed download URL is returned")

    # The pre-signed URL must actually serve the object, without our API.
    direct = httpx.get(url, timeout=20.0)
    check(
        direct.status_code == 200 and direct.content[:4] == b"%PDF",
        "pre-signed URL downloads the PDF directly from object storage",
    )

    check(len(c.get("/files", headers=ah).json()) == 3, "listing shows Alice's 3 files")
    check(len(c.get("/files", headers=bh).json()) == 0, "Bob's listing is empty (isolation)")
    check(c.get(f"/files/{f1}", headers=bh).status_code == 403, "Bob reading Alice's file -> 403")
    check(c.get("/files/9999", headers=ah).status_code == 404, "unknown file -> 404")

    # --- MERGE (reads bytes from S3, writes result back to S3) ---
    r = c.post("/files/merge", headers=ah, json={"file_ids": [f1, f2, f3]})
    check(r.status_code == 201, f"merge 3 PDFs -> 201 (got {r.status_code})")
    merged = r.json()
    check(
        merged["content_type"] == "application/pdf" and merged["size_bytes"] > 0,
        "merged PDF stored in S3",
    )
    check(bool(merged["download_url"]), "merged file exposes a pre-signed URL")
    m = httpx.get(merged["download_url"], timeout=20.0)
    from pypdf import PdfReader

    check(len(PdfReader(io.BytesIO(m.content)).pages) == 6, "merged PDF has 1+2+3 = 6 pages")

    check(
        c.post("/files/merge", headers=ah, json={"file_ids": [f1]}).status_code == 400,
        "merge <2 -> 400",
    )
    check(
        c.post("/files/merge", headers=bh, json={"file_ids": [f1, f2]}).status_code == 403,
        "Bob merging -> 403",
    )

    # --- DELETE (removes the object too) ---
    check(c.delete(f"/files/{f1}", headers=ah).status_code == 200, "delete -> 200")
    check(c.get(f"/files/{f1}", headers=ah).status_code == 404, "deleted file gone -> 404")
    check(httpx.get(url, timeout=20.0).status_code in (403, 404), "object really removed from S3")

    # --- LOGOUT (token removed from Redis) ---
    check(c.post("/logout", headers=ah).status_code == 200, "logout -> 200")
    check(
        c.get("/introspect", headers=ah).status_code == 401,
        "token invalid after logout (Redis DEL)",
    )
    check(c.get("/files", headers=ah).status_code == 401, "files rejects revoked token")

passed = sum(1 for ok, _ in results if ok)
print(f"\n{passed}/{len(results)} checks passed.")
sys.exit(0 if passed == len(results) else 1)
