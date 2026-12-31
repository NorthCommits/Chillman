# Chilman Plan 2: Benchmark, Playground and Red-team Agent Implementation Plan

> **For agentic workers:** the main session runs one wave at a time. In waves 1 to 4 it dispatches exactly two subagents in parallel, one per lane, and gives each its task text, "Global Constraints", "Lane rules" and the interfaces from Task 0. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Measure what Chilman's detection catches, let people try it in a browser, and search for misses with an agent.

**Architecture:** `backend/bench/` is a local command-line benchmark that reuses the app's `Detector` protocol. The playground is one stateless route on the existing Lambda plus a React site on S3 and CloudFront. The red-team agent reuses the benchmark's value generator and matching rule.

**Tech Stack:** Python 3.13, uv, pytest, FastAPI, Presidio, boto3, Pydantic AI, AWS CDK, React, Vite, TypeScript, Vitest.

**Spec:** `docs/chilman-plan-2-design.md`

## Global Constraints

- Follow `docs/engineering-standards.md`: no docstrings, no unnecessary comments, no emojis, structured inputs and outputs.
- Check Context7 before using any library API. No deprecated functions.
- AWS region is `ap-south-1`.
- Synthetic data only. Never log message text, identifiers or tokens.
- No real AWS or Groq calls in tests.
- No Docker starts. No `cdk deploy` without the owner approving the diff.
- Public repo: no account IDs, resource names, API URLs or keys.

## Lane rules

| Owner | May change |
| --- | --- |
| Lane A subagent | `backend/bench/`, `backend/tests/bench/` |
| Lane B subagent | `backend/app/`, `backend/tests/test_playground*.py`, `infra/`, `web/` (including its package files) |
| Main session only | `backend/pyproject.toml`, `infra/pyproject.toml`, lock files, `docs/`, `README.md`, `.env.example`, `.gitignore`, all git commands |

- Work on `develop` in one folder. No branches or worktrees.
- Subagents do not commit. A subagent that needs a dependency or another lane's file stops and reports.
- A subagent runs only its own tests while the other lane is working.
- After both finish, the main session runs all tests, commits, pushes and opens one PR, then stops until the owner merges.

All tests: `cd backend && uv run --group bench pytest -q`, `cd infra && uv run pytest -q`, and from wave 2 `cd web && npm test`.

## Review Focus

1. Text that already contains something like `<PAN_1>` must not be swapped for another value.
2. Spaced and Devanagari digits must give offsets that match the original text.
3. A partly covered value must count as a miss.
4. Guardrails returns matched text, not offsets, so repeated values must all be located.
5. A throttled or failed playground request must keep the visitor's text and say what happened.

---

## Wave 0 (main session alone)

### Task 0: Contracts, dependencies and access checks

**Files:**
- Create: `backend/bench/__init__.py`, `backend/bench/models.py`, `backend/bench/detectors/__init__.py`, `backend/bench/detectors/base.py`, `backend/bench/fixtures/results.example.json`, `backend/app/api/playground_schemas.py`
- Modify: `backend/pyproject.toml`, `docs/engineering-standards.md`, `.gitignore` (add `backend/bench/.cache/`, `web/dist/`)
- Test: `backend/tests/bench/test_models.py`

**Interfaces produced:**

