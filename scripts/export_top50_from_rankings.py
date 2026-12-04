"""Expand existing OLS rankings into top-50 story tables per comparison.

Reads data/writing_feature_analysis_ref/outputs/distinctive_features_2026-11-19/all_rankings.csv
(or a path you pass) and writes, for each comparison:

  - top 50 by |effect| among FDR q < 0.05 (fallback: top 50 overall)
  - a combined long table for storytelling

This is the “go beyond top 10/15” deliverable on the already-fitted full-sample rankings,
while the new detector sample is still being decided.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--rankings",
        type=Path,
        default=Path(
            "data/writing_feature_analysis_ref/outputs/distinctive_features_2026-11-19/all_rankings.csv"
        ),
    )
    ap.add_argument("--top-n", type=int, default=50)
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=Path("outputs/feature_comparisons/top50_from_full_rankings"),
    )
    args = ap.parse_args()

    r = pd.read_csv(args.rankings)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    pieces = []
    summary_rows = []
    for comp, g in r.groupby("comparison"):
        g = g.sort_values("magnitude", ascending=False)
        sig = g[g["q"] < 0.05]
        story = (sig if len(sig) else g).head(args.top_n).copy()
        story.insert(0, "story_rank", range(1, len(story) + 1))
        safe = (
            comp.lower()
            .replace(" ", "_")
            .replace("·", "")
            .replace("__", "_")
            .replace("/", "_")
        )
        path = args.out_dir / f"{safe}_top{args.top_n}.csv"
        story.to_csv(path, index=False)
        pieces.append(story)
        summary_rows.append(
            {
                "comparison": comp,
                "n_features_total": len(g),
                "n_sig_q05": int((g["q"] < 0.05).sum()),
                "n_story": len(story),
                "top_feature": story.iloc[0]["feature"],
                "top_magnitude": float(story.iloc[0]["magnitude"]),
                "path": str(path),
            }
        )
        print(f"{comp}: story {len(story)} / sig {(g['q']<0.05).sum()} / {len(g)} -> {path}")

    all_story = pd.concat(pieces, ignore_index=True)
    all_path = args.out_dir / f"all_comparisons_top{args.top_n}.csv"
    all_story.to_csv(all_path, index=False)
    pd.DataFrame(summary_rows).to_csv(args.out_dir / "summary.csv", index=False)
    print("wrote", all_path)


if __name__ == "__main__":
    main()
