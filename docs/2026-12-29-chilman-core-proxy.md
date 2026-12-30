# Chilman Core Proxy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A deployed privacy proxy that masks Indian identifiers before a Bedrock model sees them, records consent and events, and erases a user on request.

**Architecture:** One FastAPI app on Lambda behind an API Gateway HTTP API runs a fixed pipeline with no agent. DynamoDB holds keys, consent, tokens and events; KMS protects per-user data keys; S3 holds a sealed one-year copy.

**Tech Stack:** Python 3.13, uv, FastAPI, Pydantic v2, pydantic-settings, Mangum, boto3 (Bedrock Converse), cryptography, pytest, moto, AWS CDK in Python.

**Spec:** `docs/technical-design.md` (with `docs/PRD.md`). Rules: `engineering-standards.md`.

**Scope:** This is plan 1 of 4. Later plans: benchmark, playground and red-team agent; website and console; generative UI. The event shape and app ownership they need are built here.

## Global Constraints

- Every rule in `engineering-standards.md` applies to every task. Consult Context7 before using a library or AWS API.
- Follow the git workflow in section 13 of the standards: `develop` only, no new branches or worktrees. Each task ends with tests passing, a commit, a push, a summary and a pull request to `main`, then stops until the owner merges. A task's `Commit` step includes all of these.
- Region `ap-south-1`. Model `openai.gpt-oss-20b-1:0`, read from settings.
- Run all commands from `backend/` unless a step says otherwise.
- Tests use synthetic data only and never call real AWS (moto or fakes).
- Unknown request fields are rejected. Validation errors never echo the request body.
- Logs carry request ids, types, counts and timings only.
- Failure codes: 401 bad key, 429 rate limit, 422 bad request, 403 no consent, 503 detect, vault or archive failure with nothing sent, 502 model error, 504 model timeout.
- Data keys are never cached between requests.
- Response time must fit in 30 seconds.

## Review Focus

1. A user types a literal `<AADHAAR_1>`: it must not be swapped for a stored value (Task 3).
2. The model returns reasoning blocks or no text: only text is used, and empty output is a 502 (Task 6).
3. A phone number written `+91 98765-43210` is detected as one value (Task 2).
4. Two requests in the same session at once must not give one token two values (Task 5).
5. The model reshapes a token, such as `< AADHAAR_1 >`: it is flagged as unknown, never guessed (Task 3).

## File Structure

```text
backend/
  pyproject.toml  .env.example
  app/
    main.py              app factory, health, error handlers
    lambda_handler.py    Mangum entry point used by the Lambda runtime
    api/                 schemas.py, dependencies.py, chat.py, users.py
    core/                settings.py, aws.py, identity.py, errors.py, pipeline.py
    detect/              types.py, checksums.py, rules.py
    tokens/              tokeniser.py
    apps/                keys.py
    consent/             store.py
    vault/               vault.py
    archive/             writer.py
    audit/               events.py
    llm/                 client.py
  scripts/create_api_key.py
  tests/
infra/                   app.py, stacks/chilman_stack.py
```

---

### Task 1: Setup and settings

**Files:** Create `.gitignore` (repo root), `backend/pyproject.toml`, `backend/.env.example`, `app/main.py`, `app/core/settings.py`, `app/core/aws.py`, `tests/conftest.py`, `tests/test_health.py`. Modify `docs/`, `engineering-standards.md`.

**Produces:**
- `Settings(BaseSettings)` with `aws_profile: str | None`, `aws_region: str`, `chilman_model_id: str`, `chilman_main_table: str`, `chilman_keys_table: str`, `chilman_hash_secret: SecretStr`, `chilman_kms_key_id: str`, `chilman_archive_kms_key_id: str`, `chilman_archive_bucket: str`; `get_settings() -> Settings`
- `create_session(settings: Settings) -> boto3.Session` (pydantic-settings does not export `.env` to the process, so the profile is passed explicitly)
- `create_app() -> FastAPI`
- `tests/conftest.py` fixtures: `settings`, `aws` (moto with tables, keys and bucket), `client`

