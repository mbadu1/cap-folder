# How we should sample for the new detector

We are **not** drawing from the old 700k scored sample. We are redrawing from the full scraped corpus, then running the new detector on that draw.

The new detector is too expensive for everything we scraped. We can probably afford **100k** posts. **200k** is the ceiling. This note is about how to pick the 100k/200k, and what power that is likely to give us for content analysis afterward.

Important constraint: **we do not know human / GPT / Claude labels until after scoring.** So we should **not** stratify on AI family. Any “oversample Claude” plan that uses the old detector labels is off the table.

---

## What we can stratify on (known before scoring)

Things we already have from scraping / metadata:

- **platform** (Medium vs Substack)
- **time** (year, or year-month; also pre vs post ChatGPT if we want)
- **creator** (publication / user id)
- **topic / tags** if the scrape stored them (or a cheap topic model on titles/tags — still not a detector label)
- maybe **length** or language flags if already computed without the new detector

Things we should **not** use to decide who enters the sample:

- `P_AI`, family scores, HUMAN / GPT / Claude / Other labels from the old detector

Those labels can still be used later for **comparison**, once the new scores exist. They just cannot drive the draw.

---

## Recommended design

### Core idea

Treat this like a survey sample of posts from the scraped frame:

1. **Balance platforms** (50/50 Medium–Substack), unless we deliberately overweight Medium because that is where AI writing has been denser historically. Overweighting a *platform* or *year* is okay. Overweighting “old-Claude posts” is not.
2. **Spread across time** so we are not stuck in one year. Easy version: equal (or nearly equal) draws per platform × year in the analysis window.
3. **Don’t let high-volume creators dominate**: at most one post per creator × month (or sample creators first, then posts).
4. **Soft topic balance** if tags/topics exist: keep each platform × year from collapsing into one topic.

### Concrete 100k proposal

| Piece | Suggestion |
| --- | --- |
| Total | 100,000 posts |
| Platforms | 50k Medium + 50k Substack |
| Window | Main analysis on post-ChatGPT years, with a smaller pre-ChatGPT slice if we still want a before/after check (e.g. 10–20% pre) |
| Within platform | Stratify by **year** (and topic if available); random within cell |
| Creator rule | Prefer ≤1 post per creator × month |

Exact cell sizes depend on how big the scraped frame is in each platform × year. The script should take the full scrape manifest and fill cells proportionally or with floors so thin years are not empty.

### 200k version

Same design, double the cell targets. Same strata. No label-based oversampling.

---

## Why this is different from “take all Claude”

Under the old scores, Claude was rare (on the order of ~10k Medium / ~5k Substack in the post-ChatGPT scored window). If we could have stratified on labels, we could have forced those in.

We can’t. So Claude and GPT counts in the new sample are **random outcomes of the new detector**. Power for Claude vs GPT is not guaranteed up front.

What we *can* do without cheating:

- Put more of the budget in **later years** and/or **Medium**, if prior work suggests AI writing is denser there. That raises the chance of getting AI-labeled posts without using post-level family labels.
- Keep creator capping so the AI posts we do get are not all from a handful of accounts.

---

## Power: what 100k / 200k can support

Power for “human vs AI” or “Claude vs GPT” depends on how many posts the **new** detector puts in each group. We won’t know that until scoring. So treat the numbers below as **scenarios**, using old post-ChatGPT rates only as a rough guess for planning — not as sampling targets.

### If rates look roughly like the old post-ChatGPT scored data

Suppose a balanced 100k draw (50k per platform, mostly post-ChatGPT) ended up with AI family shares in the same ballpark as before. Then, order-of-magnitude, you might get something like:

- Medium: tens of thousands of AI posts, GPT much more common than Claude
- Substack: fewer AI posts overall; Claude especially thin

Under that kind of outcome, **human vs all AI / human vs GPT** on Medium is still in great shape at 100k (detectable effects well below 0.05 in a simple two-group sense). **Claude contrasts are the fragile ones**: if Claude only shows up a few thousand times, we are in “medium effects only” territory for Claude vs GPT or cross-platform Claude.

At **200k**, those same contrasts get better if AI rates stay similar — more human and GPT especially. Claude still only improves if the new detector actually finds more Claude in the larger draw (which a random/time-stratified sample should, in expectation, but slowly).

### Planning numbers (simple two-group, 80% power, before FDR/clustering)

| If each side of a contrast has about… | Smallest effect you can reliably see (~) |
| ---: | ---: |
| 2,000 vs 2,000 | ~0.09 |
| 5,000 vs 5,000 | ~0.06 |
| 10,000 vs 10,000 | ~0.04 |
| 20,000 vs 20,000 | ~0.03 |

So:

- **100k is enough** for the main human vs AI / human vs GPT story **if** the new detector finds AI rates anywhere near what we saw before on Medium.
- **Claude storytelling needs a reality check after scoring.** If Claude is scarce again, we report fewer Claude contrasts and lean on effect sizes + FDR, not a giant significant-feature dump.
- **200k** is insurance: better for thin years, topics, and whatever rare families the new detector returns. It is not a substitute for knowing labels in advance.

Also keep the usual guardrails: rank features by effect size, FDR across many features, creator-clustered uncertainty. With big N, tiny effects get “significant”; that does not make them the story. Aim for **top 50 by |effect| among FDR-significant features** once labels exist.

---

## Short answer

- Redraw from the **full scrape**, not the old 700k scored set.
- Stratify on **platform × time (× topic/creator rules)** only.
- **Do not** stratify on human/GPT/Claude.
- **100k is a solid default** for the broad content-analysis questions.
- **200k** helps precision and rare cells in expectation, but cannot target Claude specifically without labels.
- Final Claude/GPT power is an **empirical check after the new detector runs**.

---

## How to run it

1. Build a **frame file** from the scrape: one row per eligible post with platform, post id, creator id, date, and topic/tag if available.
2. Run `scripts/draw_detector_sample.py` on that frame with `--budget 100000` (or 200000). It should **not** read AI family columns for sampling.
3. Score only the drawn IDs with the new detector.
4. Then do the human / GPT / Claude comparisons and export top-50 feature tables.

---

## Things to confirm with Astrid / Richard

1. Confirm the sample frame is the **full scrape**, not a subsample of the old 700k.
2. Confirm we will **not** use old AI family labels in the draw.
3. Okay to overweight **later years** and/or **Medium** a bit based on historical AI density, without using post-level labels?
4. 100k default vs push to 200k?
5. After scoring, if Claude is very thin, are we okay narrowing the Claude part of the story rather than chasing more labeled posts?
