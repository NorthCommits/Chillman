# Chilman: backend technical design

Dec 29, 2026 · @Swapnil Bhattacharya

## Agentic method

**Recommendation: no agent on the request path.** A proxy request runs through a fixed pipeline in plain Python. Agents work away from it: one attacks the detectors offline, and one answers questions in the signed-in console.

An LLM agent that decides what to mask would have to read the raw data first. That breaks the product’s main promise. It would also add delay, cost and answers that differ between runs.

| Option | Trade-off | Verdict |
| --- | --- | --- |
| A. Fixed pipeline in plain Python | Predictable, fast, testable; not agentic | Recommended for requests |
| B. Graph framework such as LangGraph | Useful for branching and resumable work; this flow has neither | Not needed |
| C. LLM agent picks and runs detectors | Sees raw data, varies between runs, slower | Rejected |

**Where the agent belongs: a red-team loop** (proposed addition to the PRD, priority P1)

1. An attacker agent writes synthetic Hinglish messages that hide identifiers in new ways.
2. The harness runs the detectors and checks each message against its planted values.
3. The agent reads the misses and tries variations, up to a fixed budget.
4. A person reviews each miss before it becomes a regression test.

Build it with Pydantic AI and a Bedrock model. It touches synthetic data only, and it never writes to the frozen benchmark set.

## Architecture

One FastAPI app runs in a single Lambda function in Mumbai, behind an API Gateway HTTP API. Mangum adapts FastAPI to Lambda. The playground is a static site on S3 and CloudFront that calls the same API.

![Chilman architecture on AWS](images/image-8bba32ad6b1246a4.png)

- Request-path detection is rules only, so the function stays small and starts quickly.
- Comprehend, Guardrails and Presidio run in the benchmark. Choosing one per request stays P1.
- The model is called through a `ModelClient` behind `CHILMAN_MODEL_PROVIDER`. `openai_compatible` (default) uses the openai Python SDK against `CHILMAN_LLM_BASE_URL` (Groq, in the US); `bedrock` uses the AWS SDK's Converse API with IAM permissions. The chosen provider is the only module the pipeline sees.

## Request flow

Every check that can reject a request happens before the model is called.

![Sequence of one masked chat call](images/image-c194c8bb49100154.png)

| Step | If it fails |
| --- | --- |
| Check API key and rate limit | 401 or 429 |
| Check the request shape; reject images, tools and streaming | 422 |
| Check consent for this user and purpose | 403 |
| Detect and tokenise every message, including the system prompt | 503, nothing sent |
| Save token mappings and write the sealed copy | 503, nothing sent |
| Call the model with masked text only, with an output cap | 502 or 504 |
| Restore tokens in the reply and write the event log | Unknown tokens are left in place and flagged |

Unrecognised request fields are rejected, not forwarded. A field nobody scans is a way for raw data to reach the model.

A blocked or failed call from a known API key also writes an event with its reason, so the console can explain it.

## Backend design

Routes stay thin. The pipeline depends on small interfaces, so detectors, storage and the model can each be replaced in tests.

```text
backend/
  app/
    main.py          proxy and management API, FastAPI app factory
    lambda_handler.py  Mangum entry point for the Lambda runtime
    agent_main.py    console agent entry point (AG-UI)
    api/             routes, request and response models, auth
    core/            pipeline, settings, errors
    detect/          Detector interface, rules, checksums
    tokens/          tokenise and restore
    vault/           user keys and token mappings
    consent/         consent records
    audit/           event log
    stats/           queries shared by console routes and agent tools
    apps/            apps, owners and API keys
    agent/           tools, instructions, input cleaning
    archive/         sealed copy writer
    llm/             ModelClient interface, Bedrock client, OpenAI-compatible client
  bench/             detector adapters, scoring, red-team agent
  tests/
infra/               CDK stacks
frontend/            landing, docs, console, playground
```

**API**

| Method and path | Purpose |
| --- | --- |
| `POST /v1/chat/completions` | Masked chat, OpenAI-compatible |
| `PUT /v1/users/{id}/consents/{purpose}` | Record consent |
| `DELETE /v1/users/{id}/consents/{purpose}` | Withdraw consent |
| `GET /v1/users/{id}/events` | Evidence for that user, no raw values; `?limit=1..200` (default 50) and `?cursor=<opaque>` paginate the user-time index |
| `DELETE /v1/users/{id}` | Erase live data and return a receipt |
| `POST /v1/playground/run` | Original, masked and restored text; stores nothing |
| `GET /v1/health` | Health check |
| /console/apps and /console/apps/{app}/keys | Manage apps and keys (Cognito sign-in) |
| /console/apps/{app}/stats, events and erasure | Normal console screens (Cognito sign-in) |
| POST /agent (separate function URL) | AG-UI event stream |

