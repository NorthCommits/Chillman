# Chilman frontend design brief

You are designing the public demo site for Chilman. Produce design directions and a design file. Do not write or change application code in this task.

## 1. Read first

- `README.md`, `docs/benchmark.md`, `docs/engineering-standards.md`
- `frontend/src/` (pages, `api.ts`, `results.ts`), `frontend/public/results.json`
- `backend/app/api/playground.py` (the only API the public site calls)

Every claim and number on the site must come from these files. If you cannot find it there, leave it out.

## 2. The product

Chilman is a privacy proxy for LLM calls. It finds Indian identifiers (PAN, Aadhaar, phone, email, UPI, IFSC, bank account) in English, Hindi and Hinglish, replaces them with tokens before the text reaches the model, and restores them in the reply. Scope is India's DPDP context. It runs on AWS. The model provider is a setting.

A chilman is a slatted screen or blind: you see through it from one side while it shields you from the other. This is the brand idea.

## 3. Audience and goal

Someone who may want this built for their company, watching or trying it for two minutes. Often technical, sometimes a product or compliance lead.

They should leave thinking, in this order:

1. "I saw exactly what it does."
2. "I would trust it near customer data, because it says where it fails."
3. "It could fit our stack."

## 4. Site map

Two routes, as today: `/` and `/scoreboard`. The consent, audit and erasure console is a later piece of work. Do not design it now; only make sure the system could extend to it.

### `/`, in this order

1. **Hero that is the product.** A working input with a prefilled fake message, visible without scrolling. One short headline. Headline direction: "A screen between your customers' data and the model." Running it shows the identifier becoming a token.
2. **One message, followed.** A scroll-narrated sequence of five steps: typed, detected, masked, sent to the model, restored. One message stays on screen and changes as the captions advance. This is the centrepiece.
3. **What it recognises.** The seven identifier types with fake examples in all three languages.
4. **Evidence.** Headline numbers from `results.json` and a link to `/scoreboard`. Show that Guardrails with custom patterns has higher recall than Chilman. State that the data is 300 synthetic messages written by this project, 200 of them scored.
5. **Where it fails.** Names and addresses are not masked. Identifiers spelled out in words are missed. Write this as a confident section, not small print.
6. **Fitting it to your stack.** The model is a setting. The deployment today is AWS. Do not claim Azure or any other platform is supported.
7. **Footer.** GitHub repository link.

### `/scoreboard`

Summary first, then recall and precision per detector, recall by type, misses and false alarms, method and limits. Comprehend appears as "not run" with the reason. Charts must be readable without colour alone.

## 5. Playground behaviour

Design every state: empty, loading, success, no identifiers found, model off, model error with the masked text still shown, rate limited (429), request failed, network error, 1000-character limit.

- Keep this notice, visible before the visitor types: use made-up data only; masked text is sent to a model in the United States; names and addresses are not masked.
- Drive the highlight and token animation from the real `detections` array. Never fake a result.
- `start` and `end` are Python character offsets. Handle them by code point, not UTF-16 index, so emoji do not shift highlights.
- Offer three or four one-click fake examples, including Hindi and Hinglish.

## 6. How it should feel

Calm, exact, quietly Indian, made by people who know the problem. A precise instrument, not a hype launch.

Avoid: purple or blue gradient glows, glassmorphism, bento grids of icon cards, emoji as icons, eyebrow labels above headings, padlock and shield clip art, stock photos, flag colours or monument imagery, fake logos, testimonials or customer counts, the words "compliant", "bank-grade", "never leaks".

## 7. Typography

- Use the Fontpool MCP to choose fonts. At most two families plus one monospace for identifiers and tokens.
- Devanagari must be covered by a family chosen for it, not by system fallback. Test with real Hindi sentences.
- Self-hosted woff2. Record each font's licence in the design file.
- Fluid type scale with `clamp()`, about a 1.25 ratio, body 16 to 18 px, reading measure 60 to 75 characters. Give the full scale as a table for desktop and mobile.

## 8. Motion

- One signature motion: slats of the screen pass across an identifier and it resolves into its token. Use it in the hero and in the scroll sequence, and nowhere else.
- Microinteractions: input focus, run button, token hover or focus showing which value it replaced, copy buttons. 150 to 250 ms.
- Scroll sequence: CSS scroll-driven animation as progressive enhancement, IntersectionObserver where a one-off trigger is needed. No scroll hijacking.
- Narration means short on-screen captions, no audio.
- With `prefers-reduced-motion`, every step is shown as a static state and nothing is lost.

## 9. Quality bar

- WCAG 2.2 AA, full keyboard use, visible focus, live-region announcement of results.
- Designed at 390, 768 and 1440 px widths.
- LCP under 2.5 s, CLS under 0.1, INP under 200 ms.
- List every new runtime dependency you propose, with its size and why plain CSS and React will not do.

## 10. Using the installed tools

This brief overrules any skill. If a skill's advice conflicts with it, follow the brief and note the conflict. If a tool is not available, say so rather than imitating it.

| Tool | Use it for | Limits |
|---|---|---|
| `/design` | The artboards for the three directions | Design only |
| 21st MCP | Finding references for input, highlight, scroll sequence and chart components | Reference only; do not install components. Note which ones informed the design |
| Fontpool | Searching and comparing fonts | Do not install into `frontend/` yet |
| taste-skill (`design-taste-frontend`) | Art direction for each direction | No photographs |
| hallmark | Designing from this brief in "custom" mode, then `audit` on the chosen direction | Do not use its preset themes |
| unslop | A critique pass on the chosen direction | Critique only |
| hairline-create | One pointer-responsive line figure of the screen, if it earns its place | Optional; offer concepts first |
| Astryx | Nothing | It needs React 19 and this app is on React 18. Do not run its `init` |

## 11. Process

Stage 1. Make three clearly different directions as artboards. Same content in each: hero at desktop and mobile, one step of the scroll sequence, and the evidence section.

- **Screen:** the chilman itself. Slats, light and shade, warm paper and deep ink.
- **Ledger:** an audit document. Rules, tables, marginal notes, identifiers set large in monospace.
- **Your own:** a third direction you argue for, different from both.

For each, give one paragraph on the idea, the palette with contrast ratios, the fonts, and its biggest weakness. Then **stop** and ask me to choose. Expect changes.

Stage 2, only after I choose. Write `docs/frontend-design.md` containing:

1. Audience, goal and voice
2. Colour, type, spacing, radius, elevation and motion tokens as CSS custom properties, light theme first and say whether dark is worth it
3. Components with all their states
4. Section-by-section layout for both routes at the three widths, with final copy
5. Motion specification: trigger, duration, easing, reduced-motion fallback
6. Dependencies, font licences, references used
7. Build plan in small tasks, each testable, keeping current tests passing

Run the audit and critique passes, fix what they find, then stop. Commit the design file to `develop` only when I approve it. No application code, no deploy.
