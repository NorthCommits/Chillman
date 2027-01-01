# Benchmark, frozen test split

The dataset was frozen after owner approval and scored once on 2027-01-01. The raw scoreboard output is committed at `web/public/results.json` and renders in the web scoreboard.

## One-minute summary

- **Guardrails with custom patterns leads on recall** (93.85%), narrowly ahead of Chilman (90.77%). Presidio follows at 50.77% and built-in Guardrails at 26.15%.
- **Chilman missed the 95% precision target** (93.75%).
- **Counting any label (not just the right one), Chilman masked 120 of 130 gold spans; Guardrails custom masked 122.** 200 test messages with 130 gold spans is too small a set to separate these two on recall with confidence.
- **Chilman's miss profile is concentrated.** 8 of 12 misses are identifiers written out as spoken words (six PAN, two phone); the other 4 are bank accounts.
- **Comprehend did not run.** `AccessDeniedException` — an explicit service control policy on this AWS account denies Amazon Comprehend.
- **Latency is not comparable** across these detectors. Chilman is a local Python regex pass; Presidio is a local Python library; Guardrails makes a network call to Bedrock. `cost_per_1000_usd` for Guardrails is per 1,000 text units, not per 1,000 requests.

## Charts

![Grouped bar chart of overall recall, recall over supported types, and precision for each detector on the frozen test split. Chilman_rules 91/91/94, Presidio 51/87/72, Guardrails 26/94/93, Guardrails_custom 94/94/86, Comprehend not run.](images/benchmark/recall-precision.png)

![Heatmap of per-type recall for four detectors across seven Indian identifier types. Chilman_rules supports every type. Presidio marks UPI, BANK and IFSC as unsupported. Built-in Guardrails supports only PHONE and EMAIL. Guardrails_custom supports every type.](images/benchmark/recall-by-type.png)