Chat calls carry `Authorization: Bearer <key>`, `X-Chilman-User`, `X-Chilman-Purpose` and an optional `X-Chilman-Session`. `X-Chilman-User` and the `{user_ref}` path parameter accept letters, digits, `_`, `-` and `.`, up to 128 characters. `X-Chilman-Purpose`, `X-Chilman-Session` and the `{purpose}` path parameter match `^[a-z0-9-]{1,64}$`. The admin routes (`PUT`/`DELETE` consents, `GET` events, `DELETE` user) take the api key in `Authorization: Bearer` too; everything is scoped to the key's app. Every admin call consumes one slot in the same per-key, per-minute quota as a chat call, so a key cannot sidestep its limit by hitting consent, events or erasure. The scoreboard is a static file published with the playground.

Events reads from an older row with a `block_reason` value that is no longer in the current enum are tolerated: the proxy logs a warning and returns the row with `block_reason: null` rather than failing the request, so a forward-rolled DDB row cannot break a user's history fetch.

**Data model** (DynamoDB). `{u}` is a keyed hash of the app and user id, so raw ids are not stored.

| Table | Key | Holds |
| --- | --- | --- |
| `chilman-main` | `KEY#{hash}` / `META` | App id and limits for an API key |
| `chilman-main` | `USER#{u}` / `CONSENT#{purpose}` | State and timestamps |
| `chilman-main` | `USER#{u}` / `SESSION#{s}#TOKEN#{t}` | Encrypted original value |
| `chilman-main` | `APP#{app}` / `EVENT#{time}#{request}` | Hashed user, types and counts, purpose, outcome, block reason, latency, model token counts; no values. `{time}` is UTC, fixed width, ending in `Z` |
| `chilman-main` index `user-time-index` | `gsi_pk` = `USER#{u}` / `gsi_sk` = `TIME#{time}#{request}` | All event attributes, for one user’s history, oldest first. Index reads are eventually consistent |
| `chilman-keys` | `USER#{u}` | Wrapped data key; point-in-time recovery off |
| chilman-main | DEV#{sub} / APP#{app} | Which developer owns which app |
| `chilman-main` | `APP#{app_id}` / `OWNER` | Owner id and timestamps. An app_id belongs to one owner; claimed with a conditional write at first key creation |

Within a session, the same value gets the same token, so the model can follow who is who across turns.

## Security, erasure and failures

**Encryption.** Each user gets a data key from KMS. Token mappings are encrypted with it, and only the wrapped key is stored. Each ciphertext is bound to its row through AES-GCM associated data `"{user_hash}:{session_id}:{token}"`, so a row copied to another key or token fails to decrypt. The `value_hash` attribute used for idempotent writes is an HMAC-SHA256 keyed by an HKDF-derived subkey of that user's data key, so destroying the wrapped key also makes the hash unverifiable.

**Erasure**

1. Delete the user’s wrapped key. Their token mappings become unreadable and their `value_hash` entries become unverifiable.
2. Delete their mappings and consent records.
3. Record the erasure and return a receipt: what was destroyed, what is retained and why.

Do not cache data keys between requests, or an erased key could stay usable in a warm Lambda.

**Sealed archive.** The request path writes a copy to S3 as it goes, so erasure never needs to read it. The app role may add objects and ask KMS for a data key, but may not read or decrypt. A separate role reads. Objects expire after the one-year period ends.

**Logs.** Logs are plain readable text, one line per event, in both stdout and the rotating file. Each line starts `YYYY-MM-DD HH:MM:SS UTC  LEVEL  event  ` followed by space-separated `key=value` pairs. An example line:

```
2026-12-29 13:51:25 UTC  INFO    request_completed  route=/v1/chat/completions status=200 duration=30ms request_id=084dfcc77d4b4f03
```

