"""Draw a stratified post sample for an expensive new detector run.

Default budget: 100_000 posts (50/50 Medium–Substack), Claude/GPT oversampled,
all available post-launch Claude kept. See docs/sampling_strategy_100k_200k.md.

Example:
  python scripts/draw_detector_sample.py --budget 100000 \\
    --out data/samples/detector_sample_100k.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

CUT = pd.Timestamp("2022-11-30", tz="UTC")
FAM_COLS = [
    "P_OPENAI_GIVEN_AI",
    "P_ANTHROPIC_GIVEN_AI",
    "P_GEMINI_GIVEN_AI",
    "P_OTHER_GIVEN_AI",
]


def assign_group(df: pd.DataFrame) -> pd.Series:
    pai = df["P_AI"]
    fam = df[FAM_COLS].idxmax(axis=1)
    return pd.Series(
        np.where(
            pai < 0.5,
            "HUMAN",
            np.where(
                fam == "P_OPENAI_GIVEN_AI",
                "AI-GPT",
                np.where(
                    fam == "P_ANTHROPIC_GIVEN_AI",
                    "AI-CLAUDE",
                    np.where(fam == "P_GEMINI_GIVEN_AI", "AI-GEMINI", "AI-OTHER"),
                ),
            ),
        ),
        index=df.index,
    )


def load_platform(path: Path, platform: str) -> pd.DataFrame:
    cols = [
        "platform",
        "post_id",
        "published_at",
        "P_AI",
        "topic_code",
        "creator_count",
        *FAM_COLS,
    ]
    df = pd.read_csv(path, usecols=cols)
    df["platform"] = platform
    df["published_at"] = pd.to_datetime(df["published_at"], utc=True, errors="coerce")
    df["year"] = df["published_at"].dt.year
    df["year_month"] = df["published_at"].dt.strftime("%Y-%m")
    df["period"] = np.where(df["published_at"] >= CUT, "post", "pre")
    df["group"] = assign_group(df)
    # crude creator key when true creator ids are absent: platform + post_id prefix / creator_count proxy
    df["creator_key"] = (
        df["platform"].astype(str)
        + "::"
        + df["post_id"].astype(str).str.slice(0, 8)
        + "::"
        + df["creator_count"].astype(str)
    )
    return df


def sample_group(
    pool: pd.DataFrame,
    n: int,
    rng: np.random.Generator,
    one_per_creator_month: bool = True,
) -> pd.DataFrame:
    if n <= 0 or pool.empty:
        return pool.iloc[0:0]
    work = pool
    if one_per_creator_month and {"creator_key", "year_month"}.issubset(pool.columns):
        # shuffle then keep first row per creator×month
        work = pool.sample(frac=1.0, random_state=int(rng.integers(0, 1_000_000_000)))
        work = work.drop_duplicates(["creator_key", "year_month"], keep="first")
    if len(work) <= n:
        return work
    return work.sample(n=n, random_state=int(rng.integers(0, 1_000_000_000)))


def allocate_platform(post_budget: int, avail: dict[str, int], oversample_claude: bool) -> dict[str, int]:
    """Allocate a platform's post-launch budget across groups."""
    if oversample_claude:
        # Exhaust Claude; aim ~28% GPT, ~40% HUMAN, rest other/gemini, then fill.
        targets = {
            "AI-CLAUDE": avail.get("AI-CLAUDE", 0),  # take all; may use less than ideal share
            "AI-GPT": int(0.28 * post_budget),
            "HUMAN": int(0.40 * post_budget),
            "AI-OTHER": int(0.07 * post_budget),
            "AI-GEMINI": int(0.03 * post_budget),
        }
        # Claude already "all"; clip others to availability
        for g in ["AI-GPT", "HUMAN", "AI-OTHER", "AI-GEMINI"]:
            targets[g] = min(targets[g], avail.get(g, 0))
        targets["AI-CLAUDE"] = min(targets["AI-CLAUDE"], avail.get("AI-CLAUDE", 0))
    else:
        total_avail = sum(avail.values()) or 1
        targets = {g: int(post_budget * avail.get(g, 0) / total_avail) for g in avail}

    used = sum(targets.values())
    rem = post_budget - used
    for g in ["HUMAN", "AI-GPT", "AI-OTHER", "AI-GEMINI", "AI-CLAUDE"]:
        if rem <= 0:
            break
        room = avail.get(g, 0) - targets.get(g, 0)
        take = min(max(room, 0), rem)
        targets[g] = targets.get(g, 0) + take
        rem -= take
    return targets