```python
class Language(StrEnum): EN = "en"; HI = "hi"; HINGLISH = "hinglish"
class Split(StrEnum): TUNE = "tune"; TEST = "test"
class Sample(BaseModel): id: str; split: Split; language: Language; text: str; spans: list[Detection]; tags: list[str]
class DetectorStatus(StrEnum): RAN = "ran"; NOT_RUN = "not_run"
class TypeScore(BaseModel): identifier_type: IdentifierType; gold: int; caught: int; supported: bool; recall: float | None
class LanguageScore(BaseModel): language: Language; gold: int; caught: int; recall: float | None
class DetectorResult(BaseModel):
    name: str; status: DetectorStatus; reason: str | None
    by_type: list[TypeScore]; by_language: list[LanguageScore]
    recall: float | None; recall_any_type: float | None; precision: float | None
    false_alarms: int; clean_messages_flagged: int
    latency_ms_p50: float | None; latency_ms_p95: float | None; cost_per_1000_usd: float | None
class BenchmarkResults(BaseModel): generated_at: datetime; split: Split; sample_count: int; dataset_sha256: str; detectors: list[DetectorResult]

class BenchDetector(Protocol):
    name: str
    supported_types: frozenset[IdentifierType]
    cost_per_1000_usd: float
    def detect(self, text: str) -> list[Detection]: ...

class DetectorUnavailable(Exception):
    reason: str

class PlaygroundRequest(BaseModel): text: str (1..1000 chars); use_model: bool = False
class PlaygroundDetection(BaseModel): identifier_type: IdentifierType; start: int; end: int; token: str
class PlaygroundResponse(BaseModel): masked_text: str; detections: list[PlaygroundDetection]; reply_masked: str | None; reply_restored: str | None; model_error: str | None
```

All models forbid extra fields.

- [ ] **Step 1:** Write tests: `Sample` rejects an unknown field; `PlaygroundRequest(text="")` and `text="a" * 1001` raise; `results.example.json` validates as `BenchmarkResults` and includes one `ran` and one `not_run` detector.
- [ ] **Step 2:** Run them and confirm they fail.
- [ ] **Step 3:** Create the models and fixture. Add a `bench` dependency group (`presidio-analyzer`, `spacy`, a small English model, `pydantic-ai-slim[openai]`). It must not be a default group, so the Docker image and Lambda package stay unchanged.
- [ ] **Step 4:** Run all tests, then `uv run python scripts/build_lambda.py` and confirm no `presidio` or `spacy` in `build/lambda`.
- [ ] **Step 5:** Record the lane rules and the one-PR-per-wave flow in `engineering-standards.md`.
- [ ] **Step 6:** Give the owner these checks to run and report the results:

```bash
aws comprehend detect-pii-entities --region ap-south-1 --language-code en --text "test PAN ABCPE1234F"
aws bedrock create-guardrail --region ap-south-1 --name chilman-probe --blocked-input-messaging blocked --blocked-outputs-messaging blocked --sensitive-information-policy-config '{"piiEntitiesConfig":[{"type":"EMAIL","action":"ANONYMIZE"}]}'
aws bedrock-runtime apply-guardrail --region ap-south-1 --guardrail-identifier <id from above> --guardrail-version DRAFT --source INPUT --content '[{"text":{"text":"mail a@example.com"}}]'
aws cloudfront list-distributions
aws bedrock delete-guardrail --region ap-south-1 --guardrail-identifier <id from above>
```

If CloudFront is refused, stop and ask before Task 6.

**Step 6 results (owner, 2026-12-31):** `comprehend:DetectPiiEntities` is denied by a service control policy; Comprehend cannot be called from this account. Bedrock Guardrails works in `ap-south-1`. CloudFront listing is allowed. Task 5 must handle Comprehend as `not_run` without a scored row, and Task 6 may proceed.

---

## Wave 1

### Task 1 (Lane A): Dataset generator

**Files:** Create `backend/bench/dataset/{__init__,values,templates,generate,freeze}.py`, `backend/bench/data/dataset.jsonl`, `backend/tests/bench/test_dataset.py`

**Interfaces:**
- Consumes: `Sample`, `Split`, `Language`, `is_valid_aadhaar`
- Produces: `make_value(identifier_type: IdentifierType, rng: random.Random, style: str) -> str`; `fill(template: str, language: Language, rng: random.Random) -> tuple[str, list[Detection]]` with placeholders like `{PAN}`; `load_dataset(path: Path) -> list[Sample]`; `test_split_sha256(path: Path) -> str`; `python -m bench.dataset.generate` and `python -m bench.dataset.freeze` (writes `data/test.sha256`); `python -m bench.dataset.review` (writes `backend/bench/.cache/review.md`, grouping every message by split then language and listing each labelled value with its type)