- [ ] **Step 1:** Confirm the current branch is `develop`; add `.gitignore` covering `.env`, `.venv`, `__pycache__`, `cdk.out`. Confirm `git status` does not list `backend/.env`.
- [ ] **Step 2:** In `docs/`, mark the design decisions approved (fixed pipeline, red-team agent after the core, React with Vite) and confirm the console section names CopilotKit. Add `CHILMAN_ARCHIVE_KMS_KEY_ID` to the standards table (the archive needs its own key so the app can never decrypt it).
- [ ] **Step 3:** Check AWS access and record the results in `docs/technical-design.md`: `aws sts get-caller-identity` (not `:root`), then one `bedrock-runtime converse`, one `comprehend detect-pii-entities` and one Guardrails availability check in `ap-south-1`.
- [ ] **Step 4:** Write the failing test.

```python
def test_health(client):
    response = client.get("/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

- [ ] **Step 5:** Run `uv run pytest tests/test_health.py -v`. Expected: FAIL.
- [ ] **Step 6:** Implement the interfaces above. Run again. Expected: PASS.
- [ ] **Step 7:** Commit `chore: scaffold backend`.

### Task 2: Detection

**Files:** Create `app/detect/{types,checksums,rules}.py`, `tests/test_rules.py`.

**Produces:**
- `IdentifierType(StrEnum)`: `AADHAAR, PAN, PHONE, UPI, BANK_ACCOUNT, IFSC, EMAIL`
- `Detection(BaseModel)`: `identifier_type: IdentifierType`, `start: int`, `end: int`
- `Detector(Protocol)`: `detect(text: str) -> list[Detection]`; `RuleDetector` implements it
- `is_valid_aadhaar(digits: str) -> bool` (Verhoeff)

Rules: results are sorted and never overlap. Offsets refer to the original text, including when digits are Devanagari. Over-masking is preferred to leaking.

- **Aadhaar.** 12 digits with any mix of spaces and hyphens between them, including repeated separators. Accepted only if the Verhoeff checksum passes or "aadhaar"/"आधार" is within 20 characters. Must not sit inside a longer digit run (the character immediately before and after the span must not be a decimal digit in either script).
- **Phone.** 10 digits starting 6, 7, 8 or 9, with an optional `+91`, `91` or `0` prefix and any mix of spaces and hyphens between parts. Devanagari digits are accepted. Must not sit inside a longer digit run.
- **PAN.** Five letters, four digits, one letter, any case. The original span is stored unchanged.
- **IFSC.** Four letters, a zero, six alphanumerics, any case. Original span unchanged.
- **Bank account.** 9 to 18 digits, with "account", "a/c", "khata" or "खाता" within 40 characters before the number.
- **Email vs UPI.** The address regex is matched first, then trailing `.`, `,`, `;`, `!`, `?`, `)`, `]`, `"` or `'` are stripped from the span. If the `@` suffix of the stripped span contains a dot it is EMAIL; otherwise UPI. The stored offsets do not include the trailing punctuation.

- [ ] **Step 1:** Write the failing tests.

The base cases cover one example per type and the order-id negative:

```python
@pytest.mark.parametrize("text, expected_type, expected_value", [
    ("mera aadhaar 2341 2341 2346 hai", "AADHAAR", "2341 2341 2346"),
    ("आधार २३४१२३४१२३४६", "AADHAAR", "२३४१२३४१२३४६"),
    ("PAN ABCPE1234F", "PAN", "ABCPE1234F"),
    ("call +91 98765-43210", "PHONE", "+91 98765-43210"),
    ("pay ravi.test@okaxis", "UPI", "ravi.test@okaxis"),
    ("mail ravi@example.com", "EMAIL", "ravi@example.com"),
    ("IFSC HDFC0001234", "IFSC", "HDFC0001234"),
    ("account number 123456789012345", "BANK_ACCOUNT", "123456789012345"),
])
def test_detects_identifier(text, expected_type, expected_value):
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == expected_type
    assert text[detection.start:detection.end] == expected_value


def test_ignores_order_number():
    assert RuleDetector().detect("order id 234123412345") == []
```

On top of the base cases, `tests/test_rules.py` covers the tightened rules: phone variants (bare, `91-` prefix, `0` prefix, `+91-`, Devanagari with and without prefix); phone rejected inside a longer digit run and when the first digit is 5; Aadhaar with hyphen and repeated-separator layouts in both scripts; Aadhaar rejected inside a longer digit run; PAN and IFSC accepted in any case with the original span preserved; bank account with a `खाता` context word and inside the widened 40-character window; email and UPI with trailing `.`, `!`, `,` and `"` stripped before classification.

