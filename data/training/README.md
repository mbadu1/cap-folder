# Medium training sample

Public Medium longform articles with **real full text** (RSS `content:encoded`), filtered to >= 200 words.
Member-only stubs excluded. No paywall bypass.

- `medium_articles_full.csv` — all sampled articles + `full_text`
- `medium_train.csv` / `medium_val.csv` / `medium_test.csv` — stratified 70/15/15 by topic
- `medium_articles_meta.csv` — same rows without body (for browsing)
- `label` = `human` (for detector training as the human class)

Generated: 2026-12-04T20:28:34.600693+00:00
Articles: 86 | train=59 val=10 test=17
