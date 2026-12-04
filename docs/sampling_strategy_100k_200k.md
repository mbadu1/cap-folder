# Sampling for the new detector

## The short version

The new detector is expensive, so we can't run it on everything we scraped. We can probably afford about **100k posts**, and **200k** is the most we'd ever spend. This note explains how we pick those posts and what we can expect to learn from them.

Two ground rules:

- We are **not** drawing from the old 700k scored release. We redraw from the **full eligible scrape** (about 9.68M posts: roughly 669k Medium and 9.01M Substack).
- The old detector labels play **no** part in who gets picked. We don't know who is Human, GPT or Claude until after scoring, so we can't sort on it beforehand. Doing so would also bake the old detector's mistakes into the new sample.

Our default is 100k, split evenly at 50k per platform. We move toward 200k only if a small pilot shows that 100k isn't enough for the comparisons we care about.

This note follows the *Sampling plan for new-detector scoring* (Dec 3, 2026), written in a shorter form for the rest of the team.

---

## Where the sample comes from (the frame)

A post is eligible if it is one row per `(platform, post_id)`, written in English, has non-empty saved text, and was published between **Jan 1, 2020 and Sep 17, 2026**. This is the same eligibility idea we used in the October annual draw, but applied **before** any detector sees the posts.

We don't use the Nov 15 scored 700k as the frame. That release swapped in posts that already had old scores, so it isn't a clean picture of the whole population. If we sampled from it, we'd inherit whatever choices went into building it.

---

## How many posts from each period

We group posts by **platform and publication month**. Inside each period, a month's quota is proportional to how many eligible posts that month has. Rounding uses the largest-remainder method, so the quotas add up exactly.

Per platform (50k at the 100k budget):

| Period | 100k quota | 200k quota | Pilot (10% of the quota) |
| --- | ---: | ---: | ---: |
| Pre-launch: Jan 2020 to Nov 29, 2022 | 10,000 | 20,000 | 1,000 |
| Post-launch: Nov 30, 2022 to Dec 2023 | 8,000 | 16,000 | 800 |
| 2024 | 8,000 | 16,000 | 800 |
| 2025 | 12,000 | 24,000 | 1,200 |
| Jan to Sep 17, 2026 | 12,000 | 24,000 | 1,200 |

Why we split it this way:

- **Equal platforms.** We analyze each platform on its own, so each gets the same budget. Substack is much bigger, but giving it more would not help the Medium analysis.
- **About 20% pre-launch.** These are posts written before ChatGPT. They are our baseline for what "human" looks like, and our check on false positives. If the detector flags many of them as AI, we need to know early. At 100k that is about 285 posts per pre-launch month.
- **More weight on 2025 and 2026.** That is when Claude text shows up in the old rates. The tilt is by **calendar period only**, not by any post's old family label.
- **Launch date edge cases.** November 2022 is split at **Nov 30**, which is when post-launch starts. September 2026 runs through the 17th.

Rough monthly sample size at 100k: about 285 in pre-launch months, 615 from late 2022 through 2023, 670 in 2024, 1,000 in 2025 and 1,400 in 2026.

---

## How the draw actually works

The draw is **nested**. The pilot sits inside the 100k, and the 100k sits inside the 200k. That way we never throw away posts we've already paid to score.

1. Count the frame and save it as `frame_counts.csv` (platform, month, number of eligible posts N).
2. Inside each platform-month, rank every post by  
   `SHA256("capstone-analysis-annual-v1" + NUL + platform + NUL + post_id)`  
   with ties broken by `post_id`. This is the **same salt as the October annual draw**, so most of the selected posts will already have writing features computed.
3. Take the lowest ranks, up to that month's quota.
4. The waves nest like this:
   - **Pilot:** the first 10% of every month's quota (10k posts in total, and they count toward the 100k).
   - **Main:** the rest of the 100k quota.
   - **Expansion:** the next quota's worth of posts, which takes us to 200k.
5. Save `selection.csv` with platform, post_id, month, rank, wave, N, n, inclusion probability and weight (N divided by n).

Because the rank comes from a hash, the draw is random in practice but fully reproducible. Anyone on the team can rerun it and get the same list.

There is no cap per creator per month in this design. It is a **one-stage post sample** with month weights. We can still cluster standard errors by creator when we fit the feature models, which handles prolific authors.

---

## What 100k is expected to buy (planning only)

The numbers below use the **old-detector** Claude and GPT rates applied to this allocation. They are a planning guess. Once the pilot is scored, we replace them with new-detector rates.