- [ ] **Step 2:** Run `uv run pytest tests/test_rules.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Run again. Expected: PASS.
- [ ] **Step 4:** Commit `feat: rule-based identifier detection`.

### Task 3: Tokeniser

**Files:** Create `app/tokens/tokeniser.py`, `tests/test_tokeniser.py`.

**Consumes:** `Detection`, `IdentifierType`.

**Produces:**
- `TokenMapping(BaseModel)`: `token: str`, `identifier_type: IdentifierType`, `value: str`
- `TokenSession(existing: list[TokenMapping])` with `token_for(identifier_type, value) -> str` and `new_mappings: list[TokenMapping]`
- `tokenise(text: str, detections: list[Detection], session: TokenSession, reserved: set[str]) -> str`
- `find_tokens(text: str) -> set[str]`
- `RestoreResult(BaseModel)`: `text: str`, `unknown_tokens: list[str]`
- `restore(text: str, mappings: list[TokenMapping], reserved: set[str]) -> RestoreResult`

`reserved` holds token-shaped strings the user typed. In `tokenise`, their numbers are never minted. In `restore`, their exact substrings are left untouched in the text and surfaced under `unknown_tokens`, so a user's own literal `<PAN_1>` never turns into the vault's value when the model echoes it back. Any shape in a case or spacing that is not the canonical `<TYPE_N>` — for example `<pan_1>` or `< PAN_1 >` — is also listed under `unknown_tokens` rather than replaced.

- [ ] **Step 1:** Write the failing tests: the same value gets `<PAN_1>` twice; a second value gets `<PAN_2>`; with `reserved={"<PAN_1>"}` the first value gets `<PAN_2>`; `restore` returns the original text; `restore("< PAN_1 >", mappings, reserved=set())` leaves it unchanged and lists it in `unknown_tokens`; `restore` with `reserved={"<PAN_1>"}` leaves a user-typed `<PAN_1>` as-is and lists it; a wrong-case `<pan_1>` is listed too.
- [ ] **Step 2:** Run `uv run pytest tests/test_tokeniser.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Run again. Expected: PASS.
- [ ] **Step 4:** Commit `feat: reversible tokens`.

### Task 4: Apps, API keys and consent

**Files:** Create `app/core/identity.py`, `app/apps/keys.py`, `app/consent/store.py`, `scripts/create_api_key.py`, `tests/test_keys.py`, `tests/test_consent.py`.

**Consumes:** `Settings`, `create_session`.

**Produces:**
- `hash_user(secret: SecretStr, app_id: str, user_id: str) -> str` (HMAC-SHA256)
- `KeyRecord(BaseModel)`: `key_hash: str`, `app_id: str`, `owner_id: str`, `requests_per_minute: int`
- `KeyStore.create(app_id, owner_id, requests_per_minute) -> str`, `authenticate(api_key: str) -> KeyRecord | None`, `consume_quota(record: KeyRecord) -> bool`
- `ConsentStore.grant(user_hash, purpose)`, `withdraw(user_hash, purpose)`, `is_granted(user_hash, purpose) -> bool`, `delete_user(user_hash) -> int`

Keys follow the spec data model: `KEY#{hash}`/`META`, `DEV#{owner}`/`APP#{app}`, `APP#{app_id}`/`OWNER`, `USER#{u}`/`CONSENT#{purpose}`. Only key hashes are stored.

An app_id belongs to one owner. The first `create` call for an app claims `APP#{app_id}`/`OWNER` with a conditional write; a second owner trying the same app_id is refused and no key is minted. `create` also rejects any `app_id` that does not match `^[a-z0-9-]{1,64}$` and any `requests_per_minute` below 1.

