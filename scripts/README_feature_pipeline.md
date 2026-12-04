# Higher-order feature pipeline (Claude / GPT focus)

## What this does

1. **Features** (`build_higher_order_features.py`): Empath (~194 LIWC-style cats), eMFD + MFD 2.0 moral foundations, lexical stats, topic one-hots, optional spaCy POS/NER. Built on **2025–26** posts. Prefers text **beyond `DETECTOR_TOKENS_USED`**. Caps per platform×group (default 5k) so runs finish.
2. **Comparisons** (`run_feature_comparisons.py`): the pairwise HUMAN / AI-CLAUDE / AI-GPT / cross-platform tests, ranked by residualized Cohen’s d (length + topic controls), FDR, top-15 dot plots, short takeaways, optional L1 logistic check.
3. **Intuition** (`pull_top_posts_for_features.py`): top-10 Medium + Substack posts for each high-|d| feature, with excerpts.

## Setup

```bash
# lexicons already in data/lexicons/ (eMFD + MFD2.0)
# put main-text zips in ~/Downloads (or pass paths):
#   medium_main_text_2026-11-05.zip
#   substack_main_text_2026-11-05.zip

pip install empath spacy pyarrow scipy scikit-learn statsmodels
python -m spacy download en_core_web_sm   # only if not using --skip-spacy
```

## Run

```bash
cd "/Users/kofibadu/Desktop/cap folder"

python scripts/build_higher_order_features.py \
  --medium-zip ~/Downloads/medium_main_text_2026-11-05.zip \
  --substack-zip ~/Downloads/substack_main_text_2026-11-05.zip \
  --out data/features/features_2025_26.parquet \
  --max-per-group 5000
# add --skip-spacy for a faster first pass (POS/NER zeroed)

python scripts/run_feature_comparisons.py \
  --features data/features/features_2025_26.parquet \
  --out-dir outputs/feature_comparisons

python scripts/pull_top_posts_for_features.py \
  --features data/features/features_2025_26.parquet \
  --medium-zip ~/Downloads/medium_main_text_2026-11-05.zip \
  --substack-zip ~/Downloads/substack_main_text_2026-11-05.zip
```

Outputs land in `outputs/feature_comparisons/` (`*.csv`, `plots/`, `takeaways.md`, `top_posts/`).
