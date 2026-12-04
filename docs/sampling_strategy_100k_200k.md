# Sampling strategy for a new (expensive) detector run

**Context.** The 2026-11-15 release has **700,000** scored posts (350k Medium + 350k Substack, 145 columns; see `DATASET_FEATURES_2026-11-15.md`). Downstream writing-feature work so far used the **post-launch** window (2022-11-30 → 2026-09-17), about **410k** posts, with 12 HUMAN / Claude / GPT comparisons on ~94 features (`writing_feature_analysis_reproduction` rankings).

A new detector is too costly to run on all 700k. We can likely afford **100k** scored posts; **200k** is the ceiling. This note proposes how to sample, and what power that buys for content / feature contrasts.

> Note: the reproduction ZIP on disk was truncated before the large Parquets; stratum counts below use the same annual 50k scored CSVs already in-repo (same design) plus the saved OLS rankings for effect-size calibration.

---

## 1. What we are optimizing for

Downstream analyses need enough posts to:

1. **HUMAN vs ALL AI** (and HUMAN vs GPT / Claude) on each platform  
2. **Claude vs GPT** within platform  
3. **Cross-platform** Claude–Claude and GPT–GPT  
4. Optionally keep some **pre-ChatGPT** posts if we still want a timeline check with the new scores  

Hard constraint from the current labels: **Claude is rare**.

| Stratum (post-launch, old detector) | Medium | Substack |
| --- | ---: | ---: |
| HUMAN | ~75,000 | ~168,000 |
| AI-GPT | ~70,600 | ~13,100 |
| AI-CLAUDE | ~10,400 | ~4,900 |
| AI-OTHER / GEMINI | ~45,000 | ~18,800 |

Once we take **all** Claude posts, extra budget cannot create more Claude signal. That is the main reason 200k helps less than it sounds for Claude contrasts.

Old detector labels are only a **stratification proxy**. The new detector will relabel some posts; oversampling Claude/GPT under the old labels still enriches the sample for the comparisons we care about.

---

## 2. Recommended design (primary: 100k)

### Target mix

| Piece | Allocation | Why |
| --- | --- | --- |
| Platforms | **50k Medium + 50k Substack** | Keep platform contrasts balanced |
| Window | **~90k post-launch + ~10k pre-launch** | Power where AI exists; small pre block for calibration / leakage checks |
| Within each platform’s post-launch share | Take **all Claude**; then fill GPT / HUMAN / other AI | Claude is the scarce class |

### Concrete post-launch targets (inside the ~90k)

Per platform (~45k post-launch each), aim for something like:

| Group | Medium target | Substack target | Note |
| --- | ---: | ---: | --- |
| AI-CLAUDE | **all ~10.4k** | **all ~4.9k** | Exhaust the stratum |
| AI-GPT | ~12–14k | **all ~13.1k** | Substack GPT also scarce |
| HUMAN | ~16–20k | ~22–27k | Majority class; don’t need all |
| OTHER + GEMINI | ~4–5k | ~4–5k | Keep “All AI” representative |

Exact integers can be produced by `scripts/draw_detector_sample.py`.

### Stratification keys (nested)

1. `platform`  
2. `period` ∈ {pre-launch, post-launch}  
3. `group` ∈ {HUMAN, AI-GPT, AI-CLAUDE, AI-OTHER, AI-GEMINI} using **current** `P_AI` / `*_GIVEN_AI`  
4. Soft balance on **year** and **topic_code** (or top NMF topic) inside large cells via proportional or capped sampling  

### Sampling unit

- Draw **posts**, but prefer **at most one post per creator × month** when a cell is overfull (matches the project’s creator×month analysis unit and reduces clustering).  
- Keep a creator ID map so SEs can stay creator-clustered like the OLS notebook.

### 200k ceiling variant

Same rules, but:

- Still take **all Claude** (unchanged — already exhausted at 100k)  
- Roughly **double HUMAN + GPT + OTHER** on Medium  
- On Substack, GPT/Claude stay capped by availability; extra mass goes to HUMAN / OTHER  
- Increase pre-launch block to ~20k if timeline work matters  

**Bottom line:** 200k buys cleaner HUMAN vs GPT / All-AI estimates and finer year–topic slices. It does **not** materially improve Claude-limited contrasts.

---

## 3. Power for downstream content analysis

Calibration: in the full post-launch OLS rankings, typical **|effect_sd|** (adjusted standardized difference) has median ~0.05, p75 ~0.10, with story features often in the **0.15–0.35** range (top Medium HUMAN vs Claude features go to ~0.56).

