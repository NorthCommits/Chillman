# Chilman

A privacy proxy that sits between an Indian app and a large language model. It masks personal identifiers before the model sees them, restores them in the reply, records consent, and handles erasure.

## What Chilman is

Chilman is one control a team can put between its app and an LLM. The proxy detects Indian identifiers with rule-based patterns, swaps them for tokens, calls the model with masked text, then swaps the tokens back on the way out. Every request writes an event for later audit.

**What it is not.**

- Not a compliance product. The DPDP context in `docs/PRD.md` is from secondary sources.
- Not a general-purpose PII remover. The detector targets Indian identifiers and is deliberately rule-based.
- Not a name or address redactor. Those are not detected today (see below).
- Not a model. Chilman calls an LLM; it does not host one.

## Status

Snapshot on 2026-12-31.

| Part | State |
|---|---|
| Core proxy: detect, tokenise, consent, vault, archive, events, restore | Built and tested |
| Chat and admin routes | Built, tested and deployed to `ap-south-1` |
| Playground route (`POST /v1/playground/run`) | Built and tested, not deployed |
| Benchmark harness (plan 2): dataset, scorer, five detector setups | Built; test split frozen and scored once, see [docs/benchmark.md](docs/benchmark.md) |
| Web playground (Vite + React) | Built, not deployed |
| CDK stacks | Core proxy stack deployed to `ap-south-1`; the web (S3 + CloudFront) stack is not deployed |
| LLM provider | OpenAI-compatible by default (Groq's `openai/gpt-oss-20b`); Bedrock is wired |
| Live Bedrock chat | Waiting on account-level access for `openai.gpt-oss-20b-1:0` in `ap-south-1` |
| Benchmark Comprehend detector | Blocked by an account policy on this account |
| Red-team agent, console, generative UI | Not built |

All test suites run on moto fakes and do not call AWS.

## How a request flows

![Chilman request flow: client, auth, consent, mask and tokenise, vault and sealed archive, model call, restore, back to client](docs/images/request-flow.png)

Every check that can reject a request runs before the model is called. If detection, vault, archive or consent fails, nothing is sent to the model.

1. Authenticate the API key and account the per-minute quota (401 or 429).
2. Check consent for this user and purpose (403 on withdrawal).
3. Detect and tokenise every message, including the system prompt.
4. Save token mappings in the per-user vault and write a sealed copy to the archive.
5. Call the configured model with masked text only. `CHILMAN_MODEL_PROVIDER=openai_compatible` (default) sends the request to `CHILMAN_LLM_BASE_URL` using the OpenAI SDK; `bedrock` calls Bedrock in `CHILMAN_MODEL_REGION`.
6. Restore tokens in the reply, write an event with counts and outcome, return the reply.

Blocked and failed calls from a known key also write an event, so events are the single audit record.

## What is masked, and what is not

Detection is rule-based. Each rule sits in `backend/app/detect/rules.py` with tests in `backend/tests/test_rules.py`.

| Type | Notes |
|---|---|
| Aadhaar | 12 digits with any mix of spaces and hyphens. Accepted on a Verhoeff checksum or an `aadhaar` / `आधार` context word within 20 characters. Devanagari digits accepted |
| PAN | Five letters, four digits, one letter, any case |
| Phone | 10 digits starting 6, 7, 8 or 9, with optional `+91`, `91` or `0` prefix. Devanagari digits accepted |
| UPI | `local@provider` with no dot in the suffix |
| Email | `local@domain.tld` |
| Bank account | 9 to 18 digits with an `account`, `a/c`, `khata` or `खाता` context word within 40 characters |
| IFSC | Four letters, a zero, six alphanumerics |

**Names and addresses are not masked.** If a user writes a name, the model sees the name.

**Where the data goes.** Data at rest (DynamoDB, KMS, S3, SSM) stays in `ap-south-1`. The LLM is called wherever the active provider points. The default provider (Groq) runs inference in the United States, so masked prompts leave India. `CHILMAN_MODEL_PROVIDER=bedrock` with `CHILMAN_MODEL_REGION=ap-south-1` keeps prompts in Mumbai; a non-India Bedrock region has the same cross-border effect as the Groq path.

## API

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/v1/health` | none | Liveness |
| `POST` | `/v1/chat/completions` | API key | Masked chat, OpenAI shape |
| `POST` | `/v1/playground/run` | none | One-shot masking demo for the web playground |
| `PUT` | `/v1/users/{user_ref}/consents/{purpose}` | API key | Grant consent (204) |
| `DELETE` | `/v1/users/{user_ref}/consents/{purpose}` | API key | Withdraw consent (204) |
| `GET` | `/v1/users/{user_ref}/events` | API key | Paginated event history |
| `DELETE` | `/v1/users/{user_ref}` | API key | Erase live data, return a receipt |

Authenticated routes share one per-key, per-minute quota, so admin routes cannot sidestep the limit. Admin paths follow `^[a-zA-Z0-9_.-]{1,128}$` for `user_ref` and `^[a-z0-9-]{1,64}$` for `purpose`.

### Chat headers

| Header | Required |
|---|---|
| `Authorization: Bearer <api-key>` | Yes |
| `X-Chilman-User` | Yes, letters, digits, `_`, `-`, `.`, up to 128 characters |
| `X-Chilman-Purpose` | Yes, `^[a-z0-9-]{1,64}$` |
| `X-Chilman-Session` | No, defaults to the request id |

### Error shape

```json
{ "error": "proxy_error", "reason": "model_error", "request_id": "084dfcc77d4b4f03" }
```

| Status | Meaning |
|---|---|
| 401 | Bad or missing API key |
| 403 | No consent for this user and purpose |
| 422 | Bad request. The body never echoes the input |
| 429 | Per-key rate limit, or per-IP playground limit |
| 502 | Model error, empty model output, or restore failure |
| 503 | Detection, vault, archive or consent failure. Nothing was sent to the model |
| 504 | Model timeout |

### Example

```
POST /v1/chat/completions
Authorization: Bearer ck_live_...
X-Chilman-User: alice-1
X-Chilman-Purpose: support
Content-Type: application/json

{
  "messages": [{"role": "user", "content": "My PAN is ABCPE1234F. Can you confirm?"}],
  "max_tokens": 128
}
```

```json
{
  "id": "0b1cafe8d1234567",
  "object": "chat.completion",
  "model": "openai/gpt-oss-20b",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "Noted ABCPE1234F."},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 42, "completion_tokens": 6, "total_tokens": 48},
  "chilman": {"masked_counts": {"PAN": 1}, "unknown_tokens": []}
}
```

The model saw `Noted <PAN_1>`. Chilman swapped the token back on the way out.

## Local setup

### Prerequisites

- Python 3.13
- [uv](https://docs.astral.sh/uv/)
- Node 20+ for the web app
- Docker only if you want to run the Compose stack

### Environment file

Copy `backend/.env.example` to `backend/.env` and fill the values. `CHILMAN_LLM_API_KEY` is required locally when the provider is `openai_compatible` (Groq). Full key reference lives in `docs/engineering-standards.md`. Never commit `.env`.

### AWS resources

The backend needs real DynamoDB tables, two KMS keys and an S3 bucket to run against anything except the test suite. Create them with the CDK deploy below. The stack does not publish the created ids as CloudFormation outputs; list them after deploy:

```
aws cloudformation list-stack-resources --stack-name ChilmanStack --region ap-south-1
```

Copy the physical ids into `backend/.env`:

| Logical id | Environment variable |
|---|---|
| `MainTable` | `CHILMAN_MAIN_TABLE` |
| `KeysTable` | `CHILMAN_KEYS_TABLE` |
| `UserDataKey` | `CHILMAN_KMS_KEY_ID` |
| `ArchiveKey` | `CHILMAN_ARCHIVE_KMS_KEY_ID` |
| `ArchiveBucket` | `CHILMAN_ARCHIVE_BUCKET` |

If you sign in with `aws login`, boto3 needs the CRT provider. `boto3[crt]` is in the dev dependency group, so a plain `uv sync` picks it up. Standalone scripts need the extra explicitly:

```
uv run --with "boto3[crt]" python -m scripts.create_api_key --app-id my-app --owner-id me --requests-per-minute 60
```

### Create an API key

From `backend/`:

```
uv run python -m scripts.create_api_key --app-id my-app --owner-id me --requests-per-minute 60
```

The key is printed once; only its hash is stored.

### Run the backend

From `backend/`:

```
uv sync
uv run uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
```

Then `curl http://localhost:8000/v1/health` returns `{"status":"ok"}`.