- [ ] **Step 1:** Write failing tests: a created key authenticates and its plaintext appears in no table item; a wrong key returns `None`; the third call with `requests_per_minute=2` returns `False`; grant then `is_granted` is `True`; after withdraw it is `False`; the same user id in two apps gives two hashes.
- [ ] **Step 2:** Run `uv run pytest tests/test_keys.py tests/test_consent.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Run again. Expected: PASS.
- [ ] **Step 4:** Commit `feat: api keys and consent`.

### Task 5: Vault and sealed archive

**Files:** Create `app/vault/vault.py`, `app/archive/writer.py`, `tests/test_vault.py`, `tests/test_archive.py`.

**Consumes:** `TokenMapping`, `Settings`.

**Produces:**
- `Vault.save(user_hash: str, session_id: str, mappings: list[TokenMapping]) -> None`, raising `TokenConflictError` if a token exists with another value, and `InvalidSessionIdError` if `session_id` contains `#`
- `Vault.load(user_hash: str, session_id: str) -> list[TokenMapping]`, also raising `InvalidSessionIdError` for a `#`-containing session id
- `Vault.destroy_user(user_hash: str) -> DestroyedCounts` with `data_keys: int`, `token_mappings: int`
- `ArchiveRecord(BaseModel)`: `request_id: str`, `app_id: str`, `user_hash: str`, `created_at: datetime`, `messages: list[ArchivedMessage]` where `ArchivedMessage` has `role: str`, `content: str`
- `ArchiveWriter.write(record: ArchiveRecord) -> None`

The vault wraps one data key per user with `chilman_kms_key_id` (conditional put, so two first requests share one key) and encrypts values with AES-GCM, with `"{user_hash}:{session_id}:{token}"` as associated data so a ciphertext copied to another row will not decrypt. The `value_hash` attribute used for the idempotency check is an HMAC-SHA256 keyed by an HKDF-derived subkey of the user's data key, so destroying the wrapped key also makes the hash unverifiable. The archive takes a fresh data key per object from `chilman_archive_kms_key_id` and never decrypts.

- [ ] **Step 1:** Write failing tests: save then load round-trips; no table item contains the raw value; after `destroy_user` the key item and mappings are gone and `load` returns `[]`; saving `<PAN_1>` with a second value raises `TokenConflictError`; the archived S3 object does not contain the raw value.
- [ ] **Step 2:** Run `uv run pytest tests/test_vault.py tests/test_archive.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. `destroy_user` deletes the wrapped key first. Run again. Expected: PASS.
- [ ] **Step 4:** Commit `feat: token vault and sealed archive`.

### Task 5b: Logging and local Docker Compose

**Files:** Create `backend/app/core/logging.py`, `backend/tests/test_logging.py`, `Dockerfile`, `compose.yaml`, `.dockerignore`. Modify `backend/app/core/settings.py`, `backend/.env.example`, `backend/pyproject.toml` (add `uvicorn`), `docs/engineering-standards.md`, `docs/technical-design.md`, `README.md`.

**Produces:**
- `configure_logging(settings: Settings) -> None`, idempotent, attaches a plain-text `StreamHandler(sys.stdout)` and (if `settings.chilman_log_file` is non-empty) a `RotatingFileHandler(maxBytes=10_000_000, backupCount=5)` with the same formatter
- `LogFields(BaseModel)` with `extra="forbid"`: `request_id`, `app_id`, `route`, `status`, `duration_ms`, `masked_type_counts`, `exception_class`, all optional
- `safe_log(logger, level, event, fields)` — the only production emission path; writes one plain-text line `YYYY-MM-DD HH:MM:SS UTC  LEVEL  event  k=v ...` with newline-escaped values and every non-None field
- `CHILMAN_LOG_FILE` setting (default `""`)
- A local Compose stack: a `backend` service built from the repo-root `Dockerfile`, using `backend/.env`, mounting `~/.aws` read-only and `./.chilman-logs` for the log file

- [ ] **Step 1:** Write failing tests in `backend/tests/test_logging.py`: expected JSON fields are present; `None` fields are omitted; `LogFields` rejects extras; a PAN-shaped string never appears in output; `/v1/health` logs no caller text; with `CHILMAN_LOG_FILE` set the rotating file is written.
- [ ] **Step 2:** Run `uv run pytest tests/test_logging.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the module, add `CHILMAN_LOG_FILE` to `Settings` and `.env.example`, write the Dockerfile / compose.yaml / .dockerignore, update the standards table, the technical-design Logs section and the README. Run again. Expected: PASS.
- [ ] **Step 4:** Commit `feat: structured logging and local docker compose (task 5b)`.

