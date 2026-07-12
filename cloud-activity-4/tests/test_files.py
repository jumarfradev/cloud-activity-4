"""Files endpoints, with contents stored in S3 and served via pre-signed URLs."""

import io

import httpx
from pypdf import PdfReader


def _create(client, headers, name="doc.pdf"):
    return client.post("/files", headers=headers, json={"filename": name}).json()["id"]


def test_create_file_returns_id_and_owner(client, user):
    external_id, headers = user
    file_id = _create(client, headers)
    info = client.get(f"/files/{file_id}", headers=headers).json()
    assert info["owner_id"] == external_id
    assert info["has_content"] is False
    assert info["download_url"] is None  # nothing uploaded yet


def test_upload_stores_content_in_object_storage(client, user, pdf_bytes):
    _, headers = user
    file_id = _create(client, headers)
    r = client.post(
        f"/files/{file_id}",
        headers=headers,
        files={"file": ("d.pdf", pdf_bytes(1), "application/pdf")},
    )
    assert r.status_code == 200

    info = client.get(f"/files/{file_id}", headers=headers).json()
    assert info["has_content"] and info["size_bytes"] > 0
    assert info["content_type"] == "application/pdf"


def test_presigned_url_serves_the_object_without_the_api(client, user, pdf_bytes):
    _, headers = user
    file_id = _create(client, headers)
    client.post(
        f"/files/{file_id}",
        headers=headers,
        files={"file": ("d.pdf", pdf_bytes(1), "application/pdf")},
    )
    url = client.get(f"/files/{file_id}", headers=headers).json()["download_url"]
    assert url and "X-Amz-Signature" in url

    # Downloaded straight from the object store: no Auth header, no API involved.
    direct = httpx.get(url, timeout=20.0)
    assert direct.status_code == 200
    assert direct.content.startswith(b"%PDF")


def test_listing_is_isolated_per_owner(client, user, pdf_bytes):
    _, alice = user
    _create(client, alice)
    assert len(client.get("/files", headers=alice).json()) >= 1

    import uuid

    email = f"{uuid.uuid4().hex}@x.com"
    client.post("/register", json={"email": email, "password": "p"})
    token = client.post("/login", json={"email": email, "password": "p"}).json()["token"]
    bob = {"Auth": token}
    assert client.get("/files", headers=bob).json() == []


def test_other_users_cannot_read_or_delete(client, user):
    _, alice = user
    file_id = _create(client, alice)

    import uuid

    email = f"{uuid.uuid4().hex}@x.com"
    client.post("/register", json={"email": email, "password": "p"})
    token = client.post("/login", json={"email": email, "password": "p"}).json()["token"]
    bob = {"Auth": token}

    assert client.get(f"/files/{file_id}", headers=bob).status_code == 403
    assert client.delete(f"/files/{file_id}", headers=bob).status_code == 403


def test_unknown_file_is_404(client, user):
    _, headers = user
    assert client.get("/files/999999", headers=headers).status_code == 404


def test_merge_concatenates_pdfs_from_object_storage(client, user, pdf_bytes):
    _, headers = user
    ids = []
    for pages in (1, 2, 3):
        fid = _create(client, headers, f"d{pages}.pdf")
        client.post(
            f"/files/{fid}",
            headers=headers,
            files={"file": (f"d{pages}.pdf", pdf_bytes(pages), "application/pdf")},
        )
        ids.append(fid)

    r = client.post("/files/merge", headers=headers, json={"file_ids": ids})
    assert r.status_code == 201
    merged = r.json()

    content = httpx.get(merged["download_url"], timeout=20.0).content
    assert len(PdfReader(io.BytesIO(content)).pages) == 6  # 1 + 2 + 3


def test_merge_requires_at_least_two_files(client, user, pdf_bytes):
    _, headers = user
    fid = _create(client, headers)
    client.post(
        f"/files/{fid}",
        headers=headers,
        files={"file": ("d.pdf", pdf_bytes(1), "application/pdf")},
    )
    assert client.post("/files/merge", headers=headers, json={"file_ids": [fid]}).status_code == 400


def test_merge_rejects_non_pdf_content(client, user):
    _, headers = user
    ids = []
    for i in range(2):
        fid = _create(client, headers, f"n{i}.txt")
        client.post(
            f"/files/{fid}",
            headers=headers,
            files={"file": (f"n{i}.txt", b"not a pdf", "text/plain")},
        )
        ids.append(fid)
    assert client.post("/files/merge", headers=headers, json={"file_ids": ids}).status_code == 415


def test_delete_removes_metadata_and_the_stored_object(client, user, pdf_bytes):
    _, headers = user
    file_id = _create(client, headers)
    client.post(
        f"/files/{file_id}",
        headers=headers,
        files={"file": ("d.pdf", pdf_bytes(1), "application/pdf")},
    )
    url = client.get(f"/files/{file_id}", headers=headers).json()["download_url"]

    assert client.delete(f"/files/{file_id}", headers=headers).status_code == 200
    assert client.get(f"/files/{file_id}", headers=headers).status_code == 404
    # No orphan object left behind in the bucket.
    assert httpx.get(url, timeout=20.0).status_code in (403, 404)


def test_endpoints_require_a_token(client):
    assert client.get("/files").status_code == 422  # missing Auth header
    assert client.get("/files", headers={"Auth": "bogus"}).status_code == 401