## Docker Compose

Chilman's convention forbids an agent from starting containers. Run these yourself from the repo root:

```
docker compose up --build
docker compose logs -f backend
docker compose down
```

`compose.yaml` loads `backend/.env`, mounts `~/.aws` read-only so the container signs with your local profile, and writes logs to `./.chilman-logs`.

## Benchmark

The plan-2 benchmark compares Chilman's rule detector against Presidio, Amazon Comprehend and two Bedrock Guardrails configurations on a hand-built Indian-identifier dataset.

```
cd backend
uv run --group bench python -m bench.dataset.generate
uv run --group bench python -m bench.dataset.review
uv run --group bench python -m bench.run --split tune --output bench/.cache/results.tune.json
```

`generate` writes `backend/bench/data/dataset.jsonl`. `review` writes a readable `backend/bench/.cache/review.md` for owner review: every message by split and language with its labelled values and types. `run --split tune` scores the tune split and emits a JSON report. No full tune or test run has been done yet; results are not published.

The `test` split is only runnable after `backend/bench/data/test.sha256` is written by `bench.dataset.freeze`, and freeze is run only after the owner approves the dataset.

**AWS resources the benchmark creates.** The Guardrails detector creates one short-lived Bedrock Guardrail (two if both the built-in and custom configurations run) in `ap-south-1` and deletes it on exit. No other AWS resource is created.

## Web playground

From `frontend/`:

```
npm install
npm run dev        # http://localhost:5173
npm test           # Vitest
npm run build      # static bundle in frontend/dist
```