### Task 6: Model client and event log

**Files:** Create `app/llm/client.py`, `app/audit/events.py`, `app/core/errors.py`, `tests/test_model_client.py`, `tests/test_events.py`.

**Produces:**
- `ChatMessage(BaseModel)`: `role: Literal["system", "user", "assistant"]`, `content: str`
- `ModelReply(BaseModel)`: `text: str`, `input_tokens: int`, `output_tokens: int`
- `ModelClient(Protocol)`: `complete(messages: list[ChatMessage], max_output_tokens: int) -> ModelReply`; `BedrockModelClient` implements it
- `ChilmanError(Exception)` with `status_code: int`, `reason: str`; `ModelFailedError` (502), `ModelTimeoutError` (504)
- `Outcome(StrEnum)`: `COMPLETED, BLOCKED, FAILED`
- `Event(BaseModel)`: `request_id`, `app_id`, `user_hash`, `purpose`, `created_at`, `outcome`, `block_reason: str | None`, `type_counts: dict[IdentifierType, int]`, `latency_ms`, `input_tokens`, `output_tokens`
- `EventStore.write(event)`, `for_user(user_hash) -> list[Event]` (index on user and time); items are keyed `APP#{app}` / `EVENT#{time}#{request}`

- [ ] **Step 1:** Write failing tests with a stubbed Bedrock client: only `text` blocks are joined and `reasoningContent` is ignored; a reply with no text raises `ModelFailedError`; a read timeout raises `ModelTimeoutError`. For events: `for_user` returns only that user's events, oldest first.
- [ ] **Step 2:** Run `uv run pytest tests/test_model_client.py tests/test_events.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement with a 25 second read timeout and no retries. Run again. Expected: PASS.
- [ ] **Step 4:** Commit `feat: bedrock client and event log`.

### Task 7: Pipeline and API

**Files:** Create `app/core/pipeline.py`, `app/api/{schemas,dependencies,chat,users}.py`, `tests/test_chat.py`, `tests/test_users.py`. Modify `app/main.py`.

**Consumes:** every interface above.

**Produces:**
- `RequestContext(BaseModel)`: `request_id`, `app_id`, `user_hash`, `user_ref`, `purpose`, `session_id`
- `ChatRequest`: `messages: list[ChatMessage]`, `model: str | None`, `max_tokens: int = 512` (maximum 1024), `stream: Literal[False] = False`; extra fields forbidden; total content at most `MAX_TOTAL_CONTENT = 20_000` characters
- `BlockReason(StrEnum)`: `no_consent`, `rate_limited`, `detection_failed`, `vault_failed`, `archive_failed`, `consent_failed`, `event_write_failed`, `model_error`, `model_timeout`, `empty_model_output`, `restore_failed`
- `ChatPipeline.run(context: RequestContext, key: KeyRecord, request: ChatRequest) -> ChatResult`
- Routes: `POST /v1/chat/completions`, `PUT`/`DELETE /v1/users/{user_ref}/consents/{purpose}`, `GET /v1/users/{user_ref}/events`, `DELETE /v1/users/{user_ref}`, `GET /v1/health`. All authenticate with `Authorization: Bearer <api_key>` and scope to the key's app. The playground, `/console` and `/agent` routes come in later plans. Chat response is OpenAI `chat.completion` plus `chilman: {masked_counts, unknown_tokens}`.
- `ErasureReceipt(BaseModel)`: `request_id`, `user_ref`, `erased_at`, `destroyed: dict[str, int]`, `retained: list[RetainedItem]` (`what`, `reason`, `until: datetime | None`). `retained` lists both `archive` (until erased_at + 365 days) and `events` (until None, kept as audit trail). Erasure also writes an event with `outcome=erased`.

Validation patterns: `X-Chilman-Purpose`, `X-Chilman-Session` and the `{purpose}` path parameter match `^[a-z0-9-]{1,64}$`. `X-Chilman-User` and the `{user_ref}` path parameter match `^[A-Za-z0-9_.-]{1,128}$`. The API validates each before anything stores it, so the vault's `InvalidSessionIdError` is only a defence in depth.

Pipeline order: rate limit, consent, collect `reserved` from this request's messages only, detect and tokenise all messages, save tokens, write archive, call model, restore, write event. `reserved` holds token-shaped text the user typed in this request; it seeds the per-type counter at mint time and protects user-typed tokens from being unmasked at restore time. Existing session mappings are carried by `TokenSession(existing=vault.load(...))` and reused by value, not by token-literal shadowing. On `TokenConflictError`, reload and retry once, then 503. A blocked or failed call from a known key also writes an event. A restore failure after the model call returns 502 with a bounded body and writes an event with `block_reason=restore_failed`. `X-Chilman-Session` defaults to the request id.

- [ ] **Step 1:** Write failing tests using a fake model that records what it receives.

```python
def test_model_never_sees_identifier(client, consented_headers, fake_model):
    fake_model.reply_with("Noted <PAN_1>")
    response = client.post("/v1/chat/completions", headers=consented_headers,
                           json={"messages": [{"role": "user", "content": "PAN ABCPE1234F"}]})
    assert "ABCPE1234F" not in str(fake_model.received)
    assert response.json()["choices"][0]["message"]["content"] == "Noted ABCPE1234F"