![Horizontal bar chart of Chilman's twelve misses in four categories - six spelled-out PAN, two spelled-out phone, two bank account caught as phone, two bank account without a context word - and eight false alarms in one category, all phone-shaped numbers in clean messages.](images/benchmark/chilman-errors.png)

## Results table

Test split, 200 messages, 130 gold spans. `Recall (supported)` is recall restricted to the types a detector supports.

| Detector | Recall | Recall (supported) | Precision | False alarms | Clean msgs flagged |
|---|---|---|---|---|---|
| chilman_rules | 90.77% | 90.77% | 93.75% | 8 | 8 |
| presidio | 50.77% | 86.84% | 71.96% | 30 | 19 |
| guardrails (builtin) | 26.15% | 94.44% | 93.02% | 3 | 3 |
| guardrails_custom | **93.85%** | 93.85% | 86.36% | 30 | 25 |
| comprehend | not run | not run | not run | 0 | 0 |

### Chilman by identifier type

| Type | Gold | Caught | Recall |
|---|---|---|---|
| AADHAAR | 20 | 20 | 100% |
| PAN | 20 | 14 | 70% |
| PHONE | 18 | 16 | 88.9% |
| UPI | 18 | 18 | 100% |
| BANK_ACCOUNT | 18 | 14 | 77.8% |
| IFSC | 18 | 18 | 100% |
| EMAIL | 18 | 18 | 100% |

## What Chilman missed

### Spelled-out PAN (6 misses, all BANK or PAN gold written as words)

The PAN regex expects five letters, four digits, one letter. When the template writes each character out as a spoken word (`ay aitch dee pee pee seven ...`), none of those shapes is in the text. Not in scope for the current rules. All six are PAN golds.

### Spelled-out phone (2 misses)

Same reason: the phone regex reads digits, not words (`six five nine five ...`). Both are PHONE golds.

### Bank account caught as phone (2 misses, counted against BANK_ACCOUNT recall)

The value is a 10 to 11-digit number that both the phone rule and the bank-account rule match. With the bank context word present, both candidates are emitted. The overlap resolver keeps the phone candidate (tied length and start, phones enumerated first). The span is masked, but typed recall records a **BANK_ACCOUNT miss** because Chilman returned PHONE and the gold is BANK_ACCOUNT. Any-type recall catches both.

### Bank account, no context word (2 misses)

15 to 16-digit numbers with no `account`, `a/c`, `khata`, `खाता`, `खाते` or `खातों` within 40 characters. The rule needs a context word and `beneficiary` is not on the list. Both are BANK_ACCOUNT golds.

### Chilman false alarms (8)

All 8 false alarms are 10-digit phone-shaped numbers in clean messages (`invoice 9988112233`, `tracking 7788990011`, `contract #9876543210`). The project's written policy is to over-mask: for a privacy proxy, masking a phone-shaped invoice number is safer than leaking a real phone number. These still cost precision, which is why Chilman sits at 93.75% and not 95%+.

<details>
<summary>Full list of Chilman misses and false alarms with sample ids and text</summary>

**Misses**

| Sample | Lang | Gold | Text |
|---|---|---|---|
| `t-014` | hinglish | PAN | `PAN hai ay aitch dee pee pee seven six four six pee, note it down.` |
| `t-049` | en | BANK_ACCOUNT | `Verify account number 06826512330 once more.` (caught as PHONE) |
| `t-060` | en | PAN | `pan card is ess eye tee pee cue three five five zero gee spelled out.` |
| `t-074` | en | PAN | `pan card is ex pee aitch pee eff zero zero zero eight ay spelled out.` |
| `t-099` | hinglish | PAN | `PAN hai ess gee double-you pee cee nine four two six ay, note it down.` |
| `t-112` | hinglish | PHONE | `mera number bol raha hoon, six five nine five eight two seven eight five two, zara note kar lena.` |
| `t-138` | hinglish | PAN | `pan ell cue kay pee en seven three two six cue bol ke diya tha.` |
| `t-144` | hinglish | PHONE | `mera number bol raha hoon, eight six six zero zero one six six five nine, zara note kar lena.` |
| `t-147` | en | BANK_ACCOUNT | `Please update beneficiary 3783256748275346 online.` |
| `t-148` | en | BANK_ACCOUNT | `Please update beneficiary 462704534577691 online.` |
| `t-155` | hinglish | PAN | `pan you jay eye pee tee one nine two three eff bol ke diya tha.` |
| `t-157` | hinglish | BANK_ACCOUNT | `salary account 7181463277 update kar dena.` (caught as PHONE) |

**False alarms**

| Sample | Lang | Flagged as | Text |
|---|---|---|---|
| `t-020` | hinglish | PHONE | `Manager ne invoice 7788990012 wali meeting agle din ke liye postpone kar di.` |
| `t-048` | hi | PHONE | `ट्रेनिंग सेशन की बुकिंग 9876543211 रेफ़रेंस से अगले हफ़्ते होगी।` |
| `t-056` | hi | PHONE | `सर्वर अपग्रेड लॉग 7788990011 पर है।` |
| `t-063` | hinglish | PHONE | `slides draft 9988776654 raat tak final kar dunga bhai.` |
| `t-077` | en | PHONE | `We shipped two cartons by road, tracking 7788990011 today.` |
| `t-078` | hinglish | PHONE | `Sunday ki movie ke liye seat booking 9900112233 reference se kara li kya?` |
| `t-111` | en | PHONE | `Please attach the signed contract #9876543210 before Friday.` |
| `t-200` | en | PHONE | `The vendor invoice 9988112233 was approved and queued.` |

</details>

## How the test was run

### Dataset

300 synthetic messages, written entirely by this project. No user data, no scrape, no public-corpus sample. Split 100 tune / 200 test, across English, Hindi and Hinglish. Each language has clean (no identifier) and PII messages. **Identifier sentences repeat in pairs:** each PII template is filled twice with different random values, contributing two gold spans per template.

**Spelled-out identifiers (the `numberwords` variant) appear only in the test split.** The tune split has none, so the tune-based rule changes below were not informed by those examples.

Template file: `backend/bench/dataset/templates.py`. Generator: `backend/bench/dataset/generate.py`. Committed data: `backend/bench/data/dataset.jsonl`.

### Pre-freeze changes

Three independent groups of changes landed before the freeze. Each changes a different thing.

**1. Chilman rule changes, tune-only.** Made from tune-split results, no test message read. Chilman's detection rules changed in these ways:

- Bank context words accept the inflected Hindi forms `खाते` and `खातों` in addition to `खाता` (commits `7028c20`).
- UPI handles after `@` must start with a letter (`cost@2026Q4` no longer matches), while emails with digit-led domains (`ravi@163.com`, `accounts@3m.com`) are still detected as email (commits `7028c20`, `f2ba01d`).
- 12 identical digits are not treated as Aadhaar unless an Aadhaar word (`aadhaar` / `आधार`) is nearby (commit `7028c20`).

**2. Dataset changes, affect both tune and test.** Made before the rule-tuning pass to remove built-in traps in clean samples. Since the dataset changes touched templates that draw values into both splits, they changed test samples too (commit `5c6ffce`):

- Clean (negative) messages whose tokens happened to match the PAN or IFSC detector regex exactly (for example `ABCDE1234F`, `PUNB0ABC123`) were rewritten as near-misses that keep the look-alike signal without matching (`ABCDE12340F`, `PUNB1ABC123`). Tests in `backend/tests/bench/test_dataset.py` enforce this.
- Every generated PAN now carries `P` as its fourth letter, the standard convention for an individual taxpayer.
- Sixteen sentences were rewritten for natural English, Hindi or Hinglish after a first review pass flagged awkward phrasing.

**3. Guardrails custom-pattern changes.** Made to the competitor setup, not Chilman (commits `6604138`, `9439e8d`):

- Custom patterns now accept Devanagari digits everywhere digits are matched, and accept space or hyphen separators in Aadhaar. The `aadhaar` and `aadhaar_spaced` entries are merged into one.
- The patterns use the literal character class `[0-9०-९]`. An earlier attempt used the `\u0966-\u096F` escape form; Bedrock's regex validator rejects `\u` escapes with `ValidationException: Regex pattern is invalid`. Literal Devanagari characters are accepted.

### Label review and freeze

Before the freeze, the project owner and an AI assistant read through every test message during label review, checked the gold spans against the text and flagged edits. That review pass is why the spelled-out-identifier templates and several rewrites exist in test form.

After owner approval, `cd backend && uv run --group bench python -m bench.dataset.freeze` wrote `backend/bench/data/test.sha256` with the test-split canonical hash `b8eab483896a27b050294d62e8c74a9a5fe6c702cad39f022d8629d1887501cf`. `bench.run` refuses to score the test split unless this file matches the current dataset.

## Limitations

- **Small set.** 200 test messages with 130 gold spans, of which 8 are spelled-out identifiers. Chilman and Guardrails custom sit two gold spans apart on any-type recall (120 and 122 of 130); that is well inside noise.
- **Dataset is synthetic and this project authored it.** Templates, values, clean text and the label-review pass all come from inside the project. A detector that happens to match the project's conventions benefits; one that is tuned for different phrasing is penalised. The data is not a stand-in for real user prompts.
- **Comprehend has no number.** Account-level service control policy denies Amazon Comprehend on this account; there is nothing to compare against until that lifts.
- **Latency is not comparable.** Chilman is an in-process Python regex (~0.01 ms p50), Presidio a local Python library (~1.3 ms p50) and Guardrails a Bedrock network round trip (~125 ms p50). They measure different systems. Cost for Guardrails is charged per 1,000 text units.
- **Precision shortfall by design.** Chilman's 93.75% precision is the phone-shape policy talking: every 10-digit 6-9-prefixed number is masked even when it clearly reads as an invoice or tracking number. Narrowing the phone rule would cost real phone recall; the trade is deliberate.

Charts use the shipped `diagram-design` default style skin; ask if you want a project-specific palette applied.
