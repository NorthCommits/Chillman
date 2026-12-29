COMING SOON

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

Commands:

- `docker compose up --build` — build the image and start the backend.
- `docker compose logs -f backend` — follow the container's stdout.
- `docker compose down` — stop and remove the container.