`npm run dev` proxies `/v1` to `http://localhost:8000`, so the backend from the previous section serves the playground directly. The playground calls `POST /v1/playground/run`, caps the text area at 1000 characters, and persists nothing. The endpoint has its own abuse protection: five requests per minute and thirty per day per source IP, and a shared three-hundred model calls per day across all visitors. The UI has no styling applied yet.

## Tests

```
cd backend && uv run pytest -q                      # core backend
cd backend && uv run --group bench pytest -q        # backend + bench suite
cd infra   && uv run pytest -q                      # CDK stacks
cd frontend && npm test                             # frontend
```

Both Python suites run on moto and need no AWS access.

## Deploy with CDK

CDK never invokes Docker. The deploy is two passes because the web bundle has to know the API Gateway URL before it is built: `ChilmanWebStack` copies `frontend/dist` at synth time, and a bundle without `VITE_API_URL` points at nothing. `ChilmanStack` sets a CORS rule on the API that allows the CloudFront origin only when `frontend/dist` is present at synth; synthesising later without `frontend/dist` removes that CORS rule.

Put the two SSM SecureStrings once before the first deploy (names match `CHILMAN_HASH_SECRET_PARAMETER` and `CHILMAN_LLM_API_KEY_PARAMETER`):

```
aws ssm put-parameter --region ap-south-1 --name /chilman/hash_secret --type SecureString --value "$(openssl rand -hex 32)"
aws ssm put-parameter --region ap-south-1 --name /chilman/llm_api_key --type SecureString --value "<groq-key>"
```

First deploy, from the repo root:

```
# 1. Build the Lambda bundle.
cd backend && uv run python scripts/build_lambda.py && cd ..

# 2. Deploy the backend only, with no frontend/dist on disk yet.
cd infra && uv sync && uv run pytest && uv run cdk deploy ChilmanStack && cd ..

# 3. Read the API Gateway URL.
aws apigatewayv2 get-apis --region ap-south-1 --query "Items[].ApiEndpoint"

# 4. Build the web bundle with that URL.
cd frontend && VITE_API_URL=<api-endpoint-from-step-3> npm run build && cd ..

# 5. Deploy both stacks; this time ChilmanWebStack is synthesised and ChilmanStack picks up the CORS rule for the CloudFront origin.
cd infra && uv run cdk deploy --all
```

Later deploys can skip steps 3 and 4 as long as `frontend/dist` stays on disk with a bundle that still points at the right API URL. Running `cdk deploy --all` with `frontend/dist` missing redeploys `ChilmanStack` without the CloudFront CORS rule; `ChilmanWebStack` is left in place (CDK does not destroy it from an `--all` that simply no longer synthesises it). Remove `ChilmanWebStack` explicitly with `cdk destroy ChilmanWebStack` when that is the intent.

`ChilmanStack` provisions DynamoDB tables, two KMS keys, an envelope-encrypted S3 archive bucket, an HTTP API Gateway and the Lambda function. `ChilmanWebStack` provisions an S3 site bucket and a CloudFront distribution that serves `frontend/dist`. The region is pinned to `ap-south-1` in `infra/app.py`. Bedrock access is only required when `CHILMAN_MODEL_PROVIDER=bedrock`. The stack does not publish the created DynamoDB, KMS or S3 ids as CloudFormation outputs; use the `aws cloudformation list-stack-resources` command from the local-setup section to look them up.

## Project layout

```
backend/
  app/
    api/         chat, playground, users routes
    core/        settings, pipeline, logging, errors
    detect/      rule detector and identifier types
    tokens/      tokenise and restore
    apps/        app ownership and API keys
    consent/     consent records
    vault/       per-user data keys and token mappings
    archive/     write-only sealed S3 writer
    audit/       event log with pagination
    llm/         ModelClient, Bedrock client, OpenAI-compatible client
    main.py      FastAPI factory
    lambda_handler.py  Mangum entry point
  bench/         plan-2 benchmark: dataset, scoring, detectors, runner
  scripts/       build_lambda.py, create_api_key.py
  tests/
infra/
  app.py                CDK entrypoint, region pinned to ap-south-1
  stacks/chilman_stack.py
  stacks/web_stack.py
  tests/
frontend/
  src/           React playground
  index.html, vite.config.ts, package.json
docs/
  PRD.md, technical-design.md, engineering-standards.md
  chilman-plan-2.md, chilman-plan-2-design.md
  2026-12-29-chilman-core-proxy.md
```

## Documents

- [docs/PRD.md](docs/PRD.md) product requirements, landscape, milestones
- [docs/technical-design.md](docs/technical-design.md) backend design, data model, IAM, packaging
- [docs/engineering-standards.md](docs/engineering-standards.md) environment keys, naming, privacy rules, git workflow
- [docs/benchmark.md](docs/benchmark.md) frozen test-split results, miss and false-alarm list
- [docs/chilman-plan-2.md](docs/chilman-plan-2.md) plan-2 build plan: benchmark, playground, web hosting
- [docs/chilman-plan-2-design.md](docs/chilman-plan-2-design.md) plan-2 spec
- [docs/2026-12-29-chilman-core-proxy.md](docs/2026-12-29-chilman-core-proxy.md) task-by-task core-proxy plan
