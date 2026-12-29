COMING SOON

## API

The proxy exposes:

- `GET /v1/health` — liveness probe.
- `POST /v1/chat/completions` — OpenAI-shaped masked chat. Headers: `X-Chilman-Api-Key`, `X-Chilman-Purpose`, `X-Chilman-User`. Body: `{messages, max_tokens?, model?, session_id?, stream: false}`. Response adds `chilman.masked_counts` and `chilman.unknown_tokens`.
- `DELETE /v1/users/{user_ref}` — erase live data for a user. Returns an `ErasureReceipt` naming the sealed archive under `retained` (legal_hold_1y, kept for 365 days).

Failure codes: 401 bad key, 403 no consent, 422 bad request (bounded body, never echoes input), 429 rate limit, 502 model error, 503 detection/vault/archive failure (nothing sent to the model), 504 model timeout.

`X-Chilman-Purpose`, `X-Chilman-User`, `user_ref` and `session_id` must match `^[a-z0-9-]{1,64}$`.

## Log format

One line per event, UTC, in stdout and (when `CHILMAN_LOG_FILE` is set) the rotating file. Example:

```
2026-12-29 13:13:17 UTC  INFO   request_completed  route=/v1/health status=200 duration=1ms request_id=084dfcc77d4b4f03
```

Fields render in a fixed order: `route`, `status`, `duration`, `request_id`, `app_id`, `exception_class`, `masked_type_counts`. Newlines in values are escaped. Message content, raw identifiers, token mappings, API keys, and model-dump output are never logged.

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