```

Also assert: each failure code in Global Constraints; detector, vault and archive errors leave `fake_model.received` empty; a 422 body does not contain the submitted text; `caplog` never contains `ABCPE1234F`; after `DELETE /v1/users/{id}` the next call is 403 and the receipt lists the archive under `retained`.

- [ ] **Step 2:** Run `uv run pytest -v`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement. Run again. Expected: all PASS.
- [ ] **Step 4:** Update `README.md` with local run and API usage. Commit `feat: masked chat proxy`.

### Task 8: Deploy

**Files:** Create `infra/app.py`, `infra/stacks/chilman_stack.py`, `infra/tests/test_stack.py`, `backend/tests/live/test_deployed.py`. Modify `app/main.py`, `app/core/settings.py`.

**Produces:** a deployed HTTP API and its URL.

Stack: both tables (point-in-time recovery off on the keys table), DynamoDB TTL enabled on the `ttl` attribute of the main table so expired quota rows age out, the user-and-time index (`user-time-index` on the main table, partition key `gsi_pk`, sort key `gsi_sk`, both strings, all attributes projected), two KMS keys, archive bucket with public access blocked and a lifecycle expiry, Lambda with Mangum (handler `app.lambda_handler.handler`, since importing `app.main` must not read settings), a Lambda timeout just under API Gateway's 30 second limit (28 seconds, so Lambda fails first and the model's 2 + 25 second budget still fits), HTTP API with throttling, IAM limited to what the app needs: no `s3:GetObject` on the archive and no `kms:Decrypt` on the archive key. Archive write is granted as separate `s3:PutObject` and `kms:Encrypt`/`kms:GenerateDataKey` statements, since CDK's `bucket.grant_put` on a KMS-encrypted bucket would also grant `kms:Decrypt`.

**Packaging without Docker.** `backend/scripts/build_lambda.py` builds `backend/build/lambda/` in two steps: first `uv export --no-dev --no-emit-project --no-hashes --prune boto3 --prune uvicorn --format requirements.txt`, which writes the project's pinned runtime versions from `uv.lock` (so a dep bump is reproducible and intentional); then `uv pip install --target build/lambda --python-platform x86_64-manylinux2014 --python-version 3.13 --requirement requirements.txt`. `boto3` is pruned because the Lambda runtime provides it, `uvicorn` because Mangum replaces it. The owner runs the script before `cdk synth` / `cdk deploy`. The stack's `Code.from_asset` points at the prebuilt directory, so CDK never invokes Docker bundling. `infra/cdk.json` runs the app with `uv run python app.py` so synth works without a pre-activated venv.

The hash secret lives in SSM Parameter Store as a SecureString, created once by CLI (`aws ssm put-parameter --name /chilman/hash_secret --type SecureString --value "$(openssl rand -hex 32)"`). On Lambda, `app.lambda_handler` reads `CHILMAN_HASH_SECRET_PARAMETER`, fetches the parameter with `WithDecryption=True`, and writes the value into `CHILMAN_HASH_SECRET` before importing `app.main`, so `Settings` can finish validation. The function role has `ssm:GetParameter` on exactly that parameter. This key is in the standards table.

**Admin rate limit.** `enforce_rate_limit` is a FastAPI dep that calls `KeyStore.consume_quota(key)` and raises 429 on refusal. It is attached to the admin router (`PUT`/`DELETE` consent, `GET` events, `DELETE` user) so those routes draw from the same per-key, per-minute DDB counter as chat. Chat's rate-limit check stays inside `ChatPipeline.run` so the 429 still produces a BLOCKED event with `block_reason=rate_limited`; admin 429s do not write events.

**Events pagination.** `GET /v1/users/{user_ref}/events` takes `limit` (1..200, default 50) and `cursor` (opaque, max 4096 chars). `EventStore.page_for_user` runs the user-time-index query with `Limit=limit` and `FilterExpression="app_id = :app_id"`, so filtering stays at DDB and never pulls another app's rows into memory. The response body is `{events, next_cursor}`; `next_cursor` is the base64url-encoded JSON of `LastEvaluatedKey` or `null` when the index is exhausted.

**Tolerant block_reason.** `EventStore` coerces an unknown `block_reason` to `None` and emits a `safe_log` warning (`event="unknown_block_reason"`, `exception_class="UnknownBlockReason"`, no raw value in the line) before passing the row to `Event.model_validate`, so a row from a DDB write made against a future schema does not fail a user's events read.

**Crafted cursor hardening.** The cursor is validated before DDB sees it: base64 must decode, JSON must parse to a dict whose keys are exactly `{pk, sk, gsi_pk, gsi_sk}` and whose values are all strings, and `gsi_pk` must match `USER#{user_hash}`. The DDB `query` call is also wrapped so a `ClientError`, `ParamValidationError` or `TypeError` from a hand-shaped key is converted to a 422; nothing about the internal error reaches the response body.

