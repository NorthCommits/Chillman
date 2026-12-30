COMING SOON

## API

The proxy exposes:

- `GET /v1/health` — liveness probe.
- `POST /v1/chat/completions` — OpenAI-shaped masked chat. Headers: `Authorization: Bearer <key>`, `X-Chilman-Purpose`, `X-Chilman-User`, optional `X-Chilman-Session`. Body: `{messages, max_tokens?, model?, stream: false}`. Response adds `chilman.masked_counts` and `chilman.unknown_tokens`.
- `PUT /v1/users/{user_ref}/consents/{purpose}` — grant consent (204).
- `DELETE /v1/users/{user_ref}/consents/{purpose}` — withdraw consent (204).
- `GET /v1/users/{user_ref}/events` — list a user's events, scoped to the key's app. Query params: `limit` (1–200, default 50) and `cursor` (opaque, returned as `next_cursor`).
- `DELETE /v1/users/{user_ref}` — erase live data. Returns an `ErasureReceipt` naming the sealed archive (legal_hold_1y, kept for 365 days) and the events (audit_trail) under `retained`.

All routes authenticate with `Authorization: Bearer <api_key>`. Every call — chat and admin — consumes one slot from the same per-key, per-minute quota.

Failure codes: 401 bad key, 403 no consent, 422 bad request (bounded body, never echoes input), 429 rate limit, 502 model error or restore failure after the model call, 503 detection, vault, archive or consent failure (nothing sent to the model), 504 model timeout.

`X-Chilman-Purpose`, `X-Chilman-Session` and the `{purpose}` path parameter match `^[a-z0-9-]{1,64}$`. `X-Chilman-User` and the `{user_ref}` path parameter accept letters, digits, `_`, `-` and `.`, up to 128 characters.

## Log format

One line per event, UTC, in stdout and (when `CHILMAN_LOG_FILE` is set) the rotating file. Example:

```
2026-12-29 13:51:25 UTC  INFO    request_completed  route=/v1/chat/completions status=200 duration=30ms request_id=084dfcc77d4b4f03
```

Fields render in a fixed order: `route`, `status`, `duration`, `request_id`, `app_id`, `exception_class`, `masked_type_counts`. Newlines in values are escaped. Message content, raw identifiers, token mappings, API keys, and model-dump output are never logged.

## Deploy (CDK, no Docker)

The Lambda package is built up front so CDK never invokes Docker. From `backend/`, run:

```
uv run python scripts/build_lambda.py
```

This copies `backend/app/` into `backend/build/lambda/` and installs the runtime wheels there with `pip install --platform manylinux2014_x86_64 --only-binary=:all: --python-version 3.13` for `fastapi`, `pydantic`, `pydantic-settings`, `mangum` and `cryptography`. From `infra/`:

```
uv run pytest        # stack assertions
uv run cdk synth     # uses backend/build/lambda as the Lambda asset
uv run cdk diff      # review before deploying
uv run cdk deploy    # only after the owner approves the diff
```

Before the first deploy, create the SSM parameter once with the AWS CLI:

```
aws ssm put-parameter --name /chilman/hash_secret --type SecureString --value "$(openssl rand -hex 32)"
```

## Local Docker Compose

Chilman runs on AWS Lambda in production. This Compose stack is for local backend development only; it builds the same backend image, runs it with Uvicorn and writes structured logs to a mounted folder so you can tail them from the host.

Walkthrough of `compose.yaml`:

- `services: backend:` — one service named `backend`. Compose targets it with `backend` in commands below.
- `build: context: .` — the build context is the repo root. The image contains only files the Dockerfile copies; everything in `.dockerignore` is excluded.
- `dockerfile: Dockerfile` — points at the Dockerfile at the repo root.
- `env_file: backend/.env` — Compose reads `backend/.env` at run time and passes each key as an environment variable. The file is never baked into the image.
- `environment: CHILMAN_LOG_FILE: /var/log/chilman/chilman.log` — the backend writes a rotating JSON-line log to this path inside the container.
- `ports: "8000:8000"` — the FastAPI app binds to port 8000 inside the container; this forwards host port 8000 to it.
- `volumes:`
  - `${HOME}/.aws:/home/app/.aws:ro` — mounts your host AWS config and credentials read-only so the container can sign requests with your local profile. No AWS keys enter the image.
  - `./.chilman-logs:/var/log/chilman` — mounts a host folder (`.chilman-logs/` under the repo) at the container log path, so the log file survives container restarts and is visible from the host.

On Linux, `./.chilman-logs` is created by the host user; the first `docker compose up` may fail with permission-denied because the container's `app` user (uid 1001) cannot write to it. Fix it once with `mkdir -p .chilman-logs && chmod 777 .chilman-logs` or `sudo chown 1001:1001 .chilman-logs`.

Commands:

- `docker compose up --build` — build the image and start the backend.
- `docker compose logs -f backend` — follow the container's stdout.
- `docker compose down` — stop and remove the container.
