# Cloud Computing · Activity 4 · Redis cache + S3 object storage

Authentication and file-storage HTTP API. Building on the hexagonal architecture
of Activity 3, this deliverable moves the two remaining pieces of state to the
storage systems they belong in:

| Data | Storage | Why |
| --- | --- | --- |
| Users, file metadata | **PostgreSQL** (Tortoise ORM) | relational, transactional |
| Session tokens | **Redis** | short-lived key/value; TTL expiry; shared across workers |
| File contents | **S3 / MinIO** | large blobs; served to clients via pre-signed URLs |

Every persistence service is **interchangeable through dependency injection**:
flip one environment variable and the same domain code runs on a different
backend.

```
SESSION_BACKEND=redis | memory
STORAGE_BACKEND=s3    | local
```

## Why these choices

**Redis for sessions.** Tokens are short-lived, high-churn key/value data — a bad
fit for a relational table. Redis gives us two things for free: (1) sessions live
outside the process, so the API can run **several workers/replicas** and any of
them can validate any token; (2) **expiration is native** (`SET ... EX`), so
sessions die on their own with no cleanup job anywhere in our code.

**S3 for file contents.** Blobs must never go into the relational database. S3
also lets us hand out **pre-signed URLs**: a time-limited link with which the
client downloads the object *straight from the object store*, so the bytes never
stream through our API. `GET /files/{id}` therefore returns a `download_url`.

## Architecture

```
        api/                       domain/                    persistence/
   ┌───────────────┐        ┌──────────────────┐      ┌──────────────────────────┐
   │ FastAPI router│───────▶│ controllers      │─────▶│ user_postgres  (Tortoise)│
   │ Pydantic      │        │ ports  (abc.ABC) │      │ session_redis  (Redis)   │
   └───────────────┘        │ business objects │      │ session_memory (dict)    │
           ▲                └──────────────────┘      │ file_postgres  (Tortoise)│
           │                         ▲                │ file_storage_s3 (boto3)  │
      DomainError→HTTP      dependency_injection/     │ file_storage_local (disk)│
                            (chooses the adapters)    │ auth_http (httpx)        │
                                                      │ pdf_merger (pypdf)       │
                                                      └──────────────────────────┘
```

The domain imports **no** framework: not FastAPI, not Tortoise, not boto3, not
redis. It depends only on the ports, so swapping Redis for something else means
writing one class — the domain does not change.

## Running it

```bash
docker compose --profile tools run --rm migrate   # create the schema (aerich upgrade)
docker compose up backend                         # API + Postgres + Redis + MinIO
```

- API / Swagger: http://localhost:8000/docs
- MinIO console: http://localhost:9001 (minioadmin / minioadmin)

The bucket is created automatically on startup. To generate a migration after a
model change: `docker compose --profile tools run --rm make_migrations`.

## Tests

```bash
pytest          # 22 tests: auth, files, S3 pre-signed URLs, Redis TTL
```

The suite boots its own S3 server and uvicorn instance and runs against **real**
Postgres and Redis — it exercises the actual adapters, not mocks.

## API

Tokens always travel in the `Auth` header.

| Method | Path | Success | Errors |
| --- | --- | --- | --- |
| POST | `/register` | 201 | 409, 422 |
| POST | `/login` | 200 + token | 401 |
| POST | `/logout` | 200 | 401 |
| GET | `/introspect` | 200 + user | 401 |
| GET | `/files` | 200 (list) | 401 |
| POST | `/files` | 201 + id | 401, 422 |
| GET | `/files/{id}` | 200 + **download_url** | 401, 403, 404 |
| POST | `/files/{id}` | 200 (upload to S3) | 401, 403, 404 |
| DELETE | `/files/{id}` | 200 | 401, 403, 404 |
| POST | `/files/merge` | 201 + merged file | 400, 401, 403, 404, 415 |

Creating a file is two steps: `POST /files` registers the metadata, then
`POST /files/{id}` uploads the content into the object store.

## CI/CD (GitHub Actions)

| Workflow | Trigger | What it does |
| --- | --- | --- |
| `format.yml` | pull request | `black --check` + `ruff` (the format gate the activity asks for) |
| `tests.yml` | pull request | runs pytest against Postgres + Redis service containers |
| `docker-publish.yml` | push to `main`, tags | builds the production image and pushes it to **Docker Hub** |

`docker-publish.yml` needs two repository secrets: `DOCKERHUB_USERNAME` and
`DOCKERHUB_TOKEN` (a Docker Hub access token). It publishes the `base` stage —
the production image, without dev tooling.

## Implementation notes

- **boto3 is synchronous**, so every S3 call is dispatched with
  `asyncio.to_thread` to avoid blocking the event loop.
- Pre-signed URLs are signed with `S3_PUBLIC_ENDPOINT_URL` (`localhost:9000`),
  not the in-network endpoint (`minio:9000`), otherwise the browser could not
  resolve the host.
- The storage port speaks **keys and bytes**, not filesystem paths: an object
  store has no filesystem, and a path-based contract would have leaked the
  local-disk implementation into the domain.
- Deleting a file removes both the metadata row and the stored object, so no
  orphan blobs are left in the bucket.

## Delivery

```bash
git add . && git commit -m "Activity 4: Redis cache + S3 object storage"
git push
git rev-parse HEAD      # hash to include in the submission text
```
