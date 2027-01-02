# Engineering standards

These rules apply to all code in this repository.

## 1. Environment variables (`backend/.env`)

| Key | Value or source |
|---|---|
| `AWS_PROFILE` | `default`, local development only |
| `AWS_REGION` | `ap-south-1` |
| `CHILMAN_MODEL_PROVIDER` | `openai_compatible` (default) or `bedrock`. Picks which `ModelClient` the pipeline uses |
| `CHILMAN_MODEL_ID` | Model id for the active provider. Groq: `openai/gpt-oss-20b`. Bedrock: `openai.gpt-oss-20b-1:0` |
| `CHILMAN_LLM_BASE_URL` | OpenAI-compatible base URL. Required when `CHILMAN_MODEL_PROVIDER=openai_compatible`. For Groq: `https://api.groq.com/openai/v1` |
| `CHILMAN_LLM_API_KEY` | Secret. Required locally when `CHILMAN_MODEL_PROVIDER=openai_compatible`. Lambda leaves this empty and reads from SSM. Never logged |
| `CHILMAN_LLM_API_KEY_PARAMETER` | SSM SecureString name on Lambda (for example `/chilman/llm_api_key`); the handler reads it with `WithDecryption=True` and populates `CHILMAN_LLM_API_KEY` before FastAPI starts. Empty locally |
| `CHILMAN_MAIN_TABLE` | `chilman-main` |
| `CHILMAN_KEYS_TABLE` | `chilman-keys` |
| `CHILMAN_HASH_SECRET` | Secret, from `openssl rand -hex 32` |
| `CHILMAN_LOG_FILE` | Absolute path to a rotating JSON-line log file. Empty disables file logging. Lambda keeps it empty and relies on CloudWatch. |
| `CHILMAN_KMS_KEY_ID` | Filled after the first CDK deploy |
| `CHILMAN_ARCHIVE_KMS_KEY_ID` | Filled after the first CDK deploy |
| `CHILMAN_ARCHIVE_BUCKET` | Filled after the first CDK deploy |
| `CHILMAN_HASH_SECRET_PARAMETER` | SSM SecureString name on Lambda (for example `/chilman/hash_secret`); the handler reads it with `WithDecryption=True` and populates `CHILMAN_HASH_SECRET` before FastAPI starts. Empty locally. |
| `CHILMAN_MODEL_REGION` | Optional. Region for the Bedrock client only; ignored by the openai-compatible provider. Defaults to `AWS_REGION`. When set to a non-India region such as `us-west-2`, masked prompts (user content with Indian identifiers tokenised, but names and addresses are not masked by the detector) leave India to reach the Bedrock model. Every other AWS client (DynamoDB, KMS, S3, SSM) stays on `AWS_REGION`. Note that the default provider (openai-compatible, pointed at Groq) already sends masked prompts to the US regardless of this setting. |
| `CHILMAN_PLAYGROUND_IP_LIMIT_PER_MINUTE` | Per-IP request cap on the public playground endpoint, over one minute. Default `5`. Over the limit returns HTTP 429. |
| `CHILMAN_PLAYGROUND_IP_LIMIT_PER_DAY` | Per-IP request cap on the public playground endpoint, over one UTC day. Default `30`. Over the limit returns HTTP 429. |
| `CHILMAN_PLAYGROUND_MODEL_LIMIT_PER_DAY` | Global cap on playground model calls across all visitors, over one UTC day. Default `300`. Over the limit, masking still works and the response carries `model_error = "model_limit"`. |

- Never commit `.env`. Keep `.env.example` with the same keys and no secret values.
- No AWS access keys in `.env`. Use the CLI sign-in locally and IAM roles on AWS.
- Read settings through one typed settings class. Add any new key there, to `.env.example` and to this table.

## 2. Comments and docstrings

- Code must be clean and clear on its own.
- No long docstrings. By default, write none.
- Minimal to no comments. Comment only to explain why, never what.

## 3. Emojis

- No emojis anywhere in the code, including logs and error messages.

## 4. File structure

- Think through the design before writing.
- Order each file: imports, constants, classes, helper functions, main functions.
- Follow the same flow in every file.

## 5. Naming

- Use clear, meaningful names for variables, functions and classes.
- Avoid abbreviations and vague names such as `data`, `temp` or `handle`.