- [ ] **Step 1:** Write tests:

```python
assert len(samples) == 300
assert Counter(s.split for s in samples) == {Split.TUNE: 100, Split.TEST: 200}
assert sum(not s.spans for s in samples) >= 90
assert {s.language for s in samples} == set(Language)
assert {d.identifier_type for s in samples for d in s.spans} == set(IdentifierType)
assert generate(seed=7) == generate(seed=7)
assert all(is_valid_aadhaar(s.text[d.start:d.end]) for s in samples for d in s.spans if d.identifier_type == IdentifierType.AADHAAR)
assert not FROZEN.exists() or FROZEN.read_text().strip() == test_split_sha256(DATA)
```

Also assert that spaced and Devanagari Aadhaar samples exist and each span's slice equals the inserted value exactly.

Also assert that no sample's `text` contains `{` or `}`, that all 300 texts are unique, that no sentence template appears in both tune and test, that both splits cover every `Language` and every `IdentifierType`, that the clean catalogue has at least 100 distinct sentences and the PII catalogue at least 100, that every clean template produces at most one sample, and that every PII template produces at most two samples.

Also assert that in both the tune split and the test split, at least half of the clean messages contain a look-alike value: an order, invoice, tracking or ticket number of 10 to 16 digits; a code shaped like a PAN (five letters, four digits, one letter); a code shaped like an IFSC (four letters, a `0`, six alphanumerics); or text with `@` that is not an email or UPI ID. Sentences stay distinct across splits.
- [ ] **Step 2:** Run and confirm failure.
- [ ] **Step 3:** Implement. Templates are written by hand in the file, not generated at run time. Include number-words and mid-sentence language switches, tagged. Clean messages contain look-alikes such as order numbers. The placeholder style part accepts letters and digits (so `{PHONE:plus91}` works). Each template carries its `Split` explicitly; partition so no sentence crosses splits and each split covers all languages and identifier types. Clean templates appear at most once, PII templates at most twice.
- [ ] **Step 4:** Run `uv run --group bench pytest tests/bench/test_dataset.py -q`; all pass. Regenerate `backend/bench/data/dataset.jsonl` with `uv run --group bench python -m bench.dataset.generate`. Do not run `freeze`.

### Task 2 (Lane B): Playground API

**Files:** Create `backend/app/api/playground.py`, `backend/tests/test_playground.py`. Modify `backend/app/main.py`, `infra/stacks/chilman_stack.py`, `infra/tests/test_stack.py`

**Interfaces:**
- Consumes: playground schemas, `get_model_client`, `RuleDetector`, `TokenSession`, `tokenise`, `restore`, `find_tokens`
- Produces: `POST /v1/playground/run`, no auth

- [ ] **Step 1:** Write tests with the fake model:

```python
assert body["masked_text"] == "My PAN is <PAN_1>"
assert body["detections"] == [{"identifier_type": "PAN", "start": 10, "end": 20, "token": "<PAN_1>"}]
assert body["reply_masked"] is None and fake_model.calls == []
assert "ABCPE1234F" not in str(fake_model.calls)
assert body["reply_restored"] == "Received ABCPE1234F"
```

Also: a model timeout or failure returns 200 with `masked_text` and `model_error` set to `model_timeout` or `model_error`; input `"<PAN_1> and ABCPE1234F"` masks the real PAN as `<PAN_2>` and leaves `<PAN_1>` alone; Devanagari input offsets slice back to the original value; 1001 characters returns 422 without echoing the text; no DynamoDB, KMS or S3 dependency is called; captured logs do not contain the PAN.
Infra test: a `POST /v1/playground/run` route exists and the default stage sets its throttle to rate 2, burst 5, keeping the existing defaults.
- [ ] **Step 2:** Run and confirm failure.
- [ ] **Step 3:** Implement. Replies are capped at 256 tokens. Log only type counts through `safe_log`.
- [ ] **Step 4:** Run the playground and infra tests; all pass.

