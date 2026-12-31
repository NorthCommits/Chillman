# Chilman plan 2: benchmark, playground and red-team agent

2026-12-31. Status: awaiting owner approval.

## Intent

Plan 1 showed that the proxy works. Plan 2 shows how well its detection works and lets someone try it in a browser. The project is for learning AWS, implementing a DPDP proxy and demonstrating it.

## Goals

- A repeatable benchmark that reports what each detector catches and misses.
- A playground showing original, masked and restored text.
- A public scoreboard built from real results, including misses.
- A red-team agent that searches for identifiers the rules fail to catch.
- Faster delivery with two subagents working on independent tasks.

## Non-goals

The console, sign-in, generative UI, detecting names and addresses, detector choice per request, and the Chitragupta model.

## Would make this a failure

- Rules tuned on the messages they are scored on.
- A score shown for a detector that did not run.
- Playground text being stored or logged.

## Approaches

| Approach | Trade-off | Decision |
| --- | --- | --- |
| Shared formats first, then benchmark and playground in two lanes | Fastest; formats must be right early | Chosen by owner |
| Benchmark, then playground | Simpler; nothing to demo for longer | Rejected |
| Playground, then benchmark | Quick demo; weakest substance | Rejected |

## Decisions

### Benchmark

- Lives in `backend/bench/` and runs from the command line on the owner's machine, not on Lambda.
- Its libraries sit in a `bench` dependency group, so the Lambda package does not grow.
- 300 synthetic messages in English, Hindi (Devanagari) and Hinglish: 100 for tuning, 200 for scoring. At least 90 have no identifiers but contain look-alikes.
- Messages are sentence templates with placeholders. A script fills in synthetic values with a fixed seed, so span labels are exact.
- The owner reviews the messages and labels. The test split is then frozen with a committed SHA-256, and a test fails if it changes. No scored run happens before this.
- Rules may be changed using the tuning split only.
- Also score a public India PII set if its licence and format allow, to reduce author bias.

One message per line (JSONL):

```json
{"id": "t-001", "split": "test", "language": "hinglish", "text": "...", "spans": [{"identifier_type": "PAN", "start": 8, "end": 18}], "tags": ["spaced-digits"]}
```

**Detectors.** Each implements the existing `Detector` protocol and returns the existing `Detection` model.

| Detector | Notes |
| --- | --- |
| Chilman rules | The current `RuleDetector` |
| Presidio | Indian recognisers switched on |
| Amazon Comprehend | `ap-south-1`, language set to English |
| Bedrock Guardrails | `ap-south-1`, built-in types, then with custom patterns |

An AWS detector the account cannot call is shown as "not run", with the reason. AWS responses are cached to a git-ignored folder so each message is paid for once.

**Scoring.**

- A value counts as caught only if detections cover its whole span, because a partly masked value still leaks.
- Recall and precision are reported by type and by language. A second figure ignores the type label, to show what was masked at all.
- A type a detector does not support counts as a miss and is marked "unsupported".
- A detection that overlaps no labelled span is a false alarm.
- Latency and estimated cost per 1,000 messages are reported.
- Output is one `results.json`, which the scoreboard reads.

### Playground API

`POST /v1/playground/run`, no API key.

Request: `{"text": "...", "use_model": false}`

Response: `{"masked_text": "...", "detections": [{"identifier_type": "PAN", "start": 8, "end": 18, "token": "<PAN_1>"}], "reply_masked": null, "reply_restored": null, "model_error": null}`

- Text is capped at 1000 characters and replies at 256 tokens.
- Tokens live in memory for one request. No vault, archive, event or consent record is written.
- Logs carry type counts only.
- The route has its own low throttle in API Gateway (2 requests a second, burst 5).
- No daily cap on model calls, as there is no audience yet. Visitors and bots share the owner's Groq daily quota, so a cap can be added before the demo is publicised.
- A model failure still returns the masked text, with `model_error` set.

### Web

- `web/`, React with Vite, two pages: Playground and Scoreboard.
- Hosted on S3 and CloudFront from a separate CDK stack. CORS allows that origin only.
- The playground states that only made-up data should be entered and that masked text goes to a model in the US. Names and addresses are not masked.

### Red-team agent

- Pydantic AI, using the configured OpenAI-compatible provider (Groq).
- The model proposes sentences with placeholders, code fills in synthetic values, and the harness records any value the rules miss. The agent sees the misses and tries variations.
- Default budget: 30 model calls per run, paced under 10 a minute.
- It writes candidate misses to a file for the owner to review. It never writes to the benchmark test split.

## Task order

| Wave | Lane A | Lane B |
| --- | --- | --- |
| 0 | Main session alone: shared formats, dependencies, AWS access checks | |
| 1 | Dataset generator | Playground API |
| 2 | Scorer, Chilman and Presidio adapters | Playground page |
| Owner | Review labels, then freeze the test split | |
| 3 | Comprehend and Guardrails adapters, run command | Web hosting stack |
| 4 | Red-team agent | Scoreboard page |
| 5 | Main session alone: scored run, publish results, docs, deploy | |

Waves 0 to 2 do not depend on the owner's review. Waves 3 and 4 can be built while it is pending; only the scored run waits.

## Working rules for parallel tasks

| Owner | Files |
| --- | --- |
| Lane A | `backend/bench/`, `backend/tests/bench/` |
| Lane B | `backend/app/`, `backend/tests/test_playground*.py`, `infra/`, `web/` |
| Main session only | `pyproject.toml`, `uv.lock`, `docs/`, `README.md`, `.env.example`, git |

- Both lanes work on `develop` in one working folder. No new branches.
- Subagents do not commit, push or change dependencies.
- After each wave the main session runs every test, commits, pushes and opens one pull request. The next wave starts after the owner merges it.
- `engineering-standards.md` is updated in wave 0 to record this.

## Checks needed in wave 0

The account is limited to one region and has refused services before, so check that it can use:

1. Comprehend `DetectPiiEntities` in `ap-south-1`.
2. Guardrails `ApplyGuardrail` in `ap-south-1`.
3. CloudFront, which is a global service.

If CloudFront is refused, stop and ask the owner before choosing other hosting.

## Success measures

Targets from the PRD, not results: 97% recall or better on Aadhaar, PAN and UPI in the test split, and 95% precision or better across types. Missing a target is published, not hidden.

## Left to the builder

Page layout and styling, template wording, internal module layout inside each lane, and the Presidio language model.
