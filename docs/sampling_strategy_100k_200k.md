# Sampling for the new detector (aligned with Zherui’s Dec 3 plan)

We are **not** drawing from the old 700k scored release. We draw from the **full eligible scrape** (~9.68M posts: ~669k Medium, ~9.01M Substack), then buy new-detector scores on a nested sample.

Default budget: **100k** (50k per platform). Expand to **200k** only if the pilot says the primary comparisons need it.

Old detector labels play **no** part in who gets selected.

This note follows Zherui’s *Sampling plan for new-detector scoring* (Dec 3, 2026), written in short form for the rest of the team.

---

## Frame

Eligible = one row per `(platform, post_id)`, language `en`, nonempty saved text, published **Jan 1, 2020 – Sep 17, 2026**. Same eligibility idea as the October annual draw, applied **before** any detector.

We do **not** use the Nov 15 scored 700k as the frame (that release swapped in posts that already had old scores, so it is not a clean population draw).

---

## Strata and quotas (100k)

Stratum = **platform × publication month**. Within a period, each month’s quota is proportional to that month’s eligible count (largest-remainder rounding).

Per platform (50k):

| Period | 100k quota | 200k quota | Pilot (10% of month quotas) |
| --- | ---: | ---: | ---: |
| Pre-launch: Jan 2020 – Nov 29, 2022 | 10,000 | 20,000 | 1,000 |
| Post: Nov 30, 2022 – Dec 2023 | 8,000 | 16,000 | 800 |
| 2024 | 8,000 | 16,000 | 800 |
| 2025 | 12,000 | 24,000 | 1,200 |
| Jan – Sep 17, 2026 | 12,000 | 24,000 | 1,200 |

Why this split:

- **Equal platforms** — each platform is analyzed on its own.
- **20% pre-launch** — false-positive / human baseline (~285 posts per pre month at 100k).
- **More weight in 2025–26** — that is when Claude text shows up in the old rates. The tilt is by **calendar period**, not by any post’s old family label.
- November 2022 is split at **Nov 30** (post-launch starts there). September 2026 runs through the 17th.

Rough monthly size at 100k: ~285 pre, ~615 in late-2022–2023, ~670 in 2024, ~1,000 in 2025, ~1,400 in 2026.

---

## How the draw works (nested pilot → 100k → 200k)

1. Count the frame → `frame_counts.csv` (platform, month, eligible N).
2. Within each platform-month, rank posts by  
   `SHA256("capstone-analysis-annual-v1" + NUL + platform + NUL + post_id)`  
   (ties by `post_id`). **Same salt as the October annual draw**, so most selected posts already have writing features.
3. Take the lowest ranks up to the month quota.
4. Waves nest:
   - **Pilot** = first 10% of every month’s quota (10k total; counts toward 100k)
   - **Main** = rest of the 100k quota
   - **Expansion** = next quota’s worth (gets you to 200k)
5. Save `selection.csv` with platform, post_id, month, rank, wave, N, n, inclusion probability, weight (= N/n).

No creator×month cap in this design — it is a **one-stage post sample** with month weights. Feature models can still cluster SEs by creator.

---

## What 100k is expected to buy (planning only)

These use **old-detector** Claude/GPT rates on this allocation. The pilot replaces them with new-detector rates.

| Group (post-launch) | Pilot | 100k | 200k |
| --- | ---: | ---: | ---: |
| Medium Claude | ~245 | ~2,440 | ~4,880 |
| Medium GPT | ~1,350 | ~13,480 | ~26,970 |
| Substack Claude | ~115 | ~1,140 | ~2,280 |
| Substack GPT | ~270 | ~2,670 | ~5,340 |

**Substack Claude is the bottleneck.**

Feature comparisons (planning): typical detectable Substack Claude–GPT difference ≈ **0.090 SD** at 100k and ≈ **0.065 SD** at 200k (80% power, after the usual controls story). Human vs AI gaps in the November analysis were much larger (~0.36–0.58 SD), so those stay easy. A true 0.05 SD Claude–GPT gap would still be hard at 100k.

Trend lines: prefer **quarters** for Claude share; single months are noisy (Substack 2026 Claude monthly SE ≈ ±0.64 pp at 100k under old-rate planning).

Topics: need ~50 posts of a family in a topic to describe it alone. At 100k, expect ~14 Medium topics and ~7 Substack topics to clear that for Claude; 200k helps but does not make early Substack Claude or Gemini a full family analysis.