---

## Wave 2

### Task 3 (Lane A): Scorer, Chilman and Presidio adapters

**Files:** Create `backend/bench/scoring.py`, `backend/bench/detectors/{chilman,presidio}.py`, `backend/tests/bench/{test_scoring,test_detectors}.py`

**Interfaces:**
- Consumes: `BenchDetector`, `Sample`, `DetectorResult`, `RuleDetector`
- Produces: `is_caught(gold: Detection, found: list[Detection], match_type: bool) -> bool`; `score(detector: BenchDetector, samples: list[Sample]) -> DetectorResult`

- [ ] **Step 1:** Write tests:

```python
assert not is_caught(gold(0, 12), [found(0, 8)], match_type=False)
assert is_caught(gold(0, 12), [found(0, 8), found(8, 12)], match_type=False)
assert not is_caught(gold_pan, [same_span_as_phone], match_type=True)
assert result.false_alarms == 1 and result.clean_messages_flagged == 1
assert upi_score.supported is False and upi_score.caught == 0
```

Also: recall is `None` when there is no gold value; Presidio finds a PAN with `supported_types` excluding what it cannot detect (use `pytest.importorskip("presidio_analyzer")`).
- [ ] **Step 2 to 4:** Confirm failure, implement, confirm pass. Switch Presidio's Indian recognisers on explicitly and check their names in Context7.

### Task 4 (Lane B): Playground page

**Files:** Create `web/` (Vite, React, TypeScript): `src/api.ts`, `src/pages/Playground.tsx`, `src/App.tsx`, tests beside them

**Interfaces:**
- Consumes: the playground request and response shapes; `VITE_API_URL`
- Produces: `npm test`, `npm run build` to `web/dist`

- [ ] **Step 1:** Write Vitest tests with a mocked `fetch`: submitting shows original, masked and restored text; "Ask the model" sends `use_model: true`; a 429 shows "Too many requests, try again shortly" and keeps the typed text; `model_error` still shows masked text; the notice says to use made-up data only, that masked text goes to a model in the US and that names and addresses are not masked.
- [ ] **Step 2 to 4:** Confirm failure, implement, confirm pass. Prefill an example with a fake PAN. Render replies as text, never as HTML.

---

## Owner gate (before any scored run)

Read `backend/bench/data/dataset.jsonl`, check the messages and labels, and ask for fixes. Then the main session runs `uv run --group bench python -m bench.dataset.freeze` and commits `test.sha256`. Waves 3 and 4 may be built while this is pending.

## Wave 3

### Task 5 (Lane A): AWS adapters and run command

**Files:** Create `backend/bench/detectors/{comprehend,guardrails}.py`, `backend/bench/{cache,run,public_set}.py`, `backend/tests/bench/{test_aws_detectors,test_run}.py`

**Interfaces:**
- Consumes: `score`, `BenchDetector`, `DetectorUnavailable`, `load_dataset`, `test_split_sha256`
- Produces: `python -m bench.run --split tune|test --output <path>` writing `BenchmarkResults`

- [ ] **Step 1:** Write tests with botocore stubs: Comprehend `IN_AADHAAR` and `IN_PERMANENT_ACCOUNT_NUMBER` map to `AADHAAR` and `PAN`; unmapped types are dropped; Devanagari text offsets slice correctly; a Guardrails match that appears twice yields two detections; `AccessDeniedException` or `SubscriptionRequiredException` produces a `not_run` result with the error code only; a second run makes no AWS calls (cache); `--split test` exits with an error when `test.sha256` is missing or does not match. Also assert that the adapter's guardrail config sets both `inputAction: ANONYMIZE` and `inputEnabled: true` on every PII entity and every regex, for the built-in and the custom-patterns passes.
- [ ] **Step 2 to 4:** Confirm failure, implement, confirm pass. Guardrails runs twice: built-in types, then with custom patterns. Read the licence of `Pranshurs/ylemis-india-pii-benchmark` before writing its loader; if unclear, skip it and report why.

