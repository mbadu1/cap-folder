"""Pull top-10 Medium and Substack posts for each top distinctive feature.

Reads comparison CSVs from outputs/feature_comparisons, takes the top-K features
by |d| across key comparisons (or a provided list), then streams main-text zips
to recover post bodies and writes:
  - outputs/feature_comparisons/top_posts/<feature>_{medium,substack}.jsonl
  - outputs/feature_comparisons/top_posts/intuition_notes.md (stubs + excerpts)

Usage:
  python scripts/pull_top_posts_for_features.py \\
    --features data/features/features_2025_26.parquet \\
    --medium-zip ~/Downloads/medium_main_text_2026-11-05.zip \\
    --substack-zip ~/Downloads/substack_main_text_2026-11-05.zip
"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

import pandas as pd


def load_table(path: Path) -> pd.DataFrame:
    if "parquet" in path.name:
        return pd.read_parquet(path)
    if str(path).endswith(".csv.gz"):
        return pd.read_csv(path)
    return pd.read_csv(path)


def collect_top_features(comp_dir: Path, per_comp: int = 5, overall_k: int = 12) -> list[str]:
    scores: dict[str, float] = {}
    for csv_path in sorted(comp_dir.glob("*.csv")):
        if csv_path.name.startswith("top_"):
            continue
        df = pd.read_csv(csv_path, nrows=per_comp)
        if "abs_d" not in df.columns:
            continue
        for _, row in df.iterrows():
            f = row["feature"]
            scores[f] = max(scores.get(f, 0.0), float(row["abs_d"]))
    ranked = sorted(scores, key=scores.get, reverse=True)
    return ranked[:overall_k]


def find_jsonl(zf: zipfile.ZipFile) -> str:
    hits = [n for n in zf.namelist() if n.endswith("main_text.jsonl")]
    if len(hits) != 1:
        raise ValueError(hits)
    return hits[0]


def fetch_texts(archive: Path, post_ids: set[str]) -> dict[str, str]:
    out = {}
    with zipfile.ZipFile(archive) as zf:
        name = find_jsonl(zf)
        with zf.open(name) as fh:
            for line in fh:
                rec = json.loads(line)
                pid = str(rec["post_id"])
                if pid in post_ids:
                    out[pid] = rec.get("text") or ""
                    if len(out) == len(post_ids):
                        break
    return out


def excerpt(text: str, n: int = 600) -> str:
    t = " ".join((text or "").split())
    return t[:n] + ("…" if len(t) > n else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--features", type=Path, default=Path("data/features/features_2025_26.parquet"))
    ap.add_argument("--comp-dir", type=Path, default=Path("outputs/feature_comparisons"))
    ap.add_argument("--medium-zip", type=Path, required=True)
    ap.add_argument("--substack-zip", type=Path, required=True)
    ap.add_argument("--top-k-features", type=int, default=12)
    ap.add_argument("--top-n-posts", type=int, default=10)
    args = ap.parse_args()

    feats_df = load_table(args.features)
    feature_list = collect_top_features(args.comp_dir, overall_k=args.top_k_features)
    print("top features:", feature_list)

    out_dir = args.comp_dir / "top_posts"
    out_dir.mkdir(parents=True, exist_ok=True)

    # gather all needed post ids first
    needed = {"medium": set(), "substack": set()}
    selections: dict[str, dict[str, pd.DataFrame]] = {}
    for feat in feature_list:
        if feat not in feats_df.columns:
            print("missing feature", feat)
            continue
        selections[feat] = {}
        for platform in ["medium", "substack"]:
            sub = feats_df[feats_df["platform"] == platform].nlargest(args.top_n_posts, feat)
            selections[feat][platform] = sub
            needed[platform].update(sub["post_id"].astype(str))

    print("fetching texts…", {k: len(v) for k, v in needed.items()})
    texts = {
        "medium": fetch_texts(args.medium_zip, needed["medium"]),
        "substack": fetch_texts(args.substack_zip, needed["substack"]),
    }

    notes = [
        "# Top-post intuition notes\n",
        "For each high-|d| feature, the highest-scoring Medium and Substack posts (2025–26 feature table).\n",
        "Read the excerpts to see what the feature is actually picking up.\n",
    ]

    for feat in feature_list:
        if feat not in selections:
            continue
        notes.append(f"\n## `{feat}`\n")
        for platform in ["medium", "substack"]:
            sub = selections[feat][platform]
            out_path = out_dir / f"{feat}_{platform}.jsonl"
            with out_path.open("w", encoding="utf-8") as fh:
                notes.append(f"\n### {platform}\n")
                for i, (_, row) in enumerate(sub.iterrows(), 1):
                    pid = str(row["post_id"])
                    body = texts[platform].get(pid, "")
                    rec = {
                        "rank": i,
                        "feature": feat,
                        "feature_value": float(row[feat]),
                        "platform": platform,
                        "post_id": pid,
                        "group": row.get("group"),
                        "P_AI": float(row.get("P_AI", float("nan"))),
                        "topic_name": row.get("topic_name"),
                        "published_date": row.get("published_date"),
                        "excerpt": excerpt(body),
                    }
                    fh.write(json.dumps(rec) + "\n")
                    notes.append(
                        f"{i}. `{pid}` | {row.get('group')} | P_AI={row.get('P_AI'):.3f} | "
                        f"value={row[feat]:.4f} | {row.get('topic_name')}\n"
                        f"   > {excerpt(body, 350)}\n"
                    )

    notes_path = out_dir / "intuition_notes.md"
    notes_path.write_text("".join(notes))
    print("wrote", notes_path)


if __name__ == "__main__":
    main()
