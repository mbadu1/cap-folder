# Medium and Substack dataset features

The 2026-11-15 analysis release contains **700,000 scored posts**, split evenly between Medium and Substack. Each row represents one post. Both platforms share the same 145 columns.

| Feature group                  | Columns | What we have |
| :--------------------- | :------: | ---------------------------------------------------------------------- |
| Identifiers and date           |  3 | • Platform and post ID together identify a post |
| ⠀                              | ⠀ | • Publication date |
| Length and writing style       |  9 | • Source and cleaned word counts |
| ⠀                              | ⠀ | • Paragraph count and average words per sentence and paragraph |
| ⠀                              | ⠀ | • Syntactic dependency distance |
| ⠀                              | ⠀ | • Vocabulary diversity over 50-word windows (MATTR-50) |
| ⠀                              | ⠀ | • Semicolon and em dash rates per 1,000 words |
| AI detector scores             |  10| • Overall AI and human scores |
| ⠀                              | ⠀ | • Joint AI-and-family scores for GPT/OpenAI, Claude/Anthropic, Gemini and Other |
| ⠀                              | ⠀ | • Scores for the same four families conditional on AI |
| Topics                         | 30 | • One contribution score per post for each of 30 NMF topics |
| ⠀                              |       ⠀ | • Platform-specific topic labels from models fitted separately for Medium and Substack |
| Monthly context                |       5 | • Semantic similarity and variation in writing style |
| ⠀                              |       ⠀ | • Phrase overlap |
| ⠀                              |       ⠀ | • Effective number of topics and topic similarity |
| ⠀                              |       ⠀ | • Each measure repeats across posts from the same platform and month |
| Named entities                 |      16 | • Counts and rates for people, organizations and places |
| ⠀                              |       ⠀ | • Total mentions and distinct entities |
| ⠀                              |       ⠀ | • Entity entropy and the word count used for rates |
| Emotions                       |      35 | • 28 GoEmotions labels |
| ⠀                              |       ⠀ | • 7 Hartmann labels, including joy, anger and neutral |
| ⠀                              |       ⠀ | • Each score averages model outputs across sampled sentences |
| Empath dictionary              |      12 | • Work, money and achievement |
| ⠀                              |       ⠀ | • Family, friends, health and religion |
| ⠀                              |       ⠀ | • Communication, help and trust |
| ⠀                              |       ⠀ | • Positive and negative emotion |
| ⠀                              |       ⠀ | • Each category measures matches per 1,000 words |
| Moral Foundations dictionaries |      25 | • Both dictionaries cover care, fairness, loyalty, authority and sanctity |
| ⠀                              |       ⠀ | • eMFD gives a weighted rate per 1,000 words and a mean over matched words for each foundation |
| ⠀                              |       ⠀ | • MFD 2.0 gives combined, virtue and vice rates for each foundation |

The 37 dictionary columns are new in this release and cover 698,380 posts that passed the English screen. Emotion scores are missing for 1,649 posts with no scorable sampled sentences.

[Dataset files and coverage](README.md) · [Exact column names and types](COLUMN_SCHEMA.json) · [Topic labels by platform](topic_score_codebook.csv)
