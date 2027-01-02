# Chilman frontend design

This document is the source of truth for rebuilding `frontend/`. The brief is `docs/frontend-design-brief.md`. The chosen direction is Ledger with a dark-band element borrowed from Screen.

Every number on the site is drawn from `frontend/public/results.json` and, where the scoreboard needs per-message detail, from `frontend/public/misses.json` (§7 task 11). The public site calls only `backend/app/api/playground.py`, which masks the identifiers it detects before calling the model. Identifiers it misses reach the model unmasked; the site says so in the inside-field notice above the input, at step 4 of the scroll sequence, and in "Where it fails".

---

## 1. Audience, goal, voice

**Audience.** One visitor at a time, watching for two minutes. Often a senior engineer or a product or compliance lead who might want Chilman built for their company.

**What they leave with, in this order.** (1) Exactly what it does. (2) Trust in it near customer data, because the site says where it fails. (3) A sense that it could fit their stack.

**Voice.** Calm, exact, quietly Indian, made by people who know the problem. Ordinary sentences. No marketing adjectives. No "bank-grade", no "never leaks", no "comprehensive", no "robust". When a number exists, write it; when it does not, do not pad.

Absent from the site: purple and blue gradient glows, glassmorphism, bento grids of icon cards, emoji as icons, eyebrow labels above headings, padlock and shield clip art, stock photos, flag colours or monument imagery, fake logos, testimonials, customer counts.

---

## 2. Tokens

CSS custom properties, light theme first. All of these live in one file, `frontend/src/styles/tokens.css`, imported by `frontend/src/main.tsx`.

### 2.1 Colour

```css
:root {
  /* Paper and ink. Ink and greys tint toward paper's warm hue so the ramp
     has a family, not a grey wash. Ratios computed against paper. */
  --c-paper:        #FAF8F3;
  --c-paper-2:      #F1ECDD;   /* input chrome, table head */
  --c-paper-3:      #FBF7E8;   /* inside-field notice */
  --c-ink:          #141010;   /* primary text · 17.8:1 on paper */
  --c-ink-2:        #524942;   /* secondary · 8.3:1 */
  --c-ink-3:        #746A62;   /* tertiary, margin notes · 5.0:1 */
  --c-rule:         #D4CCB9;   /* hairline rules */

  /* Accents */
  --c-stamp:        #9C1F1A;   /* link, current step, scoreboard emphasis · 7.5:1 */
  --c-stamp-wash:   #FBEEEC;   /* notice background */
  --c-highlight:    #FFF3B0;   /* identifier-highlight (warm yellow) */

  /* Dark band (the one dark element, used only in hero + scroll step 3) */
  --c-band:         #0F1418;
  --c-band-ink:     #ECE6D8;
  --c-band-muted:   #BDB5A6;
  --c-band-dim:     #8A8176;
  --c-slat:         #F4E3B8;   /* warm slat light · 14.8:1 on band */

  /* State. Semantic colours read apart: error sits a step deeper than the
     stamp; warning and success stay ink so hue carries meaning only at the
     two reds. */
  --c-focus:        #9C1F1A;
  --c-error:        #7A1510;   /* deeper than stamp · 10.2:1 */
  --c-warning:      #141010;   /* ink; the warning reads by icon + copy */
  --c-success:      #141010;   /* success is quiet ink, not green */
}
```

Every ratio above was computed against paper with the WCAG 2.2 AA formula. The stamp red is one chosen mark, not a palette.

**Hallmark audit note.** Gate 65 (the named look — cream + high-contrast serif + terracotta) fires on the default read, and is waived here on the record: the brief §11 pins warm paper for the Screen direction, Ledger inherits that category tone as the chosen combination, and the accent is a single deep red rather than a palette that leans on the motif. Gate 74 (stock swatch) passes — no framework default palette.

**Dark theme.** Not worth it. The palette already carries a dark element where it earns its place (the band). A second inversion of the rest of the page would add 30 colour decisions and two sets of contrast tests for a UI that runs for 90 seconds. Revisit only if `/scoreboard` grows into a persistent dashboard.

### 2.2 Type

```css
:root {
  --f-display: 'Fraunces', Georgia, serif;
  --f-body:    'Fraunces', Georgia, serif;
  --f-deva:    'Noto Serif Devanagari', 'Fraunces', Georgia, serif;
  --f-mono:    'IBM Plex Mono', ui-monospace, SFMono-Regular, monospace;

  /* Fluid type scale, 1.25 ratio, clamp(min, fluid, max).
     Mobile baseline 390, desktop 1440. Body target 16–18 px, measure 60–75ch. */
  --t-xxl:     clamp(2.25rem, 1.10rem + 4.90vw, 4.00rem);  /* 36 → 64  · H1 */
  --t-xl:      clamp(1.75rem, 1.05rem + 3.00vw, 2.50rem);  /* 28 → 40  · H2 */
  --t-lg:      clamp(1.25rem, 0.95rem + 1.30vw, 1.50rem);  /* 20 → 24  · H3 / lead */
  --t-md:      clamp(1.00rem, 0.95rem + 0.20vw, 1.125rem); /* 16 → 18  · body */
  --t-sm:      0.9375rem;                                  /* 15       · small body, tables */
  --t-xs:      0.875rem;                                   /* 14       · labels, margin notes */

  /* Line heights */
  --lh-display: 1.00;
  --lh-title:   1.10;
  --lh-body:    1.55;
  --lh-hindi:   1.75;
  --lh-mono:    1.45;
}
```