**Guardrails PII config.** Each `piiEntitiesConfig` entry and each `regexesConfig` entry must set `inputAction: ANONYMIZE` and `inputEnabled: true`. With only `action: ANONYMIZE`, `ApplyGuardrail` with `source=INPUT` returned `NONE` in the Wave 0 probe. Test that the adapter's guardrail config sets both fields on every entry.

### Task 6 (Lane B): Web hosting stack

**Files:** Create `infra/stacks/web_stack.py`, `infra/tests/test_web_stack.py`. Modify `infra/app.py`, `infra/stacks/chilman_stack.py`

**Interfaces:**
- Consumes: `web/dist`
- Produces: `ChilmanWebStack` with `distribution`; `ChilmanStack(web_origin: str | None)`; the site URL as a stack output

- [ ] **Step 1:** Write tests: the site bucket blocks public access; CloudFront reads it through origin access control; the default object is `index.html` and unknown paths return it; with `web_origin` set, the HTTP API CORS allows only that origin, `POST` and `content-type`; without it, there is no CORS.
- [ ] **Step 2 to 4:** Confirm failure, implement, confirm pass. `app.py` creates the web stack only when `web/dist` exists, so build the web app before any diff or deploy.

---

## Wave 4

### Task 7 (Lane A): Red-team agent

**Files:** Create `backend/bench/redteam/{__init__,agent,harness,run}.py`, `backend/tests/bench/test_redteam.py`

**Interfaces:**
- Consumes: `fill`, `is_caught`, `RuleDetector`, the `CHILMAN_LLM_*` settings
- Produces: `python -m bench.redteam.run --budget 30`, writing candidate misses to `backend/bench/.cache/redteam.jsonl`

- [ ] **Step 1:** Write tests with Pydantic AI's test model: stops at the budget; a sentence the rules miss is written as a `Sample`; a caught one is not; the model never receives a filled-in value, only placeholders; `dataset.jsonl` is unchanged; calls are spaced at least 6 seconds apart (inject the clock).
- [ ] **Step 2 to 4:** Confirm failure, implement, confirm pass. Stop cleanly on a rate limit and keep what was found.

### Task 8 (Lane B): Scoreboard page

**Files:** Create `web/src/pages/Scoreboard.tsx` and its test. Modify `web/src/App.tsx`

**Interfaces:**
- Consumes: `/results.json` in the `BenchmarkResults` shape; use `results.example.json` as the test fixture

- [ ] **Step 1:** Write tests: each detector has a row; `not_run` shows its reason and no scores; `supported: false` shows "unsupported"; a `null` value shows a dash; a missing file shows "Results not published yet". The example fixture is never shipped as `/results.json`.
- [ ] **Step 2 to 4:** Confirm failure, implement, confirm pass.

---

## Wave 5 (main session alone)

### Task 9: Scored run, publish and deploy

- [ ] Confirm `test.sha256` is committed.
- [ ] Owner runs the tune pass first: `uv run --group bench python -m bench.run --split tune --output backend/bench/.cache/results.tune.json`.
- [ ] Owner runs the scored pass: `uv run --group bench python -m bench.run --split test --output ../web/public/results.json`.
- [ ] Check every `not_run` reason and list the misses in `docs/benchmark.md`. Report targets that were missed.
- [ ] Update `README.md` and `docs/technical-design.md`.
- [ ] All tests, then commit and PR.
- [ ] Before any `cdk diff` or `cdk deploy`: rebuild the web bundle with the API Gateway URL in `VITE_API_URL` (`cd web && VITE_API_URL=https://<api-id>.execute-api.ap-south-1.amazonaws.com npm run build`). The CloudFront stack reads `web/dist` at synth time, so a stale or default-URL bundle gets shipped silently.
- [ ] After merge: build the Lambda and web app, show `cdk diff --method=template --all`, wait for the owner's approval, then `cdk deploy --method=direct --all`.
- [ ] Verify the live playground with a fake PAN and confirm the logs do not contain it.