### Two-group detectable effect (power 0.8, α=0.05, ignoring clustering)

Under the **100k Claude-oversample** plan (approx):

| Contrast | n₁ | n₂ | Min \|d\| at 80% power |
| --- | ---: | ---: | ---: |
| Medium HUMAN vs All AI | ~21k | ~29k | ~0.025 |
| Medium HUMAN vs GPT | ~21k | ~14k | ~0.031 |
| Medium HUMAN vs Claude | ~21k | ~10k | ~0.034 |
| Medium Claude vs GPT | ~10k | ~14k | ~0.036 |
| Substack HUMAN vs Claude | ~27k | ~4.9k | ~0.044 |
| Substack Claude vs GPT | ~4.9k | ~13k | ~0.047 |
| Cross Claude (M vs S) | ~10k | ~4.9k | ~0.049 |

At **200k**, HUMAN vs All AI / GPT floors drop toward ~0.02; **Claude rows barely move**.

### How to read this for “top 50 features”

- For **large contrasts** (HUMAN vs All AI / GPT), 100k is already enough to detect small effects (d≈0.05) in a single test, and to rank a **top-50** list of distinctive features with stable ordering for the bigger effects (d≳0.10).  
- After **FDR across ~94–120 features** and **creator clustering** (posts are not independent; full-data analyses used ~45k–90k clusters), treat **|d| ≳ 0.08–0.10** as the practical “story” band. That still covers a large share of the features that were significant in the full 410k rankings (full data: ~25% of feature–comparison cells have \|d\|≥0.10; ~50% have \|d\|≥0.05).  
- For **Claude vs GPT** and **cross-platform Claude**, 100k (with all Claude kept) is **adequate for medium effects (d≳0.10–0.15)** and for a top-15/top-25 story, but the long tail of tiny effects will look noisier than in the 410k run. 200k does not fix that.

### FDR / multiple testing (plain language)

With ~100 features × several comparisons, almost everything can look “p&lt;0.05” at these N. Continue to:

1. Rank by **effect size** (adjusted difference / Cohen-style d), not p  
2. Report **FDR q-values**  
3. Tell the story from **top 50 by \|d\| with q&lt;0.05**, not from every significant cell  

### Clustering discount (rule of thumb)

Full-data Medium HUMAN vs All AI used ~205k posts but only ~90k creator clusters (~2.3 posts/cluster). If we keep one post per creator×month, effective N is closer to the cluster count. Prefer that draw rule so power calculations above stay closer to honest.

---

## 4. Is 100k enough? What does 200k add?

| Goal | 100k (recommended) | 200k (ceiling) |
| --- | --- | --- |
| HUMAN vs All AI / GPT feature stories | **Strong** | Slightly tighter CIs, more year/topic slices |
| HUMAN vs Claude | **Strong** if all Claude kept | Little Claude gain |
| Claude vs GPT | **OK for medium+ effects** | Same Claude bottleneck |
| Cross-platform Claude | **OK for d≳0.10** | Same |
| Pre/post with new detector | Possible with ~10k pre | More comfortable (~20k pre) |
| Cost | Likely affordable | 2× detector spend |

**Verdict:** **100k is effective** for the main content-analysis story if we **oversample Claude/GPT and exhaust Claude**. **200k is a precision upgrade**, not a new Claude regime. Going back toward 410k/700k is mostly wasteful under the new detector cost unless we need rare subclasses beyond Claude or dense monthly panels.

---

## 5. Implementation checklist

1. Freeze stratification labels from the current scored tables (`platform`, date, `P_AI`, family, topic, creator).  
2. Run `scripts/draw_detector_sample.py --budget 100000` → post ID list + stratum report.  
3. Hand that ID list to the new detector pipeline.  
4. Recompute writing features on the returned scores; export **top 50** features per comparison (effect size + FDR), not just top 10–15.  
5. If budget frees up, expand toward 200k by deepening HUMAN/GPT/OTHER cells only.

---

## 6. Open calls for the supervisor

1. Confirm **post-launch-first** sample vs forcing a large pre-launch block.  
2. Confirm we may stratify on **old** detector families to enrich Claude/GPT.  
3. Confirm **100k default**, with 200k only if detector cost allows.  
4. Confirm primary reporting = **top 50 by \|d\| among FDR-significant features**, creator-clustered SEs.