`LogFields` holds ten fields: `request_id`, `app_id`, `route`, `status`, `duration_ms` (rendered as `duration=<N>ms`), `masked_type_counts` (rendered sorted as `PAN:1,PHONE:2`, empty dict as `none`), `exception_class` (always a Python type name, never caller text), and the three framework fields `time`, `level`, `event`. `None` fields are omitted. Every value's newlines are escaped (`\n`, `\r`) so a value cannot inject a fake log line. The ONLY emission path is `safe_log(logger, level, event, LogFields)` in `app.core.logging`; `LogFields` forbids extra fields so there is no free-text slot. Records with no payload fall back to `LEVEL  unstructured  logger=<record.name>`; `record.msg` is never read. Records go to stdout (Lambda streams to CloudWatch) and, when `CHILMAN_LOG_FILE` is set, also to a rotating file at that path. Never log message content, identifiers, token mappings, `model_dump()` output of any model that holds a mapping, API keys, or exception messages that carry input. A test sends a known identifier through the pipeline and searches the output for it.

**Limits.** API keys are stored as hashes. API Gateway throttles the whole API, and the app applies per-key limits. The playground gets tighter API Gateway limits, an input cap, and an application-level throttle: per source IP, five requests a minute and thirty a day; across all visitors, three hundred model calls a day. The source IP is taken from the API Gateway request context (`requestContext.http.sourceIp`), never from a client-supplied header. The IP is keyed-hashed with `CHILMAN_HASH_SECRET` before it ever reaches the store. Counters live in the main table under `PLAYIP#<hash>` with minute and day buckets, plus `PLAYMODEL` with a day bucket, each with a TTL so records auto-expire. Increments are atomic `UpdateItem` calls with a `count < limit` condition. The minute cap returns HTTP 429 with `reason = "rate_limited"` (UI shows a short cooldown); the day cap returns HTTP 429 with `reason = "daily_limit"` (UI says the demo's daily limit is used up, with no countdown). Over the global model limit, masking still runs and the response carries `model_error = "model_limit"`. If the counter store itself fails for any boto reason (credentials missing, endpoint unreachable, read timeout, DynamoDB throttling), the store translates it to a typed error and masking still runs; when the caller asked for a model reply, the response carries `model_error = "throttle_failed"` instead of calling the model. The counter client runs with a 1 s connect timeout, a 2 s read timeout and a total-attempts cap of 1, so a slow store can never use up the Lambda's 28 s budget. The three caps are configurable through `CHILMAN_PLAYGROUND_IP_LIMIT_PER_MINUTE`, `CHILMAN_PLAYGROUND_IP_LIMIT_PER_DAY` and `CHILMAN_PLAYGROUND_MODEL_LIMIT_PER_DAY`.

**Timeout.** An HTTP API waits at most 30 seconds ([AWS](https://docs.aws.amazon.com/lambda/latest/dg/lambda-services.html)), so model output must be capped to fit. The Bedrock client uses a 2 second connect timeout, a 25 second read timeout and one attempt with no retries. The OpenAI-compatible client uses a 25 second request timeout and `max_retries=0`. In both cases, a retry would not fit; adding one means shortening the timeout. Throttling and 429 responses are reported as 504; other provider errors as 502. Only a short code is kept (the AWS error code, or the HTTP status, or `429` for a rate limit, or `None` for a plain timeout) on `ChilmanError.provider_error_code`; the provider's error message is never kept or logged, because it can quote the request body. Streaming and long replies would need a different front door.

**Reasoning tokens.** The OpenAI-compatible client sends only the standard Chat Completions parameters (`model`, `messages`, `max_completion_tokens`, `stream`) so a non-Groq provider such as Azure cannot reject a Groq-only key, and Groq itself cannot reject the mutually-exclusive `include_reasoning` / `reasoning_format` pair that it refuses for gpt-oss. Reasoning content comes back in a separate `message.reasoning` field by default; the client reads `message.content` alone, so the `reasoning` field is ignored and the `empty_output` guard only fires when the model returns no final answer. The deprecated `max_tokens` is replaced with `max_completion_tokens`, which covers both visible output and reasoning tokens on reasoning models.

## Console and generative UI

The web app has a public landing page and docs, and a signed-in console. **AG-UI** is the event stream between the console and the agent. **A2UI** is a format for describing UI, which AG-UI can carry ([AG-UI docs](https://docs.ag-ui.com/introduction)).

| Approach | How it works | Decision |
| --- | --- | --- |
| Our components over AG-UI | The agent picks a tool; React draws that tool’s result | Version 1 |
| A2UI | The agent arranges a layout from a catalog we define | Later experiment |
| Agent-written HTML | The model writes markup or script | Rejected: unsafe to run |

![Chilman console architecture](images/image-cdac997d3e14b3d5.png)

**Tools and components**

| Tool | What the console draws |
| --- | --- |
| `masked_by_type(app, days)` | Bar chart with a table |
| `blocked_calls(app, days)` | Table with the reason for each |
| `user_timeline(app, user)` | Timeline of consent, calls and erasure |
| `propose_erasure(app, user)` | Confirm card; the button calls the management API |

Tool results go from our code to the component, so the model never types the numbers on screen. It adds a short summary.

**Safety**

- The signed-in developer comes from the verified Cognito token, never from the request body. Every tool checks that the app is theirs.
- The browser sends the chat history, so treat all of it as untrusted. Mask it on every run, and drop any system messages, tools or state it sends.
- A user id typed in chat may itself be a phone number. The model sees a token; the tool swaps it back on the server, in memory only.
- A token can arrive split across stream chunks, so hold back a partial token until it is complete.
- Masking covers the listed ID types only. Names still reach the model until R13.
- The agent’s role can read events. It cannot decrypt, write consent or delete.

**Hosting**

The proxy stays on API Gateway with Mangum. The agent is a second Lambda built from the same code, using the [Lambda Web Adapter](https://github.com/aws/aws-lambda-web-adapter/blob/main/docs/guide/src/examples/fastapi.md) and a streaming function URL, because an HTTP API cannot stream and stops at 30 seconds. The app checks the Cognito token on every request. Function concurrency and a daily limit per developer cap the cost.

**Libraries**

The server uses Pydantic AI’s [AG-UI adapter](https://github.com/pydantic/pydantic-ai/blob/main/docs/ui/ag-ui.md). The browser uses **CopilotKit** for the chat UI, and its `useRenderTool` hook draws each backend tool’s result with our own React component. It connects straight to the agent with `selfManagedAgents` ([CopilotKit docs](<https://github.com/copilotkit/copilotkit/blob/main/showcase/shell-docs/src/content/docs/(shared)/backend/self-managed-agents.mdx>)), so there is no Node runtime to host and our endpoint does all sign-in checks. CopilotKit’s docs are mixed on how well it supports direct connections. Before building, spike three things: tool calling with gpt-oss-20b, streaming through the deployed URL, and CopilotKit on a direct connection with a Cognito token.

**What the backend needs from the start**

- Every API key belongs to an app, and every app to an owner.
- Events are stored by app and time, with counts, outcome and block reason.
- Query functions live in one place, shared by the REST routes and the agent’s tools.

## Deployment, testing and build order

**Deployment.** Python CDK creates everything in `ap-south-1`. The default LLM provider is `openai_compatible`, pointed at Groq (`https://api.groq.com/openai/v1`) with `openai/gpt-oss-20b`. Groq's inference runs in the US, so with this provider the masked prompt leaves India for Groq's data centres; the detector tokenises Indian identifiers but does not mask names or addresses, which would leave India in cleartext. `CHILMAN_MODEL_PROVIDER=bedrock` switches to the AWS SDK Converse API with model id `openai.gpt-oss-20b-1:0`; that path keeps everything in `ap-south-1` and is still waiting on an account-level Bedrock access request.

**Lambda packaging without Docker.** `backend/scripts/build_lambda.py` is the only build step: it copies `backend/app/` into `backend/build/lambda/` and runs `pip install --target backend/build/lambda --platform manylinux2014_x86_64 --only-binary=:all: --implementation cp --python-version 3.13` for the runtime packages (`fastapi`, `pydantic`, `pydantic-settings`, `mangum`, `cryptography`). The script is run before `cdk synth` or `cdk deploy`. The stack's Lambda uses `Code.from_asset("backend/build/lambda")`, so CDK never invokes Docker bundling. The Lambda's runtime is `python3.13`; its handler is `app.lambda_handler.handler`, kept isolated from `app.main` so the import does not read settings before the SSM load. The function's timeout is 28 seconds, so it fails just before API Gateway's 30-second cap while still fitting the 2 + 25 second model budget.

**Hash secret in SSM.** On Lambda, the HMAC secret lives in SSM Parameter Store as a `SecureString`, created once by the CLI (for example `aws ssm put-parameter --name /chilman/hash_secret --type SecureString --value "$(openssl rand -hex 32)"`). The stack sets `CHILMAN_HASH_SECRET_PARAMETER` on the function; `app.lambda_handler` reads the parameter with `WithDecryption=True` and writes the value into `CHILMAN_HASH_SECRET` before the FastAPI app is imported, so `Settings` can finish validation without the plaintext ever appearing in CloudFormation output or the function's environment variables. The Lambda role has `ssm:GetParameter` on exactly that parameter. Locally the value stays in `backend/.env`.

**Archive isolation in IAM.** The Lambda role is granted `s3:PutObject` on the archive bucket and `kms:Encrypt`/`kms:GenerateDataKey` on the archive key as separate statements, not through `bucket.grant_put` (which would also grant `kms:Decrypt`). The role has no `s3:GetObject` and no `kms:Decrypt` on the archive key. `bedrock:InvokeModel` is granted on the model's own ARN (`arn:aws:bedrock:{model_region}::foundation-model/{model_id}`), not `*`, and only when `CHILMAN_MODEL_PROVIDER=bedrock`; the `openai_compatible` provider gets no Bedrock permissions. `ssm:GetParameter` is granted only on the parameters actually in use: the hash secret on every stack, and the LLM API key parameter only when the openai-compatible provider is active. The main-table GSI (`user-time-index`), TTL on the `ttl` attribute for quota rows, keys-table point-in-time recovery off, the archive bucket's public-access block and 365-day lifecycle rule, these archive-isolation rules, the provider-conditional Bedrock scoping, the per-provider SSM scoping, and the `$default` stage's throttling (rate + burst on the auto-created stage, no extra stage) are all covered by `infra/tests/test_stack.py`.

**Stack region.** The stack always deploys to `ap-south-1`; `infra/app.py` passes a literal `region="ap-south-1"` to `cdk.Environment` rather than reading `CDK_DEFAULT_REGION`, so a mis-set shell cannot stand the stack up in the wrong region.

**Bedrock model region.** The optional `CHILMAN_MODEL_REGION` setting applies to the Bedrock provider only; every other AWS client (DynamoDB, KMS, S3, SSM) stays on `AWS_REGION`. It defaults to `AWS_REGION`, so with the Bedrock provider and the default configuration the whole stack is in Mumbai. When it is set to a region outside India, such as `us-west-2`, **masked prompts leave India** to reach the Bedrock model, with the same name-and-address caveat below. The stack's IAM policy and Lambda environment follow the same `model_region`, and the infra tests assert that `bedrock:InvokeModel` points at the configured region only.

**Where the OpenAI-compatible provider sends data.** The default provider is `openai_compatible` at Groq's base URL, which runs inference in the US. Masked prompts therefore leave India in the default configuration: identifiers that the rules catch (Aadhaar, PAN, phone, UPI, bank account, IFSC, email) are replaced with tokens, but **names and addresses are not masked** by the current detector and would travel in cleartext. The LLM API key never lives in the stack or in CloudFormation output; on Lambda, `CHILMAN_LLM_API_KEY_PARAMETER` names an SSM SecureString that `app.lambda_handler` reads with `WithDecryption=True` and writes into `CHILMAN_LLM_API_KEY` before `app.main` is imported. Locally the key sits in `backend/.env`.

**Testing**

- Unit tests for each rule, the checksums and token restore.
- API tests with a fake model that asserts no planted identifier arrives.
- Failure tests: detector, vault and archive errors must send nothing.
- An erasure test against a deployed stack.

**Build order**

| Step | Done when |
| --- | --- |
| 1. Setup | Repo, CDK, and the model, Comprehend and Guardrails answer from Mumbai |
| 2. Detection | Rules and tokeniser pass tests |
| 3. Proxy | A masked call works locally |
| 4. Consent, vault, erasure | Withdrawal blocks calls; erasure test passes |
| 5. Deploy | API live with keys and limits |
| 6. Benchmark and playground | Scores published; demo public |
| 7. Red-team agent | Optional; finds or rules out new misses |
| 8. Website and console | Sign-in, apps, keys and normal screens work |
| 9. Generative UI | Four tools render; tests prove one developer cannot read another’s app |

**Decisions** (approved by the project owner on 2026-12-29)

- [x] Fixed pipeline on the request path; the agent is used offline only.
- [x] Include the red-team agent in version 1, after the core.
- [x] React with Vite for all web pages.

## AWS access check (2026-12-29, `ap-south-1`)

Run from an assumed-role session, not the root user.

| Check | Outcome |
| --- | --- |
| `aws sts get-caller-identity` | Success. Caller is an assumed role, not `:root`. |
| `bedrock-runtime converse` on `openai.gpt-oss-20b-1:0` with one-token prompt | Blocked by an account-level restriction. An AWS Support case is needed to lift it before Task 6. |
| `comprehend detect-pii-entities --language-code en --text "test PAN ABCPE1234F"` | `SubscriptionRequiredException: The AWS Access Key Id needs a subscription for the service`. Comprehend needs enabling before the benchmark (plan 2). |
| `bedrock list-guardrails` | Success. 0 guardrails, service reachable. |