---

## Pilot (first 10k)

Use only for planning — not for primary hypothesis tests alone. Measure:

- usable-score / abstention / unsupported / error rates (by length too)
- cost per usable score
- new-detector Human / Claude / GPT / Other rates
- pre-launch false-positive baseline
- old vs new agreement (descriptive only)
- feature residual spread + posts-per-creator inside Claude/GPT (for clustering)
- Substack engagement coverage on sampled IDs

Then rerun the power script with **new** rates before buying the rest.

### Decision rule (fix before pilot scores)


- Detect **0.10 SD** at 80% power (with FDR across the feature set) for Human vs All AI and Claude vs GPT on each platform.
- Quarterly Claude/GPT share SE within **±0.5 pp** for 2025–26.
- ≥50 posts per family in topics we want to report separately.

Then:

1. 100k meets all → buy remaining 90k, stop.  
2. 100k misses, 200k meets → buy 200k (or only expand Substack 2025–26 months if that is the only hole).  
3. 200k still misses → keep 100k and **narrow the claim** (e.g. Substack Claude only 2025–26, pool topics).  
4. Stop and fix first if unsupported/abstentions >15% in a platform-period, abstention differs sharply by length/topic, or pre-launch AI flag rate ≳2%.

---

## Analysis reminders (once scored)

- Keep every selected row and its weight, even if unscored; “not scorable” is its own category.
- Primary feature models: month FE, length, topics, creator-clustered errors, FDR within comparison; report top features by effect size (we want top ~50 story tables, not only top 15).
- Weighted feature regs as robustness; month FE unweighted is fine within the plan’s logic.
- Cross-platform Claude/GPT comparisons stay **secondary**.

---

## Short answer

- Frame = full eligible scrape (~9.7M), not the 700k scored set.  
- Strata = platform × month; **no** old AI labels.  
- 20% pre + post-launch tilted to 2025–26.  
- Hash-ranked nested pilot / 100k / 200k.  
- **100k is the default**; 200k only if the pilot says so — mainly for Substack Claude precision.  
- Final power is checked after the pilot with new-detector rates.

---

## Next steps

1. Compute exact `frame_counts.csv` from the inventory (platform × month).  
2. Run the draw → `selection.csv` + manifest (hash salt, quotas, code hash).  
3. See overlap with Nov 15 features and Substack engagement.  
4. Prep features for pilot posts that lack them.  
5. Score the 10k pilot → pilot report → update power → buy main / expansion under the rule above.

Script: `scripts/draw_detector_sample.py` (updated to match this allocation + hash ranking).

---

## Things to confirm with Prof. Richard

These come from the "Decisions for the team" list in Zherui's plan, plus a couple of points from our own discussion. They need an answer before scores are bought. The draw itself can be prepared now.

1. **Frame.** Okay to draw from the full eligible scrape (~9.7M), not the old 700k scored release?
2. **No old labels in the draw.** Confirm we never use old HUMAN / GPT / Claude labels to pick posts. They are for comparison only, after scoring.
3. **The 2025–26 tilt.** Okay to put more of the budget in 2025–26, since that is when Claude shows up, as long as the tilt is by calendar period and not by any post's old label?
4. **Primary comparisons and thresholds.** Do we agree on the primary comparisons, outcomes and smallest meaningful difference (default: 0.10 SD at 80% power after FDR, for Human vs All AI and Claude vs GPT on each platform)?
5. **Cross-platform comparisons.** Confirm Medium vs Substack Claude and GPT stay secondary, since the platforms are analyzed separately.
6. **New detector details.** Do we get family output or just an overall score? What are the input rules, token cap, price, and billing for retries and unsupported inputs?
7. **Label rules.** What is the Human/AI threshold, how is family assigned, and how is "Other" handled? These should be set from the validation set, not tuned on the sample.
8. **Budget.** Is 100k the default, with 200k only if the pilot says the targets are missed?
9. **If Claude is thin.** If Substack Claude comes in well below plan, are we okay narrowing the claim (for example Substack Claude only in 2025–26, pooled topics) instead of chasing more posts?
10. **Engagement.** Should the Substack restack run prioritize our sampled IDs, and do we pilot Medium claps?
11. **Validation set.** Who builds the Claude/GPT generated texts, and which model versions do we include?