| Role | Family | Weight | Desktop 1440 | Mobile 390 | Usage |
|---|---|---|---|---|---|
| H1 | Fraunces | 400 · opsz 96 | 62 px | 36 px | Hero, section opener |
| H2 | Fraunces | 500 · opsz 72 | 36 px | 28 px | Evidence, scroll caption |
| H3 | Fraunces | 500 · opsz 48 | 22 px | 20 px | Card title, step heading |
| Lead | Fraunces | 400 · opsz 32 | 18 px | 16 px | Hero line, section intro |
| Body | Fraunces | 400 · opsz 12 | 17 px | 16 px | Paragraphs |
| Small | Fraunces | 400 · opsz 12 | 15 px | 15 px | Table cells, notes |
| Label | Fraunces | 500 | 14 px | 14 px | Sentence case, untracked. Field chrome, table heads, byline-like timestamps, margin notes |
| Identifier / Token | IBM Plex Mono | 500 | 15 px (tnum) | 15 px (tnum) | Raw identifier, `<TOKEN_N>` |
| Devanagari | Noto Serif Devanagari | 400 / 500 · wdth 100 | at body weight | at body weight | Hindi paragraphs |

**14 px is the floor.** No marginal type is smaller than this.

**No tracked-caps labels.** The 14 px Fraunces label is sentence case, untracked. Nav and step-tick labels keep the same face. The wordmark is the only lockup that sets capitals, and it does not track. This answers Hallmark gates 54 and 67 and the unslop label pass.

### 2.3 Spacing

4-px grid. One variable per step.

```css
:root {
  --s-1: 4px;
  --s-2: 8px;
  --s-3: 12px;
  --s-4: 16px;
  --s-5: 22px;
  --s-6: 32px;
  --s-7: 44px;
  --s-8: 64px;
  --s-9: 88px;

  --gutter-margin:   190px;   /* desktop left gutter for margin notes */
  --measure:         820px;   /* body reading measure, ≈ 65ch at 17 px Fraunces */
  --column-max:      1120px;  /* main column content width */
  --page-pad-x:      clamp(16px, 2vw, 80px);
  --s-section-gap:   clamp(64px, 6vw, 120px);  /* vertical gap between sections */
}
```

### 2.4 Radius and elevation

The design is flat by choice. Ledger paper is flat paper; elevation is a rule, not a shadow.

```css
:root {
  --r-0: 0;
  --r-1: 2px;     /* buttons, token chips, inline monospace pills */
  --r-2: 0;       /* fields are rectangles, not rounded */

  --border-thin: 1px solid var(--c-rule);
  --border-ink:  1px solid var(--c-ink);
  --border-2:    2px solid var(--c-ink);      /* evidence section opener */
  --border-red:  2px solid var(--c-stamp);    /* winner-column rule */

  /* No shadows. The page uses colour and rule weight for separation. */
}
```

### 2.5 Motion

```css
:root {
  --dur-fast:    120ms;
  --dur-micro:   180ms;
  --dur-step:    280ms;
  --dur-sign:    900ms;     /* signature slats pass */

  --ease-out:    cubic-bezier(0.16, 1, 0.30, 1);
  --ease-inout:  cubic-bezier(0.65, 0.05, 0.36, 1);
  --ease-linear: linear;
}

@media (prefers-reduced-motion: reduce) {
  :root {
    --dur-fast:  1ms;
    --dur-micro: 1ms;
    --dur-step:  1ms;
    --dur-sign:  1ms;
  }
}
```

---

## 3. Components and their states

Every component lives under `frontend/src/components/`. The Playground and Scoreboard pages compose them. States listed here are the acceptance set for tests.

### 3.1 `NavBar`

Wordmark + three inline links (Playground, Scoreboard, GitHub) + one hairline rule below. No primary action in the nav — Chilman's primary action is RUN inside the playground, where the product lives. Shape stamped so Hallmark gate 42 reads as a chosen answer, not a default.

States: default, current-route underline, keyboard-focus ring (2-px stamp outline inset).

### 3.2 `PageHeader`

H1 + lead line. Used as the hero opener and at `/scoreboard` top.

States: default. Mobile stacks as H1 → lead on two lines.

### 3.3 `Field` (the input block — FIELD 01)

Composite: `FieldHeader` (label + char count) · `InsideFieldNotice` (the made-up-data paragraph) · `TextArea` · `DetectionFooter` (detected count + offsets + run button).

States:

| State | Behavior |
|---|---|
| Empty | Placeholder in `--c-ink-3`. Notice visible. `DetectionFooter` reads "Nothing to detect yet" and the Run button is disabled. |
| Typing | Char count counts code points, not UTF-16 units. `DetectionFooter` remains "0 detected" until Run (detection runs server-side). |
| At the cap | 1000 of 1000, over-limit turns the char count `--c-stamp`. Input stops accepting keystrokes, paste is truncated. |
| Focus | 2-px stamp outline, inset by 2 px. |
| Prefilled | Ships with the fake English/Hindi/Hinglish examples one click away. |
| Loading (Run pressed) | Button disabled; caption switches to "Masking…". Notice stays. |
| Success | `DetectionFooter` rewrites to a detection line listing the count, then each type with its offset, each on its own column. Drives from the response's `detections` array. Identifier highlights appear inline in the textarea via a read-only overlay; textarea remains editable for a new run. |
| No identifiers found | With the model asked: `DetectionFooter` reads "0 detected. The message was passed to the model unchanged." and the restored reply (or the model error banner) renders below. Without the model: `DetectionFooter` reads "0 detected." with nothing else below. |
| Model off (model not asked) | Reply area shows the masked text card alone. No "Model is off" note: the choice was the visitor's, so naming it adds nothing. Button re-enables. |
| Model error (with masked text) | Reply area shows the masked text card and a single-line error banner above it. `backend/app/api/playground.py` returns one of two reasons: `model_timeout` ("The model took too long to reply.") or `model_error` ("The model could not reply."). No other class is surfaced. |
| Rate limited (429) | Banner: "Too many runs in a short time. Wait a moment, then try again." Run is disabled for 30 seconds, measured client-side, since the API does not return a retry hint. Editing the text during the cooldown keeps the cooldown running. |
| Request failed | Banner: "The request did not reach the server. Check the network and try again." Input content preserved. |
| Network offline | Banner: "You are offline. Check the connection and try again." |
| Identifiers tokenised | Each detection has a `TokenChip` under the field showing the start–end, the raw value (sliced from the submitted text so it survives edits made after Run), and the token. |
| Edit after run | Typing in the textarea, clicking a prefilled example or toggling "Ask the model" clears the result surface back to idle so the visitor doesn't read a reply written against an older input. The 429 cooldown and the loading state are left alone. |
| Default for "Ask the model" | The checkbox ships ticked: the product is the masking, and the reply is what shows it worked end to end. |

### 3.4 `IdentifierHighlight`

Inline `<mark>` used both inside the textarea overlay and inside the dark-band storyboard / live line.

Light context: background `--c-highlight`, text `--c-ink`, 2-px horizontal padding, no radius.
Dark context: background `--c-band`, text `--c-band-ink`, 6-px horizontal padding, 10-px top and 8-px bottom padding so the two slat strips fit inside the box above and below the glyphs.

States: default, active (hovering or focusing the matching `TokenChip` paints this mark in `--c-slat`; the mark itself has no pointer target, since it sits under the textarea), passing (the top and bottom strips fade in inside the box — see §5; nothing overlaps the glyphs or leaves the box), masked (background switches to `--c-slat`, text to `--c-band`, content replaced by the token).

### 3.5 `TokenChip`

Ledger row beneath the field. Monospace. One chip per detection.