def draw_sample(
    df: pd.DataFrame,
    budget: int,
    pre_share: float,
    seed: int,
    oversample_claude: bool,
    one_per_creator_month: bool,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    half = budget // 2
    pre_n_each = int(half * pre_share)
    post_n_each = half - pre_n_each

    parts = []
    rows = []
    for platform in ["medium", "substack"]:
        sub = df[df["platform"] == platform]
        post = sub[sub["period"] == "post"]
        pre = sub[sub["period"] == "pre"]

        avail = post["group"].value_counts().to_dict()
        targets = allocate_platform(post_n_each, avail, oversample_claude)

        for g, n in targets.items():
            chunk = sample_group(post[post["group"] == g], n, rng, one_per_creator_month)
            parts.append(chunk)
            rows.append(
                {
                    "platform": platform,
                    "period": "post",
                    "group": g,
                    "available": avail.get(g, 0),
                    "target": n,
                    "drawn": len(chunk),
                }
            )

        # pre-launch: proportional by group within pre
        pre_avail = pre["group"].value_counts().to_dict()
        pre_targets = allocate_platform(pre_n_each, pre_avail, oversample_claude=False)
        for g, n in pre_targets.items():
            chunk = sample_group(pre[pre["group"] == g], n, rng, one_per_creator_month)
            parts.append(chunk)
            rows.append(
                {
                    "platform": platform,
                    "period": "pre",
                    "group": g,
                    "available": pre_avail.get(g, 0),
                    "target": n,
                    "drawn": len(chunk),
                }
            )

    sample = pd.concat(parts, ignore_index=True)
    # If under budget due to clipping, top up with post-launch HUMAN then GPT
    if len(sample) < budget:
        need = budget - len(sample)
        have = set(zip(sample["platform"], sample["post_id"].astype(str)))
        pool = df[df["period"] == "post"].copy()
        pool = pool[~pool.apply(lambda r: (r["platform"], str(r["post_id"])) in have, axis=1)]
        for g in ["HUMAN", "AI-GPT", "AI-OTHER"]:
            if need <= 0:
                break
            extra = sample_group(pool[pool["group"] == g], need, rng, one_per_creator_month)
            parts.append(extra)
            need -= len(extra)
        sample = pd.concat(parts, ignore_index=True)

    if len(sample) > budget:
        sample = sample.sample(n=budget, random_state=seed)

    report = pd.DataFrame(rows)
    return sample, report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--budget", type=int, default=100_000)
    ap.add_argument("--pre-share", type=float, default=0.10, help="Share of each platform half reserved for pre-launch")
    ap.add_argument("--seed", type=int, default=20261115)
    ap.add_argument("--no-oversample-claude", action="store_true")
    ap.add_argument("--allow-multi-per-creator-month", action="store_true")
    ap.add_argument(
        "--medium-csv",
        type=Path,
        default=Path("medium_analysis_full_annual_50k_scored_with_time.csv"),
    )
    ap.add_argument(
        "--substack-csv",
        type=Path,
        default=Path("substack_analysis_full_annual_50k_scored_with_time.csv"),
    )
    ap.add_argument("--out", type=Path, default=Path("data/samples/detector_sample_100k.csv"))
    args = ap.parse_args()

    df = pd.concat(
        [
            load_platform(args.medium_csv, "medium"),
            load_platform(args.substack_csv, "substack"),
        ],
        ignore_index=True,
    )
    sample, report = draw_sample(
        df,
        budget=args.budget,
        pre_share=args.pre_share,
        seed=args.seed,
        oversample_claude=not args.no_oversample_claude,
        one_per_creator_month=not args.allow_multi_per_creator_month,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    out_cols = [
        "platform",
        "post_id",
        "published_at",
        "year",
        "year_month",
        "period",
        "group",
        "P_AI",
        "topic_code",
        "creator_count",
        "creator_key",
        *FAM_COLS,
    ]
    sample[out_cols].to_csv(args.out, index=False)
    report_path = args.out.with_name(args.out.stem + "_stratum_report.csv")
    report.to_csv(report_path, index=False)

    print(f"wrote {args.out} n={len(sample)}")
    print(f"wrote {report_path}")
    print("\nDrawn by platform × period × group:")
    print(sample.groupby(["platform", "period", "group"]).size().unstack("group").fillna(0).astype(int))
    print("\nStratum report:")
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
