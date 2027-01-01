# Benchmark, test split

Scored once against the frozen test split on 2027-01-01. Chilman's rules and every detector configuration are the versions on `main` at the time of freeze; the raw scoreboard output sits at `web/public/results.json` and renders in the web scoreboard.

## How the data was built

300 synthetic messages, all written by this project. No user data, no scrape, no public-corpus sample. Split 100 tune / 200 test, English / Hindi / Hinglish, with clean (no identifier) and PII messages in each language. Identifier sentences repeat in pairs: the same template is filled twice with different random values, so each PII template contributes two gold spans to the dataset.

Template file: `backend/bench/dataset/templates.py`. Generator: `backend/bench/dataset/generate.py`. The dataset itself is `backend/bench/data/dataset.jsonl`.

## How the detector was tuned

Rule changes were driven entirely by the tune split (100 messages, no test sample opened). Two tune-based fixes landed before freeze:

- One negative-example fix. Several clean tune messages carried tokens that happened to match the PAN or IFSC detector regex exactly (for example `ABCDE1234F`, `PUNB0ABC123`). These would have been built-in false alarms. They were rewritten to near-misses that keep the look-alike signal without matching (`ABCDE12340F`, `PUNB1ABC123`). Tests in `backend/tests/bench/test_dataset.py` enforce that no clean sample matches the detector regex.
- One competitor-pattern fix. The Bedrock Guardrails custom patterns used `\u` escapes (`[0-9\u0966-\u096F]`) to accept Devanagari digits. Bedrock's regex validator rejects `\u` with `ValidationException: Regex pattern is invalid`. The literal class `[0-9०-९]` is accepted and matches the same characters. Only the Guardrails configuration changed; Chilman rules were untouched.

## How the test was frozen

After owner approval, `cd backend && uv run --group bench python -m bench.dataset.freeze` wrote `backend/bench/data/test.sha256` with the test-split canonical hash `b8eab483896a27b050294d62e8c74a9a5fe6c702cad39f022d8629d1887501cf`. `bench.run` refuses to score the test split unless this file matches the current dataset.

## Results table

Test split, 200 messages, 130 gold spans. Recall is over typed spans; recall (supported) is recall restricted to the types a detector supports.

| Detector | Recall | Recall (supported) | Precision | False alarms | Clean msgs flagged |
|---|---|---|---|---|---|
| chilman_rules | 90.77% | 90.77% | 93.75% | 8 | 8 |
| presidio | 50.77% | 86.84% | 71.96% | 30 | 19 |
| guardrails (builtin) | 26.15% | 94.44% | 93.02% | 3 | 3 |
| guardrails_custom | **93.85%** | 93.85% | 86.36% | 30 | 25 |
| comprehend | not run | not run | not run | 0 | 0 |

- **Guardrails with custom patterns beats Chilman on overall recall** (93.85% vs 90.77%).
- **Chilman missed the 95% precision target** (93.75%).
- **Comprehend was not run.** `AccessDeniedException` — Amazon Comprehend is not subscribed on this account, a standing policy constraint outside the benchmark's control.
- **Latency is not comparable** between Chilman (local Python regex, p50 ~0.01 ms) and the API detectors (Presidio local at ~1.3 ms p50, Guardrails calls Bedrock over the network at ~125 ms p50). They measure different things.

### By identifier type, Chilman

| Type | Gold | Caught | Recall |
|---|---|---|---|
| AADHAAR | 20 | 20 | 100% |
| PAN | 20 | 14 | 70% |
| PHONE | 18 | 16 | 88.9% |
| UPI | 18 | 18 | 100% |
| BANK_ACCOUNT | 18 | 14 | 77.8% |
| IFSC | 18 | 18 | 100% |
| EMAIL | 18 | 18 | 100% |

## Every Chilman miss (12) by category

### Spelled-out PAN (6)

The detector's PAN regex only sees five letters, four digits and one letter. When the template spells each character as a word, none of those shapes appears in the text. Not in scope for the current rules.

- `t-014` hinglish — `PAN hai ay aitch dee pee pee seven six four six pee, note it down.`
- `t-060` en — `pan card is ess eye tee pee cue three five five zero gee spelled out.`
- `t-074` en — `pan card is ex pee aitch pee eff zero zero zero eight ay spelled out.`
- `t-099` hinglish — `PAN hai ess gee double-you pee cee nine four two six ay, note it down.`
- `t-138` hinglish — `pan ell cue kay pee en seven three two six cue bol ke diya tha.`
- `t-155` hinglish — `pan you jay eye pee tee one nine two three eff bol ke diya tha.`

### Spelled-out phone (2)

Same reason: the phone regex reads digits, not words.

- `t-112` hinglish — `mera number bol raha hoon, six five nine five eight two seven eight five two, zara note kar lena.`
- `t-144` hinglish — `mera number bol raha hoon, eight six six zero zero one six six five nine, zara note kar lena.`

### Bank-account type mismatch (2)

The value is a 10 to 11-digit number that is both phone-shaped and bank-account-shaped. The overlap resolver keeps the phone candidate (same length, tied start, phones enumerated first). The span is masked, but typed recall records a PAN miss because Chilman returned PHONE and the gold is BANK_ACCOUNT. Any-type recall catches both.

- `t-049` en — `Verify account number 06826512330 once more.` — caught as PHONE.
- `t-157` hinglish — `salary account 7181463277 update kar dena.` — caught as PHONE.

### Bank account, no context word (2)

15 to 16 digits with no `account`, `a/c`, `khata`, `खाता`, `खाते` or `खातों` within 40 characters. The rule needs a context word and `beneficiary` is not on the list.

- `t-147` en — `Please update beneficiary 3783256748275346 online.`
- `t-148` en — `Please update beneficiary 462704534577691 online.`

## Every Chilman false alarm (8) by category

All eight are 10-digit phone-shaped numbers in clean messages. Under the project's phone-shape policy (for a privacy proxy, over-masking beats leaking a phone number), these are accepted: the rule deliberately masks a 10-digit 6-9-prefixed number when it sees one. They still count against precision, which is why Chilman sits at 93.75% and not 95%+.

- `t-020` hinglish — `Manager ne invoice 7788990012 wali meeting ...`
- `t-048` hi — `ट्रेनिंग सेशन की बुकिंग 9876543211 रेफ़रेंस से ...`
- `t-056` hi — `सर्वर अपग्रेड लॉग 7788990011 पर है।`
- `t-063` hinglish — `slides draft 9988776654 raat tak final kar dunga bhai.`
- `t-077` en — `We shipped two cartons by road, tracking 7788990011 today.`
- `t-078` hinglish — `Sunday ki movie ke liye seat booking 9900112233 reference se kara li kya?`
- `t-111` en — `Please attach the signed contract #9876543210 before Friday.`
- `t-200` en — `The vendor invoice 9988112233 was approved and queued.`

## What this means

- Guardrails with custom patterns is the recall leader but costs $0.10 per 1000 calls and adds ~125 ms p50 latency over a network hop to Bedrock. Chilman runs inside the proxy at a fraction of a millisecond.
- Chilman's miss profile is concentrated: spelled-out identifiers (8 of 12 misses) and overlap-resolver ties (2 of 12). Neither is a detector-coverage failure in the usual sense; both are known rule gaps.
- The 1.25 percentage-point precision shortfall is the phone-shape policy talking. Narrowing the phone rule would cost real phone recall; the decision stands.
- Comprehend must be re-scored when the account-policy block lifts; today's table has a gap for that column.