**Stack region and Bedrock scoping.** `infra/app.py` hard-codes `region="ap-south-1"` in `cdk.Environment`, so the stack cannot land anywhere else by accident. `bedrock:InvokeModel` is granted on `arn:aws:bedrock:{model_region}::foundation-model/{model_id}`, not `*`. The optional `CHILMAN_MODEL_REGION` setting flows through `infra/app.py` to the Lambda's environment and to the IAM resource; when it is set to a non-India region, masked prompts (identifiers tokenised but names and addresses NOT masked) leave India to reach the model. Infra tests cover both `ap-south-1` and `us-west-2` templates.

**HTTP API throttling.** The throttling rate and burst are attached to the auto-created `$default` stage via `api.default_stage.node.default_child.default_route_settings`, not a separate `$default-throttle` stage. The infra test enforces that only `$default` exists and that its `DefaultRouteSettings` has both limits set.

- [ ] **Step 1:** Write failing CDK assertion tests for the guarantees: keys table recovery is off; the Lambda role has no `s3:GetObject`; it has no `kms:Decrypt` on the archive key; the main table has TTL on `ttl` and the `user-time-index` GSI; the archive bucket blocks public access and expires objects after 365 days; the Lambda timeout is 28 seconds; the handler is `app.lambda_handler.handler`; `CHILMAN_HASH_SECRET_PARAMETER` is on the function.
- [ ] **Step 2:** Run `uv run pytest` inside `infra/`. Expected: FAIL.
- [ ] **Step 3:** Implement the stack and the packaging script (`backend/scripts/build_lambda.py`, Linux wheels with `pip --platform manylinux2014_x86_64 --only-binary=:all:`). Add the shared admin rate limit (`enforce_rate_limit`), `EventStore.page_for_user` with limit+cursor pagination and the `limit`/`cursor` query params on `GET /v1/users/{id}/events`, tolerant decoding of an unknown `block_reason` in `EventStore`, and the SSM hash-secret load in `app/lambda_handler.py`. Run again. Expected: PASS.
- [ ] **Step 4:** From `infra/`, run `cdk diff`, show the owner the output, and run `cdk deploy` only after approval.
- [ ] **Step 5:** Create a key with `scripts/create_api_key.py`, then run `uv run pytest tests/live -v` against the URL: one masked call, then erasure, then a 403. Search CloudWatch logs for the test PAN. Expected: tests PASS, no match.
- [ ] **Step 6:** Update `docs/` and `README.md`. Commit `feat: deploy core proxy`.
