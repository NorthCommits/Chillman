# Chilman

A privacy proxy that sits between an Indian app and a large language model. It masks personal identifiers before the model sees them, restores them in the reply, records consent, and handles erasure.

## The problem

India's Digital Personal Data Protection Act makes an app answerable for what its processors do with user data. Sending chats and KYC text straight to an LLM makes the model a processor of that data. Chilman is one of the controls an app can put between itself and the model so that raw identifiers do not travel to the model in the first place.

Chilman helps a team meet some DPDP duties. It is not a compliance product and is not marketed as one. Legal reading of the Act, Rules and timelines in `docs/PRD.md` is from secondary sources.

## Status

Honest snapshot on 2026-12-31.

| Part | State |
|---|---|
| Core proxy: detect, tokenise, consent, vault, archive, events, restore | Built and tested |
| OpenAI-shaped chat route, admin routes (consent, events, erasure) | Built and tested |
| Structured logging, local Docker Compose | Built |
| AWS CDK stack and Lambda packaging (no Docker) | Deployed to `ap-south-1` |
| LLM provider | OpenAI-compatible by default (Groq's `openai/gpt-oss-20b` at `https://api.groq.com/openai/v1`); AWS Bedrock is wired up but its own account-level access is still pending |
| Benchmark, playground, scoreboard | Not built |
| Red-team agent, website, console, generative UI | Not built |

All test suites are run with local moto fakes and do not call AWS.

## How a request flows

![Chilman request flow: client, auth, consent, mask and tokenise, vault and sealed archive, Bedrock, restore, back to client](docs/images/request-flow.png)

Every check that can reject a request runs before the model is called. If detection, vault, archive or consent fails, nothing is sent to the model. The pipeline is a fixed sequence in plain Python; no agent reads the raw text.

1. API key and per-minute quota (401 or 429).
2. Consent for this user and purpose (403 on withdrawal).
3. Detect and tokenise every message, including the system prompt.
4. Save the token mappings in the vault and write a sealed copy to the archive.
5. Call the configured model with masked text only, with an output cap. The provider is selected by `CHILMAN_MODEL_PROVIDER`: `openai_compatible` (default) uses the openai SDK against `CHILMAN_LLM_BASE_URL`; `bedrock` uses the AWS SDK against a model in `CHILMAN_MODEL_REGION`.
6. Restore tokens in the reply, write an event with counts and outcome, return the reply.

Blocked and failed calls from a known key also write an event, so events are the single audit record.

## What is masked, and what is not

Detection is rule-based. Each rule sits in `backend/app/detect/rules.py` with tests in `backend/tests/test_rules.py`.

| Type | Notes |
|---|---|
| Aadhaar | 12 digits with any mix of spaces and hyphens. Accepted on a Verhoeff checksum or an "aadhaar" / "आधार" context word within 20 characters. Devanagari digits accepted |
| PAN | Five letters, four digits, one letter, any case |
| Phone | 10 digits starting 6, 7, 8 or 9, with optional `+91`, `91` or `0` prefix. Devanagari digits accepted |
| UPI | `local@provider` with no dot in the suffix |
| Email | `local@domain.tld` |
| Bank account | 9 to 18 digits with an "account", "a/c", "khata" or "खाता" context word within 40 characters |
| IFSC | Four letters, a zero, six alphanumerics |

**Not masked.** Names and addresses are not detected. If the user writes a name, the model sees the name. This is a P1 item in `docs/PRD.md`. Over-masking is preferred over under-masking, so tokens from user-typed text that look like `<PAN_1>` are preserved and surfaced in `unknown_tokens`.

**Where the data goes.** Data at rest (DynamoDB, KMS, S3, SSM) is in `ap-south-1` (Mumbai) and always stays on `AWS_REGION`. The LLM is called wherever `CHILMAN_MODEL_PROVIDER` points. The default is `openai_compatible` with Groq (`https://api.groq.com/openai/v1`), which runs inference in the US: masked prompts leave India to reach it. Identifiers caught by the rules are tokenised, but names and addresses are not and would travel in cleartext. `CHILMAN_MODEL_PROVIDER=bedrock` uses AWS Bedrock in `CHILMAN_MODEL_REGION` instead; keeping that at `ap-south-1` keeps prompts in India, and a non-India value (for example `us-west-2`) has the same cross-border effect as the Groq path.

## API

Every route authenticates with `Authorization: Bearer <api_key>`. The admin routes (consent, events, erasure) are scoped to the key's app and consume one slot from the same per-key, per-minute quota as a chat call, so a key cannot sidestep its limit by hitting admin routes.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/v1/health` | Liveness |
| `POST` | `/v1/chat/completions` | Masked chat, OpenAI shape |
| `PUT` | `/v1/users/{user_ref}/consents/{purpose}` | Grant consent (204) |
| `DELETE` | `/v1/users/{user_ref}/consents/{purpose}` | Withdraw consent (204) |
| `GET` | `/v1/users/{user_ref}/events` | Paginated event history, scoped to the key's app |
| `DELETE` | `/v1/users/{user_ref}` | Erase live data, return a receipt |

### Headers on chat

| Header | Required | Pattern |
|---|---|---|
| `Authorization: Bearer <key>` | Yes | API key |
| `X-Chilman-User` | Yes | Letters, digits, `_`, `-`, `.`, up to 128 characters |
| `X-Chilman-Purpose` | Yes | `^[a-z0-9-]{1,64}$` |
| `X-Chilman-Session` | No | Same pattern as purpose. Defaults to the request id |

The `{user_ref}` and `{purpose}` path parameters follow the same patterns.

### Pagination

`GET /v1/users/{user_ref}/events` takes `limit` (1 to 200, default 50) and `cursor` (opaque, from the previous response's `next_cursor`). An invalid or forged cursor returns 422. A cursor minted for another user returns 422.

### Error codes

| Status | Meaning |
|---|---|
| 401 | Bad or missing API key |
| 403 | No consent for this user and purpose |
| 422 | Bad request. The body never echoes the input |
| 429 | Per-key rate limit |
| 502 | Model error, empty model output, or restore failure after the model call |
| 503 | Detection, vault, archive or consent failure. Nothing was sent to the model |
| 504 | Model timeout |

### Example

Request:

```
POST /v1/chat/completions
Authorization: Bearer ck_live_...
X-Chilman-User: alice-1
X-Chilman-Purpose: support
Content-Type: application/json

{
  "messages": [
    {"role": "user", "content": "My PAN is ABCPE1234F. Can you confirm?"}
  ],
  "max_tokens": 128
}
```

Response (`200`):

```json
{
  "id": "0b1cafe8d1234567",
  "object": "chat.completion",
  "created": 1767081600,
  "model": "openai.gpt-oss-20b-1:0",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "Noted ABCPE1234F."},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 42, "completion_tokens": 6, "total_tokens": 48},
  "chilman": {
    "masked_counts": {"PAN": 1},
    "unknown_tokens": []
  }
}
```

The model saw `Noted <PAN_1>`. Chilman swapped the token back on the way out.

## Local setup

### Prerequisites

- Python 3.13
- [uv](https://docs.astral.sh/uv/)
- An AWS profile with DynamoDB, KMS and S3 access for local use. Test suites use moto and need no real AWS

### Environment file

Copy `backend/.env.example` to `backend/.env` and fill the values. Keys and what they are for:

| Key | Notes |
|---|---|
| `AWS_PROFILE` | Local profile name. Lambda leaves this unset and uses its role |
| `AWS_REGION` | `ap-south-1` for the main deployment |
| `CHILMAN_MODEL_PROVIDER` | `openai_compatible` (default) or `bedrock` |
| `CHILMAN_MODEL_ID` | Model id for the active provider. Groq: `openai/gpt-oss-20b`. Bedrock: `openai.gpt-oss-20b-1:0` |
| `CHILMAN_LLM_BASE_URL` | Required when provider is `openai_compatible`. Groq: `https://api.groq.com/openai/v1` |
| `CHILMAN_LLM_API_KEY` | Required when provider is `openai_compatible`. Set locally. Never logged |
| `CHILMAN_LLM_API_KEY_PARAMETER` | SSM SecureString name for the LLM API key on Lambda. Empty locally |
| `CHILMAN_MAIN_TABLE` | Main DynamoDB table name |
| `CHILMAN_KEYS_TABLE` | Keys table name |
| `CHILMAN_HASH_SECRET` | 64-hex secret for the user-id HMAC. Generate with `openssl rand -hex 32` |
| `CHILMAN_LOG_FILE` | Optional. Absolute path to a rotating log file. Lambda leaves this empty and relies on CloudWatch |
| `CHILMAN_KMS_KEY_ID` | KMS key the vault wraps per-user data keys with. Needed for local runs too, not only for the Lambda. Filled in after the first CDK deploy |
| `CHILMAN_ARCHIVE_KMS_KEY_ID` | Separate KMS key for the sealed archive, from the first CDK deploy. Needed locally |
| `CHILMAN_ARCHIVE_BUCKET` | S3 bucket the sealed archive writes to, from the first CDK deploy. Needed locally |
| `CHILMAN_HASH_SECRET_PARAMETER` | SSM SecureString name on Lambda. Empty locally |
| `CHILMAN_MODEL_REGION` | Optional. Region for the Bedrock client only. Defaults to `AWS_REGION` |

Never commit `.env`. `.env.example` has the same keys with no values.

### AWS resources needed locally

Table names and key ids point at real AWS resources. Create them once, or point the env at test resources and let moto handle the rest in tests. The authoritative source of names and their keys is `docs/technical-design.md` under `Data model`.

If you sign in with AWS's own `aws login` (the SSO-style command that writes short-lived credentials to the shared config), boto3 needs the CRT credential provider. `boto3[crt]` is already in the backend's dev dependency group, so `uv sync` picks it up. When running one-off scripts outside a synced env, pass it explicitly:

```
uv run --with "boto3[crt]" python -m scripts.create_api_key --app-id my-app --owner-id me --requests-per-minute 60
```

### Create an API key

From `backend/`:

```
uv run python -m scripts.create_api_key --app-id my-app --owner-id me --requests-per-minute 60
```

The key is printed once. Only its hash is stored. Record it, then send it in `Authorization: Bearer <key>`.

### Run the server

From `backend/`:

```
uv sync
uv run uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
```

Then `curl http://localhost:8000/v1/health` should return `{"status":"ok"}`.

## Logs

One line per event, UTC, in stdout and (when `CHILMAN_LOG_FILE` is set) a rotating file. Plain text, space-separated `key=value` pairs. Example:

```
2026-12-29 13:51:25 UTC  INFO    request_completed  route=/v1/chat/completions status=200 duration=30ms request_id=084dfcc77d4b4f03
```

Fields render in a fixed order: `route`, `status`, `duration`, `request_id`, `app_id`, `exception_class`, `provider_error_code`, `masked_type_counts`. Newlines in values are escaped. Message content, raw identifiers, token mappings, API keys and model-dump output are never logged. The only emission path is `safe_log(logger, level, event, LogFields)` in `app.core.logging`; `LogFields` forbids extra fields, so there is no free-text slot.

On a model error, the `chilman_error` line carries only a status or error code from the provider (for example `provider_error_code=429` from the OpenAI-compatible client, or `provider_error_code=ThrottlingException` from the Bedrock client), never the provider's error message, which can quote the request body. The HTTP response stays a plain `{"error": "proxy_error", "reason": "model_error", "request_id": ...}`. Third-party loggers are kept at `WARNING` so their INFO never fires: `mangum`, `botocore`, `openai`, `httpx`, `httpx2`, `httpcore`. When one does log at warning, the handler prints `unstructured logger=<name>` without the message body.

## Docker Compose

The proxy runs on AWS Lambda in production. The Compose stack is for local backend development only: it builds the backend image, runs it with Uvicorn and writes logs to a host-visible folder. Dev dependencies, including `boto3[crt]`, are included in the Compose image so the container can use short-lived `aws login` credentials from the mounted `~/.aws`.

This project's conventions forbid an agent from starting or stopping containers; run these yourself:

```
docker compose up --build
docker compose logs -f backend
docker compose down
```

`compose.yaml` keeps `backend/.env` on the host (`env_file`) and mounts `~/.aws` read-only so the container signs with your local profile. No AWS keys enter the image. A host folder `./.chilman-logs` is mounted at `/var/log/chilman`. On Linux the host user may need to `chmod 777 .chilman-logs` or `chown 1001:1001 .chilman-logs` once before the first `up`.

## Tests

Backend, from `backend/`:

```
uv run pytest -q
```

Infra, from `infra/`:

```
uv run pytest -q
```

Both suites run on moto and need no AWS access. The live test `tests/live/test_deployed.py` runs when `CHILMAN_LIVE_URL` and `CHILMAN_LIVE_API_KEY` are set and is skipped otherwise. The stack is deployed to `ap-south-1`, but live chat is blocked until AWS Bedrock access for `openai.gpt-oss-20b-1:0` is granted.

## Deploy with CDK (no Docker)

The Lambda package is built up front so CDK never invokes Docker.

From `backend/`:

```
uv run python scripts/build_lambda.py
```

This copies `backend/app/` into `backend/build/lambda/` and installs the runtime packages there. It uses `uv export --no-dev --no-emit-project --no-hashes --prune boto3 --prune uvicorn` to pin from `uv.lock`, then `uv pip install --target backend/build/lambda --python-platform x86_64-manylinux2014 --python-version 3.13 --requirement requirements.txt`. `boto3` is skipped because the Lambda runtime provides it; `uvicorn` because Mangum replaces it.

Before the first deploy, create the two secrets once in SSM Parameter Store with the AWS CLI. The names must match `CHILMAN_HASH_SECRET_PARAMETER` and (for the openai-compatible provider) `CHILMAN_LLM_API_KEY_PARAMETER` on the function (defaults `/chilman/hash_secret` and `/chilman/llm_api_key`):

```
aws ssm put-parameter --name /chilman/hash_secret --type SecureString --value "$(openssl rand -hex 32)"
aws ssm put-parameter --name /chilman/llm_api_key --type SecureString --value "<your Groq API key>"
```

The stack grants the Lambda role `ssm:GetParameter` on only the parameters its provider needs, and grants `bedrock:InvokeModel` only when `CHILMAN_MODEL_PROVIDER=bedrock`.

Then, from `infra/`:

```
uv run pytest        # stack assertions
uv run cdk synth     # uses backend/build/lambda as the Lambda asset
uv run cdk diff      # review before deploying
uv run cdk deploy    # only after the diff is approved
```

The stack always deploys to `ap-south-1`; the region is hard-coded in `infra/app.py` and does not read `CDK_DEFAULT_REGION`. The Lambda has an explicit CloudWatch log group with 30 day retention, created by the stack (no deprecated `logRetention` custom resource).

## Project layout

```
backend/
  app/
    main.py             FastAPI factory, health, error handlers
    lambda_handler.py   Mangum entry point, isolated so SSM loads before Settings
    api/                routes, schemas, dependencies
    core/               settings, aws session, pipeline, errors, identity, logging
    detect/             identifier types, checksums, rule detector
    tokens/             tokenise and restore
    apps/               app ownership and API keys
    consent/            consent records
    vault/              per-user data keys and token mappings
    archive/            sealed S3 writer (write-only from the app role)
    audit/              event log with pagination
    llm/                ModelClient interface, Bedrock client, OpenAI-compatible client
  scripts/
    build_lambda.py     Lambda packaging without Docker
    create_api_key.py   Mint an API key for one app
  tests/
infra/
  app.py                CDK entrypoint, region pinned to ap-south-1
  stacks/chilman_stack.py
  tests/
docs/
  PRD.md
  technical-design.md
  engineering-standards.md
  2026-12-29-chilman-core-proxy.md
```

## Links

- `docs/PRD.md`: product requirements, landscape, milestones
- `docs/technical-design.md`: backend design, data model, IAM, packaging, security
- `docs/engineering-standards.md`: environment keys, naming, privacy rules, git workflow
- `docs/2026-12-29-chilman-core-proxy.md`: task-by-task build plan for the core proxy