## 6. Structured inputs and outputs

- Use Pydantic models for API requests, API responses, agent tool inputs and tool results.
- Do not pass raw dictionaries between modules.
- Type-hint every function.

## 7. Project structure

- Follow the backend layout in `docs/technical-design.md`.
- Every file must have a clear reason to exist and one responsibility.
- Do not dump unrelated code into one file.
- Do not create near-empty files holding 2 or 3 lines; put that code where it belongs. Package `__init__.py` files are the exception.

## 8. Documentation

- When a new decision is made or approved by the project owner, update `docs/PRD.md`, `docs/technical-design.md` and `README.md` as affected, in the same change.
- Documents must never be stale. If code and documents disagree, say so and resolve it.
- Do not record a proposal as a decision until the owner approves it.
- Write pull request descriptions and specs in plain, human English: short sentences, concrete nouns, the reason before the detail. No AI-assistant phrasing ("I've gone ahead and ...", "comprehensive solution", "robust"), no emojis, no bullet soup, no restating the diff line-by-line. Name what changed, why it changed and what a reviewer should look at. If a point needs no sentence, cut it.

## 9. Libraries

- Consult Context7 before writing code that uses a library, SDK or AWS service.
- Do not use deprecated functions or APIs.

## 10. Privacy rules

- Raw identifiers must never reach the model, application logs or error messages.
- If detection, storage or archiving fails, send nothing to the model.
- Use synthetic data only in tests, fixtures and the playground.

## 11. Tests and completion

- Add tests with every behaviour change.
- Run the tests before reporting work as done, and report failures as they are.

## 12. AWS prerequisites

- `openai.gpt-oss-20b-1:0` in `ap-south-1` is blocked by an account-level restriction; an AWS Support case is needed to lift it before Task 6 can call the model live.
- Amazon Comprehend is not subscribed on this account; enable it before the plan 2 benchmark.
- Local tests use moto only and must stay unaffected by either gap.

## 13. Git workflow

- Work only on the existing `develop` branch. Never create a new branch or git worktree, even if a skill or tool suggests it.
- Never commit or push to `main`, and never merge or force-push.
- Before starting a task, check that the branch is `develop`, then run `git fetch` and `git merge origin/main`. If there is a conflict, stop and report it.

Do one task at a time, in this order:

1. Implement the task and write its test cases.
2. Run the tests. For each failure, find out why and fix the cause. Never delete, skip or weaken a test to make it pass.
3. When all tests pass, commit and push to `develop`.
4. Write a summary: what was built, what failed and why, how it was fixed, the final test results and anything still open.
5. Open a pull request from `develop` to `main` with `gh pr create`, using the summary as its description.
6. Stop. The project owner reviews and merges. Start the next task only after the pull request is merged.

## 14. Containers

Claude never starts or stops Docker containers, with `docker`, `docker compose`, `podman`, or any other runtime. When a task needs containers, write the exact commands the owner should run (for example `docker compose up --build`, `docker compose logs -f backend`, `docker compose down`) and wait for them to run.

## 15. Parallel lanes (plan 2)

Plan 2 runs wave by wave. In waves 1 to 4 the main session dispatches exactly two subagents in parallel, one per lane. Everyone, main session included, stays on `develop` in one working folder; no new branches or worktrees.

| Owner | May change |
| --- | --- |
| Lane A subagent | `backend/bench/`, `backend/tests/bench/` |
| Lane B subagent | `backend/app/`, `backend/tests/test_playground*.py`, `infra/`, `frontend/` (including its package files) |
| Main session only | `backend/pyproject.toml`, `infra/pyproject.toml`, lock files, `docs/`, `README.md`, `.env.example`, `.gitignore`, all git commands |

Subagent rules:

- Do not commit, push, change dependencies, or edit another lane's files.
- A subagent that needs a dependency or another lane's file stops and reports.
- Run only your own lane's tests while the other lane is working.

After both lanes finish each wave, the main session runs every test suite, commits, pushes and opens one pull request from `develop` to `main`. The next wave only starts after the owner merges it. All tests: `cd backend && uv run --group bench pytest -q`, `cd infra && uv run pytest -q`, and from wave 2 `cd frontend && npm test`.