| Group (post-launch) | Pilot | 100k | 200k |
| --- | ---: | ---: | ---: |
| Medium Claude | ~245 | ~2,440 | ~4,880 |
| Medium GPT | ~1,350 | ~13,480 | ~26,970 |
| Substack Claude | ~115 | ~1,140 | ~2,280 |
| Substack GPT | ~270 | ~2,670 | ~5,340 |

**Substack Claude is the bottleneck.** It is the smallest group, and it is the one that most limits what we can say about Claude against GPT on that platform.

For feature comparisons, the typical difference we could detect between Substack Claude and GPT is about **0.090 SD** at 100k and about **0.065 SD** at 200k (80% power, using the usual controls). The Human vs AI gaps in the November analysis were much bigger, around 0.36 to 0.58 SD, so those stay easy to detect at either budget. A true gap of 0.05 SD between Claude and GPT would still be hard to see at 100k.

For trend lines, we should use **quarters** for the Claude share. Single months are noisy. For example, Substack in 2026 has a monthly standard error of about ±0.64 percentage points at 100k under the old-rate planning.

For topics, we need roughly 50 posts of a family inside a topic to describe it on its own. At 100k we expect about 14 Medium topics and about 7 Substack topics to clear that bar for Claude. 200k helps, but it doesn't turn early Substack Claude or Gemini into a full family analysis.

**So how effective is 100k?** It is enough for the big stories: Human vs AI, Claude vs GPT on Medium, and platform-level trends. It is thinner for fine-grained Substack Claude questions. 200k improves precision there, but only by about a third in terms of detectable effect size, so it is worth paying for only if the pilot shows we need it.

---

## The pilot (first 10k)

The pilot is for planning. We shouldn't base a primary hypothesis test on it alone. Here is what we want to measure:

- How often the detector gives a usable score, abstains, hits an unsupported input or errors out, including by post length.
- The real cost per usable score, which sets the true budget.
- The new-detector Human, Claude, GPT and Other rates.
- The false-positive baseline on pre-launch posts.
- How the old and new detectors agree (descriptive only, since we are not treating the old one as truth).
- How spread out the feature residuals are, and how many posts per creator sit inside Claude and GPT, which feeds the clustering.
- Substack engagement coverage on the sampled IDs.

After that we rerun the power script with the **new** rates, before buying the rest.

### The decision rule (fixed before the pilot is scored)

We write this down now so we aren't tempted to move the goalposts once we see results. The defaults from the sampling plan are:

- Detect **0.10 SD** at 80% power (with FDR across the feature set) for Human vs All AI and for Claude vs GPT, on each platform.
- Keep the quarterly Claude and GPT share standard error within **±0.5 pp** for 2025 to 2026.
- Have at least 50 posts per family in any topic we want to report separately.

Then:

1. If 100k meets all of these, we buy the remaining 90k and stop.
2. If 100k misses but 200k meets them, we buy 200k. If Substack 2025 to 2026 is the only gap, we expand just those months.
3. If even 200k misses, we stay at 100k and **narrow the claim**, for example Substack Claude only in 2025 to 2026, or pooling topics.
4. We stop and fix things first if unsupported or abstained posts are above 15% in any platform-period, if abstention differs sharply by length or topic, or if the pre-launch AI flag rate is above roughly 2%.

---

## Reminders for the analysis (once scored)

- Keep every selected row and its weight, even if it came back unscored. "Not scorable" is its own category, and dropping it could hide a bias.
- The primary feature models use month fixed effects, length, topics, creator-clustered errors and FDR within each comparison. We report the top features by effect size. We want top-50 story tables, not only the top 15.
- Weighted feature regressions are a robustness check. Month fixed effects without weights is fine within this design.
- Cross-platform Claude and GPT comparisons stay **secondary**, since we analyze the platforms separately.

---

## Summary

- The frame is the full eligible scrape (about 9.7M posts), not the 700k scored set.
- We stratify by platform and month, with **no** old AI labels.
- About 20% goes to pre-launch, and the post-launch share is tilted toward 2025 and 2026.
- The draw is hash-ranked and nested: pilot, then 100k, then 200k.
- **100k is the default.** We go to 200k only if the pilot says so, mainly for Substack Claude precision.
- We check final power after the pilot, using the new-detector rates.

---

## Next steps

1. Compute the exact `frame_counts.csv` from the inventory (platform by month).
2. Run the draw and save `selection.csv` plus a manifest (hash salt, quotas, code hash).
3. Check the overlap with the Nov 15 features and with Substack engagement.
4. Prepare features for any pilot posts that don't have them yet.
5. Score the 10k pilot, write the pilot report, update the power estimates, and then buy the main or expansion waves under the rule above.

The draw script is `scripts/draw_detector_sample.py`. It matches this allocation and the hash ranking.