States: default, hover (brings up the identifier's character range in the field by painting its overlay), focus (keyboard-visible), masked (the raw value is replaced by the token once the run completes), copy-button-focus (a small "copy token" control to the right).

### 3.6 `DarkBand`

The one dark element on the page. Used only in the hero and in scroll step 3.

States (hero, live line): `before` (raw identifiers highlighted), `passing` (two warm strips fade in inside each identifier's dark well — one along the top edge, one along the bottom — above and below the glyphs; never across a character, never outside the box), `after` (tokens in place of identifiers), `hold` (the final state after the animation completes). Each identifier slot reserves the width of its widest variant, so the line does not reflow or jump between states even though tokens and raw values differ in character count.

Trigger: an IntersectionObserver is attached to the live line itself, at `threshold: 1`, so nothing animates until the whole line has scrolled inside the viewport — partial visibility of the band does not count. Before the observer fires the line rests in `before` (raw identifiers highlighted), so the reader never sees tokens first and then a jump back to raw. A small **Replay** text button in the band's header restarts the run.

Reduced motion: the line is painted in `after` from page load, no strips animate, and the Replay button is not rendered. The three captioned storyboard frames below (`before`, `passing`, `after`) remain, so the reader still sees the transformation side by side.

Below the live line, three captioned frames — `StoryboardFrame` — show the states side by side (on mobile, stacked), whether or not motion is allowed.

### 3.7 `StepTick`

The top rail of the scroll sequence: five Fraunces labels at 14 px (`01 Typed`, `02 Detected`, `03 Masked`, `04 Sent`, `05 Restored`), sentence case, untracked. Each label sits in its own cell separated from the next by a thin hairline rule, with the step number in IBM Plex Mono at the same size and the label in Fraunces.

States: default, current (the label flips to `--c-stamp` and weight 500), past (unchanged), keyboard-focusable anchor links for direct jumps.

### 3.8 `ScrollSequence`

One long block below the hero and the DarkBand. Each step is a `<section id="step-0N">` and all five are rendered on page load — normal page scrolling only, no scroll hijacking or snapping. The shared sticky `StepTick` sits across the top; clicking or keyboard-activating one of its anchor links jumps to the matching step.

An IntersectionObserver (`rootMargin: -45% 0 -45% 0`) watches each step's section and updates `data-step-current` on the `StepTick` as the reader crosses each one's middle band.

Step 3 reuses DarkBand's `LiveLine` component and the shared `useSignaturePhases` hook — its animation fires the first time the live line itself is fully visible (observer threshold 1). The three captioned storyboard frames live inside DarkBand, above the scroll sequence, and are not repeated in step 3.

Every step's copy is true to the backend: our server receives the raw text, keeps the token mapping in memory only, sends only the masked text to a model in the United States, sends any identifier its detectors miss as typed, and restores the real values from the mapping on the reply. Each sample sentence is labelled as a made-up example so nothing reads as the reader's own data.

Reduced motion: no observer runs, every step paints as a static state from page load, the `StepTick` stays sticky, and step 3's live line holds on `after`.

### 3.9 `TypesGallery`

Seven cards, one per identifier type (PAN, Aadhaar, phone, email, UPI, IFSC, bank account). Each card shows a fake example in English, Hindi and Hinglish, the detection rule's short name (from `backend/app/detect/rules.py`), and an offset example.

States: default, keyboard focus (the card gains a 2-px stamp outline), and a compact print variant for screenshots.

### 3.10 `EvidenceTable`

Six columns: detector · recall · recall on supported types · precision · false alarms · clean flagged. Values read from `frontend/public/results.json`. One row per detector; `comprehend` renders as a single cell across the numeric columns with `— not run · AccessDeniedException`.

States: default, sort (no — the order is fixed so numbers are comparable), print.

Below the table, two paragraphs: one on precision (120 of 128 flagged items were real, 93.8 %, below the 95 % target), one on clean passthrough (62 of 70 clean messages left alone). They stay separate; they do not merge.

### 3.11 `WhereItFails`

Confident section, not small print. Two claims:

- Names and addresses are not masked. Write it as a limit we chose.
- Identifiers spelled out in words (e.g. "my pan is ay bee see dee ee one two three four eff") are missed.

H2 + two short paragraphs. No icons. Links to the scoreboard miss list.

### 3.12 `FitToYourStack`

Three lines. The model is a setting (`CHILMAN_MODEL_PROVIDER`). The deployment today is AWS, via CDK in `infra/`. No claim of Azure or any other platform.

### 3.13 `Footer`

One link: the GitHub repository. Build SHA below, small, mono. No social icons, no sitemap.

### 3.14 Scoreboard pieces

- `SummaryTile`: four of them — frozen-set SHA, sample count, our recall, our precision. Mono.
- `ScoreboardTable`: per-detector recall and precision.
- `RecallByType`: bar row per type, one detector at a time, a simple radio above to switch detector. No chart library.
- `MissesList`: the chilman_rules misses with masked preview, gold labels, what Chilman returned. Reads `frontend/public/misses.json` (§7 task 11). `FalseAlarmsList` sits beside it on the same data file.
- `MethodAndLimits`: three paragraphs — how the set was built, what is not in it, why `comprehend` is not run.

### 3.15 Common controls

- `RunButton`: ink-filled button, 15-px Fraunces 500 label set sentence case, radius `--r-1`. Minimum height 44 px; vertical padding 12 px. Disabled is 40 % opacity ink. Label: `Run`.
- `Notice`: deep-red-outline card (`--c-stamp` border, `--c-stamp-wash` background, `--c-ink` text).
- `InlineLink`: stamp red, underlined with a 1-px rule that sits on the font baseline.
- `CopyButton`: a 14-px Fraunces 500 button that reads `Copy token`, announces "Copied" via the live region on success.

---

## 4. Layout — section by section, both routes, three widths

Every width honours the measure. 1440 runs with the 190-px left gutter; 768 collapses the gutter into a 32-px rule; 390 drops the gutter and keeps margin notes inline as italic ink-3 lines.

### 4.1 `/` — section by section

**Section rhythm on `/`.** One repeated seam — a 2-px ink rule above each major section, separated by `--s-section-gap`. The rule reads as the page's heartbeat, not decoration; varying it would pull attention. This keeps the Hallmark gate-9 reflex open, answered on the record: the owner prefers the repeated rule.

#### Hero

**1440.** Nav (height 56). H1 at 62 px, 820 px wide. Lead line, 17 px. Field, full column width (max 1100 px). Dark band, same width, 26 px gap above. Replaced-values ledger below the band.

**768.** Nav stacks to one row; "GitHub" keeps its place, "Scoreboard" drops to the right. H1 at 48 px. Field is 720 px wide, margins 32 px. Dark band matches.

**390.** Nav is the wordmark on the left and only the two in-app links, `Playground` and `Scoreboard`, on the right (sentence case, Fraunces 500). `GitHub` shows at wider widths; it is already in the footer, so it is not duplicated here and there is no Menu panel. H1 at 36 px, measure 340 px. Field becomes 350 px. Notice sits above the field. Dark band stacks the three states vertically; each state keeps the same composition, just compressed. Reply card follows the band.

**Copy.**

- H1: *A screen between your customers' data and the model*
- Lead: *Detected identifiers in English, Hindi and Hinglish become tokens before the model sees them. The reply comes back with the real values restored.*
- Inside-field notice: *Made-up data only. Our server receives the raw text, masks the detected identifiers and keeps the token mapping; only the masked text reaches a model in the United States. Identifiers it misses are sent as typed. Names and addresses are not masked.*
- Run-button state after success: nothing extra. The API returns no latency, so there is no "Ran in" chip.

#### Scroll sequence — "One message, followed"

Five steps, one message, one shared sentence. The sentence reads left-to-right, step by step: *typed → detected → masked → sent → restored.*

Step 3 — "Masked." — brings back the dark band. The rest is light Ledger: H2, step caption, three lines of prose, one inline `TokenChip` row.

**Copy, step by step.**

| Step | H2 | Caption |
|---|---|---|
| 01 | Typed | The visitor wrote the sentence. No detection has run yet. |
| 02 | Detected | Our rules find two identifiers. See the character offsets under the field. |
| 03 | Masked | Our server holds the mapping. At step 4 the masked sentence leaves the server; at step 5 the mapping restores the reply. |
| 04 | Sent | The masked text leaves the server for the model in the United States. The raw values of the identifiers we detected stay on our server; any identifier we missed travels with the text. |
| 05 | Restored | The model's reply arrives with tokens; the server puts the real values back, and the visitor reads the answer. |

#### What it recognises

Seven cards. 1440: three columns, ragged bottom accepted. 768: two columns. 390: one column.

Each card carries: the identifier name, a rule descriptor, one example per language, and the offsets.

Example for PAN:
- Rule: `PAN: 5 letters, 4 digits, 1 letter, required word boundaries on both sides.`
- English: *My PAN is* `ABCDE1234F`*.*
- Hindi: *मेरा पैन* `ABCDE1234F` *है.*
- Hinglish: *Mera pan* `ABCDE1234F` *hai.*

#### Evidence

H2 + lead + `EvidenceTable` + two paragraphs (precision, clean passthrough) + inline link to `/scoreboard`.

Lead copy: *200 messages, frozen 2027-01-01, SHA b8eab48…. 130 contain at least one identifier; 70 contain none. Every number below reads from* `frontend/public/results.json`*.*

#### Where it fails

H2: *Where it fails*
Body, two paragraphs, measured misses first.

1. *On the 200-message test set we missed 12 of 130 identifiers: 6 of 20 PANs, 4 of 18 bank accounts and 2 of 18 phone numbers. Eight were spelled out in words, which our pattern rules do not read. The other four were bank account numbers.*
2. *Names and addresses are not masked. That is a scope choice for this version and is named here so you can plan around it.*

#### Fitting it to your stack

H2: *Fit to your stack*
Three sentences, no list:

*The model is a setting (`CHILMAN_MODEL_PROVIDER`): OpenAI-compatible endpoints or Amazon Bedrock. The deployment today is AWS, via CDK in `infra/`. We do not claim support for Azure or any other platform.*

#### Footer

One line: the repository link in mono. Build SHA beneath, 14 px ink-3.

### 4.2 `/scoreboard` — section by section

#### Summary

Four stat tiles across at 1440, two-by-two at 768, stacked at 390.

- Frozen SHA.
- Sample count: 200 messages (130 + 70).
- Our recall: 90.8 %.
- Our precision: 93.8 %.

Below the tiles: one sentence linking back to the method section.

#### Recall and precision per detector

The same `EvidenceTable` that appears on `/`, plus a small CSV download link (`results.json` raw-bytes link). No sorting; fixed order.

#### Recall by type

Seven rows, one per identifier type. Each row: type name, a simple bar (CSS bar, no chart library) from 0 to 1 against `recall`, the numeric value at the right. A radio above switches detector; the default is `chilman_rules`.

#### Misses and false alarms

Two columns at 1440, stacked elsewhere. `MissesList` on the left (every chilman_rules miss on the frozen set, with the gold label and what our rules returned; identifier values masked in the UI). `FalseAlarmsList` on the right (the clean messages chilman_rules flagged, with the span it flagged). Both read `frontend/public/misses.json` (§7 task 11).

#### Method and limits

Two paragraphs:

1. *The frozen set is 300 synthetic messages built by this project; 200 are scored here. The split and labels live in* `backend/bench/`.
2. *Amazon Comprehend: not run. A service control policy on our AWS account blocks it.*

---

## 5. Motion specification

Three motions, not more.

### 5.1 Signature — slats pass

**What.** A single inline line in the hero's dark band cycles `before → passing → after → hold`. Each identifier span has `background: var(--c-band)` (a dark well). In `passing`, two horizontal strips fade in inside the well — one along the top edge, one along the bottom — each carrying a `repeating-linear-gradient(90deg, var(--c-slat) 0 3px, transparent 3px 7px)` of warm light. The strips sit strictly inside the identifier's box, above and below the glyphs. Nothing crosses a character; nothing leaves the box. Opacity ramps in 0 → 1 → 0 across the state.

**Trigger.** IntersectionObserver attached to the live line itself, at `threshold: 1` — the run starts only when the whole line has scrolled inside the viewport, so partial visibility of the dark band does not fire it. Before the observer fires the line rests in `before` (raw identifiers highlighted), so the reader never sees tokens first and then jumps back to raw. A small **Replay** text button in the band's header (Fraunces italic, sentence case) re-runs the cycle on demand. The driver is a single `useSignaturePhases` hook reused across the hero and scroll step 3.

**No reflow.** Each identifier in the live line is an inline-grid cell that reserves the width of its widest variant (raw vs. token). The three variants are stacked in the same cell and cross-fade via `opacity`; the line's width and line breaks do not change between states.

**Duration / easing.** `before` 900 ms, `passing` 1000 ms, `after` 600 ms, then `hold` — 2500 ms total, with `--ease-out`.

**Reduced motion.** The live line is painted in `after` from page load, no strips animate, and the Replay button is not rendered. The three captioned storyboard frames (`before`, `passing`, `after`) remain below, so the reader still sees the transformation side by side.

### 5.2 Microinteractions

| Interaction | Duration | Easing | Notes |
|---|---|---|---|
| Field focus | `--dur-micro` | `--ease-out` | Outline fade, no size change |
| Run button press | `--dur-fast` | `--ease-out` | 4-px inward ink shift, no shadow |
| Token chip hover / focus | `--dur-micro` | `--ease-out` | Highlights the matching range in the field |
| Copy button → copied | `--dur-step` | `--ease-out` | Label swap via a `<span aria-live="polite">` |
| Scoreboard radio switch | `--dur-step` | `--ease-inout` | Bars redraw width from their previous value |

Reduced motion: every duration collapses to 1 ms. The final-state paint is the same.

### 5.3 Scroll sequence

CSS scroll-driven animation is the primary engine (`animation-timeline: view()`). Where the browser lacks support (older Safari), an IntersectionObserver swaps `data-step-current` on `StepTick` and on the shared sentence. No scroll hijacking; the reader can jump. Jumping via the `StepTick` anchor links is legal and runs the same observer path.

Reduced motion: no observer; every step is painted as a static state from page load. The sticky `StepTick` remains sticky; the message between states uses a hard cut, not a transition.

---

## 6. Dependencies, font licences, references used

### 6.1 New runtime dependencies

None. The existing dependencies suffice. The design uses CSS custom properties, CSS scroll-driven animation with an IntersectionObserver fallback, and a read-only overlay over the `<textarea>` for identifier highlighting. No chart library — `RecallByType` bars are divs.

Known things we deliberately did not add:

- No chart library. The bars are 10 lines of CSS.
- No animation library. The one motion is a CSS keyframe plus a gradient underlay.
- No icon set. No icons. Rule-and-ink separation instead.
- No toast library. The success and copy confirmations sit in an `aria-live="polite"` element.

### 6.2 Fonts (Fontpool-verified)

All three are self-hosted `woff2` in `frontend/public/fonts/`. None ship from a CDN.

| Family | Role | Licence | Notes |
|---|---|---|---|
| Fraunces | Display + body (Latin) | OFL-1.1 | Undercase Type. Variable: `opsz 9–144 · wght 100–900 · SOFT · WONK`. Served as one variable file per style (normal + italic), ~180 KB each |
| Noto Serif Devanagari | Body (Devanagari) | OFL-1.1 | Google. Variable: `wght 100–900 · wdth 62.5–100`. ~200 KB |
| IBM Plex Mono | Identifiers, tokens, labels, footer SHA | OFL-1.1 | IBM. Two static weights, 400 and 500. ~80 KB together |

Total font budget: ~460 KB. `font-display: swap`. Preload the variable Fraunces and the IBM Plex Mono 500.

### 6.3 References used

Reference-only, per the brief's §10 constraints.

- **21st MCP** — reviewed input, token-highlight, scroll-sequence and audit-table patterns. Nothing installed. Structural takeaways: an inside-field notice keeps disclosure under the reader's eye; token chips below the field are easier to scan than over it; a five-step rail with a shared sentence reads better than five separate cards.
- **Fontpool MCP** — searched the catalog under `serif` and `editorial`, compared Fraunces + Tiro Devanagari Hindi (single weight only) against Fraunces + Noto Serif Devanagari (full weight range). Chose the latter. No `install_font` call ran against `frontend/`.
- **taste-skill (`design-taste-frontend`)** — art-directed the Ledger + dark-band combination.
- **hallmark** — custom mode, then audit pass on the Ledger combination. Findings fixed below in §8.
- **unslop** — critique pass on this file. Findings fixed below in §8.

---

## 7. Build plan

Twelve small tasks, each testable, each keeping `cd frontend && npm test` green.

Tests split by engine. **jsdom** (current Vitest setup) handles props, state transitions, code-point arithmetic, event handlers, reduced-motion `matchMedia`, and file-content assertions against `results.json` / `misses.json`. **A real browser** — Playwright, added as a dev dependency in task 2 — handles anything that depends on real layout: rendered widths, computed font family, visible overflow, scroll-driven animation, and visual snapshots.

1. **Tokens and document basics.** Add `frontend/src/styles/tokens.css` with §2. Import it from `main.tsx`. Set `<html lang="en">`, `<title>Chilman — A screen between your customers' data and the model</title>` and a meta description in `frontend/index.html`. Test (jsdom): every custom property parses; snapshot of the raw tokens file; `document.documentElement.lang === 'en'`; `document.title` matches; meta description present.
2. **Font loading, real-browser harness.** Download the three families into `frontend/public/fonts/`. Add `@font-face` rules in `tokens.css`. Preload Fraunces variable and IBM Plex Mono 500 in `index.html`. Add Playwright as a dev dependency and wire a minimal `frontend/playwright.config.ts`. Test (browser): after `document.fonts.ready`, `document.fonts.check('1em Fraunces')` resolves true; H1's computed `font-family` resolves to Fraunces, not the serif fallback.
3. **Shell.** Build `NavBar`, `Footer`, `PageHeader`. Route `/` and `/scoreboard` unchanged. Test (jsdom): each component renders with the expected text and links. Test (browser): the nav stays one hairline-rule row at 390 / 768 / 1440 with no link wrap; mobile shows `Menu` rather than the inline links.
4. **Field.** Build the `Field` composite with all 11 states listed in §3.3. Wire it to the existing `playgroundRun` API. Do not change `backend/app/api/playground.py`. Test (jsdom): one test per state driving the public component's props — empty, typing, over-limit, run, error, 429 (client-side 30 s cooldown; no retry hint from the API), offline.
5. **IdentifierHighlight + TokenChip.** Overlay the textarea with a read-only highlight layer driven by `detections`. Test (jsdom): highlight spans are positioned by code-point offset (include an emoji in the string and assert the span's left offset matches the expected code-point position, not the UTF-16 one). Test (browser): at a rendered width of 820 px the overlay span aligns pixel-for-pixel with the textarea's character glyph.
6. **DarkBand (static).** Build the band and the `StoryboardFrame` children as static markup, no animation. Test (browser): layout snapshot at 390 / 768 / 1440; the two passing-state strips render strictly inside each identifier's box.
7. **Signature motion.** Add the strip-fade keyframe and the `passing` state driver. One shared utility for the hero and for scroll step 3. Test (jsdom): with `matchMedia('(prefers-reduced-motion: reduce)')` returning a match, the component renders `data-state="after"` on mount and never writes a `data-state="passing"` frame. Test (browser): the motion runs the three states in order and settles on `after`.
8. **ScrollSequence.** Build the five-step section with `StepTick`. Wire a scroll-driven animation plus an IntersectionObserver fallback. Test (jsdom): the observer advances `data-step-current` when forced; reduced-motion path paints all five as static. Test (browser): scrolling through the section lights steps 1–5 in order.
9. **TypesGallery.** Build the seven cards with English, Hindi and Hinglish examples, driven by a static TypeScript constant `identifier-examples.ts` colocated. Test (jsdom): every type has three language samples and one offset example; the PAN rule text says "required word boundaries on both sides".
10. **Evidence on `/`.** Swap the existing scoreboard-lite section for `EvidenceTable` reading `frontend/public/results.json`. Reuse the existing assertion in `Scoreboard.test.tsx:187` ("frontend/public/results.json…"). Test (jsdom): existing scoreboard test keeps passing; new test asserts the precision + clean-passthrough paragraphs render separately.
11. **Misses export.** Add a `backend/bench` helper that reads the frozen set result for `chilman_rules` only and writes `frontend/public/misses.json`: one array of `{ message, gold_labels, chilman_output }` for every missed identifier (12 of the 130 gold identifiers on the current run), and one array of `{ message, flagged_span }` for every clean-message false alarm (8 of the 70 clean messages on the current run). No rule changes. No paid-API calls. The identifier values in the exported messages are masked (the script replaces each gold span with a mono placeholder before writing). Test (pytest): run the export against the frozen set; assert the counts match `results.json` (adjust the test to the exact numbers the export returns); assert that no gold value from `backend/bench/`'s labelled set appears verbatim anywhere in `misses.json` — iterate over every gold string from the labels and grep the serialised JSON for each.
12. **Scoreboard page.** Build the four summary tiles, the recall-by-type rows, the misses and false-alarms lists, and the method section. Reuse `EvidenceTable` from step 10; `MissesList` and `FalseAlarmsList` read `misses.json` from step 11. Test (jsdom): all sections render from `results.json` + `misses.json`; `comprehend` row shows its "not run" cell with the service-control-policy reason; the radio switch redraws bars. Test (browser): the recall-by-type bars extend to the right widths at 1440.

Each task opens one PR from `develop` to `main` (per §13 of engineering standards). No application code in this design PR.

---

## 8. Audit and critique findings

One pass each. Floor findings are fixed; Reflex findings are fixed or waived on the record; Finish findings are answered. The brief overrules both skills.

### 8.1 Hallmark audit, custom mode

| Tier | Gate | What fired | Disposition |
|---|---|---|---|
| Floor | 54, 67 | Spec role `Label (caps)` at IBM Plex Mono 500 / 14 px / 0.06em for "eyebrow-like labels"; the artboard used a `.caps` uppercase class across headers, step ticks, field chrome and section openers | Fixed. Role is now Fraunces 500 / 14 px / sentence case / untracked (§2.2). `--t-caps-ls` removed. §2.2 carries a "no tracked-caps labels" note. The artboard is updated to match. |
| Floor | 63 | Middle-dot-joined meta strings (`STORYBOARD · THE LIVE HERO MORPHS…`, `WINNER · FRAUNCES + NOTO SERIF DEVANAGARI`, etc.) on the artboard and "N detected · types · offsets" in §3.3 | Partly fixed. Spec strings reworded; the artboard is updated in the same revision. One-dot byline strings (the legal carve-out) stay. |
| Reflex | 22 | `--c-ink: #111111` and grey ramp were zero-chroma against a warm-paper anchor | Fixed. Ramp is `#141010 / #524942 / #746A62 / #D4CCB9` (§2.1). WCAG AA ratios verified: 17.8:1 / 8.3:1 / 5.0:1 on paper. Artboard values match. |
| Reflex | 9 | Same 2-px ink rule opens every section on `/` | Waived on the record. The owner asked to keep the repeated seam as the page's heartbeat (§4.1); the rule is one chosen rhythm, not a default. |
| Reflex | 39b | `RunButton` read ~36 px tall against a 44–52 px marketing target | Fixed. Minimum 44 px, 12 px vertical padding (§3.15). |
| Reflex | 59 | No section-gap token | Fixed. `--s-section-gap: clamp(64px, 6vw, 120px)` (§2.3), applied between sections. |
| Reflex | 42 | Nav reads as the AI shape without a stamp | Fixed. §3.1 stamps the shape: wordmark + inline links + hairline, no primary action, because the action lives inside the playground. |
| Reflex | 65 | Cream paper + high-contrast serif + terracotta accent is the named look | Waived on the record (§2.1). The brief §11 pins warm paper for the Screen direction; Ledger inherits it as the chosen combination; `#9C1F1A` is one chosen mark. |
| Finish | F23 | Doc head basics missing from the build plan | Answered. Task 1 adds `lang`, `<title>`, meta description with test assertions. |
| Finish | F19 | Weight count | Answered. Fraunces holds display and body via `opsz`; Devanagari is the script outlier; mono is the identifier voice; three running weights per script, within gate 37's budget. |

### 8.2 Unslop critique

| Pass | Sign | Disposition |
|---|---|---|
| Colour (ramp) | Zero-chroma neutrals on a warm-paper page | Fixed by the gate-22 row above. |
| Colour (semantics) | `--c-focus = --c-error = --c-warning = --c-stamp` — one red doing three jobs | Fixed. `--c-error: #7A1510` (deeper); `--c-warning` and `--c-success` are ink. Meaning reads by position and copy where ink is shared. |
| Type | Tracked-caps label role | Fixed by the gate-54/67 row above. |
| Copy | Trailing periods on short heads and captions ("Fit to your stack.", "Where it fails.", "Typed.", "Detected.", "Masked.", "Sent.", "Restored.") | Fixed in §4.1. Multi-sentence paragraphs keep theirs. |
| Copy | "Ran in 380 ms." / "{latencyMs}" / "{retryAfter}s" invented numbers | Fixed. The run state no longer shows a latency; the API does not return one. The 429 state uses a client-side 30-second cooldown and a copy that names no retry window (§3.3, §4.1). |
| Template check | Would the page fit another product? | No change. PAN, UPI, Hindi content, Indian offsets, named detectors and the measured misses are Chilman-specific. |

### 8.3 Earlier inline pass

A first read on the spec draft, before the formal audit + critique:

- The voice paragraph was at risk of reading as adjective soup; §1 grounds it in concrete bans.
- "Fit to your stack" had a bullet list; §4.1 runs it as three sentences.
- "Where it fails" risked sounding apologetic; it now leads with the measured misses.
- The evidence paragraph conflated precision and clean passthrough; §4.1 and §3.10 keep the two facts separate — 120 of 128 flagged items were real (93.8 % precision, under the 95 % target); 62 of 70 clean messages left alone.
- "One-click fake examples" had no language requirement; §3.3 prefilled state lists English, Hindi and Hinglish.

---

## 9. Decisions, recorded

- Four prefilled examples: one English, one Hindi, one Hinglish with a UPI, one English with multiple identifiers (PAN + phone + IFSC).
- Build order is the one in §7.
- The misses and false-alarms lists come from `frontend/public/misses.json`, written by the new §7 task 11 export; no backend endpoint change; no paid-API call.

