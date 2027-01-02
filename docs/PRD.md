# Chilman: product requirements

Dec 29, 2026 · @Swapnil Bhattacharya

## Summary

Chilman is a privacy proxy that sits between an Indian app and a large language model. It masks personal data before the model sees it, restores it in the reply, records consent and purpose, and handles erasure.

It also has a public website with documentation and a signed-in console, where a generative UI answers a developer’s questions about their own privacy evidence.

The idea itself is not new. The bet is on two things existing projects rarely show together:

- A reproducible benchmark of managed AWS detectors against open ones on Hinglish, Hindi and English.
- Erasure that respects the one-year retention rule, with a receipt proving what was destroyed and what was held.

Chilman helps a team meet some DPDP duties. It does not make an app compliant, and it must never be marketed that way.

## Problem

Apps send chats and KYC text to LLMs, and the business stays answerable for that data. Most DPDP duties apply from 13 May 2027 ([rule-by-rule timeline](https://www.digio.in/co-trust/dpdp-hub/the-dpdp-rules-2025-explained-rule-by-rule/)).

| Duty | What the law asks | What Chilman does |
| --- | --- | --- |
| Responsibility | The business answers for its processors ([s.8(1), 8(2)](https://dpdprules.org/act/8)) | Keeps raw identifiers away from the model |
| Security | Reasonable safeguards, including masking or encryption; penalty up to ₹250 crore ([Rule 6 and penalty](https://vitisecurity.com/dpdp-act-india/)) | Masking, encryption, access control, logs |
| Withdrawal | Processing stops, including at processors ([s.6(6)](https://cadp.in/resources/official-texts/dpdp-act-2023/)) | Blocks calls for withdrawn users |
| Erasure | Erase unless a law requires retention ([s.8(7)](https://dpdprules.org/act/8)) | Destroys the user’s live data |
| Retention | Keep personal data, traffic data and logs at least one year ([Rule 8(3)](https://du991dnb5pm56.cloudfront.net/documents/dpdpa/DPDP_Rules_2025_English_only.pdf), [Rule 6(1)(e)](https://dpdpactindia.in/dpdp-rules/rule-6/)) | Holds a sealed copy that the app cannot read |

⚠️ “Delete user X everywhere” is not safe as a promise. Rule 8(3) keeps even personal data for a year, for purposes the Rules list. How it applies to a given business needs a lawyer.

## Landscape

Masking Indian IDs is already well covered, so detection alone will not set Chilman apart.

| Tool | What it offers | What it leaves for Chilman |
| --- | --- | --- |
| [MaskFlow](https://maskflow.in/) | Open-source gateway, 17 Indian types, streaming restore, published benchmarks | Its home page mentions no consent log or erasure |
| [Protecto](https://www.protecto.ai/in/) | Commercial masking and vault with a DPDP focus | Enterprise product |
| [Chitragupta](https://huggingface.co/LatentAILabs/chitragupta-pii-indic) | Open-weights model for 18 types in 13 languages; its authors report 99.0% masking against 55.0% for Presidio on their synthetic set | A detector, not a proxy |
| [Presidio](https://github.com/data-privacy-stack/presidio/pull/2036) | Indian recognisers, switched off by default ([test](https://github.com/AyushAditya444/data-leak-guard/pull/7)) | Needs tuning and a proxy around it |
| [IndiMasq](https://github.com/harshita1615/indimasq), [dpdpshield](https://github.com/harshhrathoree/dpdpshield/pull/2) | Small open projects with the same core idea | Close to the original slide |

**AWS managed detectors each have a hole.** Amazon Comprehend has Aadhaar and PAN types but supports [English and Spanish only](https://docs.aws.amazon.com/comprehend/latest/dg/how-pii.html). Bedrock Guardrails lists [Hindi](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-supported-languages.html) but has [no Indian ID types](https://docs.aws.amazon.com/pdfs/bedrock/latest/APIReference/bedrock-api.pdf), so it needs custom patterns. Neither page speaks to romanised Hinglish.

I found no public comparison of these two on Hinglish. The search was not exhaustive.

## Users and goals

| User | Need |
| --- | --- |
| Developer at a small Indian fintech, health or support app (primary) | Add masking by changing one base URL |
| Privacy or security lead | Evidence of consent, purpose and erasure |
| Visitor to the public playground | See what gets masked, and what gets missed |
| Signed-in developer | Manage apps and keys, and ask what was masked, blocked or erased |

**Goals**

- No detected identifier reaches the model.
- One-line integration with OpenAI-style clients.
- Published, repeatable detector scores.
- A live deployment on AWS within the $100 credit.
- A signed-in console whose agent never receives stored personal data.

**Non-goals for version 1:** streaming on the proxy endpoint, images and documents, SDKs, multi-member teams and roles, a consent manager, and legal certification.

**Success metrics** (proposed targets, not results)

| Metric | Target |
| --- | --- |
| Recall on Aadhaar, PAN, UPI ID (held-out set) | 97% or more |
| Precision across all types | 95% or more |
| Added latency, rules only, 95th percentile | under 300 ms |
| Raw identifiers found in application logs | 0 |
| Erasure test: live data readable afterwards | 0 records |

## Requirements

P0 is needed to ship; P1 follows.

| ID | Requirement | Priority |
| --- | --- | --- |
| R1 | `POST /v1/chat/completions`, OpenAI-compatible, with user and purpose headers | P0 |
| R2 | Detect Aadhaar, PAN, phone, UPI ID, bank account, IFSC and email, including spaced and Devanagari digits | P0 |
| R3 | Replace values with stable tokens such as `<AADHAAR_1>` and restore them in the reply | P0 |
| R4 | Fail closed: if detection errors, nothing is sent to the model | P0 |
| R5 | Refuse calls with no recorded consent for that purpose, or after withdrawal | P0 |
| R6 | Append-only log of user, purpose, types found and time, with no raw values | P0 |
| R7 | `DELETE /v1/users/{id}` destroys live mappings and the user’s data key, then returns a receipt | P0 |
| R8 | Sealed, encrypted one-year archive that the application role can write but not read | P0 |
| R9 | API keys and per-key rate limits | P0 |
| R10 | Playground showing original, masked and restored text side by side | P0 |
| R11 | Public scoreboard from the benchmark | P0 |
| R12 | Detector choice per request | P1 |
| R13 | Names and addresses | P1 |
| R14 | Streaming replies | P1 |
| R15 | Public landing page and documentation | P1 |
| R16 | Sign-in, and self-service apps and API keys | P1 |
| R17 | Console with normal screens for usage, events and erasure | P1 |
| R18 | Generative UI: an agent picks charts, tables and cards to answer questions (AG-UI) | P1 |
| R19 | Experiment: the agent composes layouts from a fixed catalog (A2UI) | P2 |

The playground accepts synthetic data only and says so on screen. It stores nothing a visitor types. Abuse protection sits in front of it: per source IP, five requests a minute and thirty a day, with HTTP 429 over the limit; across all visitors, three hundred model calls a day, over which masking still works and the response signals `model_limit` so the UI can explain. Counters are keyed-hashed by IP, stored with a TTL, and updated atomically; existing API Gateway throttles stay in place.

## Console and generative UI

The console comes after the proxy works. Every task must also be possible without the agent.

**Questions it should answer**

- What kinds of data were masked this week?
- Which calls were blocked, and why?
- What happened to this user’s data?

**Rules**

- The agent reads counts, types, times and outcomes, never original values.
- What a developer types is masked before the model sees it.
- The agent sees only the signed-in developer’s apps.
- It cannot erase or create keys. It can show a button that the developer presses.
- It chooses from approved components and never writes HTML or script.

## Architecture

A serverless proxy in Mumbai (ap-south-1) keeps the fixed cost near zero.

![Diagram: Only masked text reaches the model (Chilman request flow)](images/chart-637d31fe55a76fee.png)

+ Your app · real values
+ Chilman proxy (highlighted) · mask and restore
+ Bedrock model · tokens only
+ Detectors · rules and AWS detectors
+ Consent and vault · DynamoDB and KMS, erasable
+ Sealed archive · S3, kept one year
+ Your app ↔ Chilman proxy
+ Chilman proxy ↔ Bedrock model
+ Chilman proxy → Consent and vault
+ Chilman proxy → Detectors
+ Chilman proxy → Sealed archive

| Part | AWS service | Note |
| --- | --- | --- |
| API | API Gateway, Lambda running FastAPI | No servers left running |
| Consent, log, token vault | DynamoDB | Point-in-time recovery off for the key table, so deleted keys stay deleted |
| Encryption | KMS, one data key per user | Deleting the wrapped key makes that user’s live data unreadable |
| Sealed archive | S3 with a one-year lifecycle | Separate key and reader role |
| Model | Open-weight model on Bedrock, [available in Mumbai](https://aws.amazon.com/about-aws/whats-new/2025/09/open-ai-open-weight-models-new-regions-aws-bedrock) | Avoids global routing |
| Playground | S3 and CloudFront | Static site |
| Deployment | AWS CDK in Python, AWS Budgets alarm | Repeatable setup |
| Sign-in | Amazon Cognito | Console only; client apps still use API keys |
| Console agent | Lambda with a streaming function URL | Separate from the proxy |

Bedrock model invocation logging is [off by default](https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html); keep it off unless its storage joins the erasure and retention design.

**Approaches considered**

| Approach | Trade-off | Decision |
| --- | --- | --- |
| A. Pattern-matching proxy only | Fastest, looks like existing projects | Rejected |
| B. Proxy, erasure design and benchmark | More work, produces original findings | Chosen |
| C. Full gateway with SDKs, streaming, dashboards | Competes directly with mature tools | Later, if ever |

## Benchmark plan

The benchmark is the part worth showing, so it has to be fair enough to survive a sceptical reader.

**Detectors compared**

| Detector | Setup |
| --- | --- |
| Chilman rules | Patterns, checksums (Verhoeff for Aadhaar), nearby context words |
| Amazon Comprehend | Language set to English |
| Bedrock Guardrails | Built-in types, then built-in plus custom patterns |
| Presidio | Indian recognisers switched on |
| Chitragupta (stretch) | Open-weights model |

**Test set:** 300 synthetic messages across Hinglish, Devanagari Hindi and English. At least 90 contain no personal data but include look-alikes such as 12-digit order numbers. Others use spaced digits, numbers written as words and mid-sentence switches.

**Fairness rules**

- Tune rules on 100 messages and report scores only on the other 200.
- Freeze the test set before the first scored run.
- Also score a public set, such as [Ylemis India-PII](https://huggingface.co/datasets/Pranshurs/ylemis-india-pii-benchmark), because the author of the rules should not be the only author of the test.
- Publish the data, code and every miss.

**Reported per detector:** recall and precision by type and language, false alarms on clean messages, latency and cost per 1,000 messages.

Synthetic Aadhaar numbers that pass the checksum could match a real one by chance. Label the set as synthetic and attach no other real detail.

## Delivery

The build should cost well under the $100 credit; keeping total spend under $10 is my estimate, not a quote.

| Cost item | Basis |
| --- | --- |
| Comprehend, one run of 300 short messages | About $0.09 at [$0.0001 per unit, 3-unit minimum](https://barkingiguana.com/writing/keeping-pii-out-of-llm-prompts-and-logs/) |
| Guardrails PII, one run | About $0.03 at [$0.10 per 1,000 text units](https://cybersecurityaitools.com/tools/aws-bedrock-guardrails/); pattern filters are free |
| Model, Lambda, DynamoDB, S3 | Small at demo traffic (estimate) |
| KMS key | About $1 a month (from memory, check AWS pricing) |

**Milestones**

| Milestone | Done when |
| --- | --- |
| M0 Setup | Repository, CDK, budget alarm; Comprehend, Guardrails and the model each answer from Mumbai |
| M1 Detection | Rules pass tests on the tuning set |
| M2 Proxy | A call is masked, answered and restored locally |
| M3 Consent and erasure | Withdrawal blocks calls; erasure test passes |
| M4 Deploy | Live on AWS with keys and rate limits |
| M5 Benchmark | Frozen test set scored; scoreboard and playground public |
| M6 Ship | README, demo video, write-up of findings |
| M7 Website and console | Landing, docs, sign-in, apps and keys are live |
| M8 Generative UI | The agent answers the three questions with components; isolation tests pass |

**Risks**

| Risk | Response |
| --- | --- |
| Seen as one more masking proxy | Lead with the benchmark and erasure design |
| A missed identifier reaches the model | State recall openly; never promise complete masking |
| Legal wording overclaims | Say “helps with”, not “compliant” |
| Model garbles tokens in replies | Test restoration; flag unknown tokens |
| Public demo drains credit | Rate limits, input caps, budget alarm |
| The console delays the core product | Start it only after M6 |
| The agent shows wrong or another tenant’s data | Numbers come from tools, not the model; scope comes from the sign-in |

**Open questions**

- [ ] Who must hold the Rule 8(3) copy when Chilman runs inside a customer’s own account? (Proposed: the customer, in their archive.)
- [ ] Does the one-year copy cover the raw values, or is the masked record enough? Needs legal advice.
- [ ] Are names and addresses needed for version 1? (Proposed: no.)

Legal points here come from secondary explainers and published texts found on 29 December 2026, not from a lawyer.
