"""Draw a stratified post sample for a new detector run from a scrape frame.

IMPORTANT
- Frame = full scraped corpus (or a manifest of it), NOT the old 700k scored sample.
- Do NOT stratify on AI family / P_AI / HUMAN-GPT-Claude labels (unknown before scoring).
- Stratify on platform × time (year), optional topic, with creator×month capping.

Frame CSV required columns:
  platform, post_id, published_at, creator_id
Optional:
  topic_code  (or topic / tag)
  year        (else derived from published_at)

Example:
  python scripts/draw_detector_sample.py \\
    --frame data/scrape_frame.csv \\
    --budget 100000 \\
    --out data/samples/detector_sample_100k.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

CUT = pd.Timestamp("2022-11-30", tz="UTC")

# Columns that must never drive sampling (even if present on a merged frame)
FORBIDDEN_STRATA = {
    "P_AI",
    "P_HUMAN",
    "group",
    "P_OPENAI",
    "P_ANTHROPIC",
    "P_GEMINI",
    "P_OTHER",
    "P_OPENAI_GIVEN_AI",
    "P_ANTHROPIC_GIVEN_AI",
    "P_GEMINI_GIVEN_AI",
    "P_OTHER_GIVEN_AI",
    "PREDICTION",
    "PREDICTION_SCORE",
}


def prepare_frame(df: pd.DataFrame) -> pd.DataFrame:
    need = {"platform", "post_id", "published_at", "creator_id"}
    missing = need - set(df.columns)
    if missing:
        raise ValueError(f"frame missing columns: {sorted(missing)}")

    out = df.copy()
    out["platform"] = out["platform"].astype(str).str.lower()
    out["post_id"] = out["post_id"].astype(str)
    out["creator_id"] = out["creator_id"].astype(str)
    out["published_at"] = pd.to_datetime(out["published_at"], utc=True, errors="coerce")
    if out["published_at"].isna().any():
        bad = int(out["published_at"].isna().sum())
        raise ValueError(f"{bad} rows have invalid published_at")

    if "year" not in out.columns:
        out["year"] = out["published_at"].dt.year
    out["year_month"] = out["published_at"].dt.strftime("%Y-%m")
    out["period"] = np.where(out["published_at"] >= CUT, "post", "pre")

    if "topic_code" not in out.columns:
        if "topic" in out.columns:
            out["topic_code"] = out["topic"].astype(str)
        else:
            out["topic_code"] = "NA"

    # Drop forbidden columns from any accidental merge so they cannot be used later
    drop = [c for c in out.columns if c in FORBIDDEN_STRATA]
    if drop:
        out = out.drop(columns=drop)
    return out


def sample_cell(
    pool: pd.DataFrame,
    n: int,
    rng: np.random.Generator,
    one_per_creator_month: bool,
) -> pd.DataFrame:
    if n <= 0 or pool.empty:
        return pool.iloc[0:0]
    work = pool
    if one_per_creator_month:
        work = pool.sample(frac=1.0, random_state=int(rng.integers(0, 1_000_000_000)))
        work = work.drop_duplicates(["creator_id", "year_month"], keep="first")
    if len(work) <= n:
        return work
    return work.sample(n=n, random_state=int(rng.integers(0, 1_000_000_000)))


def allocate_cells(
    counts: pd.Series,
    budget: int,
    min_per_cell: int = 0,
) -> dict:
    """Proportional allocation with optional floors; leftover by largest remainders."""
    cells = list(counts.index)
    avail = counts.astype(int).to_dict()
    if not cells or budget <= 0:
        return {}

    # start with floors where possible
    targets = {c: min(avail[c], min_per_cell) for c in cells}
    used = sum(targets.values())
    rem = max(budget - used, 0)

    weights = np.array([avail[c] for c in cells], dtype=float)
    if weights.sum() <= 0:
        return targets
    raw = rem * weights / weights.sum()
    base = np.floor(raw).astype(int)
    for c, b in zip(cells, base):
        targets[c] = min(avail[c], targets[c] + int(b))
    rem2 = budget - sum(targets.values())
    frac_order = np.argsort(-(raw - base))
    for i in frac_order:
        if rem2 <= 0:
            break
        c = cells[i]
        if targets[c] < avail[c]:
            targets[c] += 1
            rem2 -= 1
    # if still short because of availability, leave short; caller may top up
    return targets


def draw_sample(
    frame: pd.DataFrame,
    budget: int,
    pre_share: float,
    seed: int,
    one_per_creator_month: bool,
    medium_share: float,
    use_topic: bool,
    min_per_year_cell: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    n_medium = int(round(budget * medium_share))
    n_substack = budget - n_medium

    parts = []
    report_rows = []

    for platform, plat_budget in [("medium", n_medium), ("substack", n_substack)]:
        sub = frame[frame["platform"] == platform]
        if sub.empty:
            raise ValueError(f"no rows for platform={platform}")

        pre_n = int(round(plat_budget * pre_share))
        post_n = plat_budget - pre_n

        for period, period_budget in [("pre", pre_n), ("post", post_n)]:
            pool = sub[sub["period"] == period]
            if period_budget <= 0:
                continue
            if pool.empty:
                report_rows.append(
                    {
                        "platform": platform,
                        "period": period,
                        "year": None,
                        "topic_code": None,
                        "available": 0,
                        "target": period_budget,
                        "drawn": 0,
                        "note": "empty period pool",
                    }
                )
                continue

            if use_topic and pool["topic_code"].nunique() > 1:
                key = ["year", "topic_code"]
            else:
                key = ["year"]

            counts = pool.groupby(key).size()
            targets = allocate_cells(counts, period_budget, min_per_cell=min_per_year_cell)

            drawn_period = []
            for cell, n in targets.items():
                if isinstance(cell, tuple):
                    mask = np.ones(len(pool), dtype=bool)
                    for col, val in zip(key, cell):
                        mask &= (pool[col] == val).to_numpy()
                    cell_pool = pool.loc[mask]
                    year_val, topic_val = (cell[0], cell[1] if len(cell) > 1 else "NA")
                else:
                    cell_pool = pool[pool[key[0]] == cell]
                    year_val, topic_val = cell, "NA"

                chunk = sample_cell(cell_pool, n, rng, one_per_creator_month)
                drawn_period.append(chunk)
                report_rows.append(
                    {
                        "platform": platform,
                        "period": period,
                        "year": year_val,
                        "topic_code": topic_val,
                        "available": len(cell_pool),
                        "target": n,
                        "drawn": len(chunk),
                        "note": "",
                    }
                )

            period_sample = pd.concat(drawn_period, ignore_index=True) if drawn_period else pool.iloc[0:0]
            # top up within period if creator-cap / thin cells left us short
            if len(period_sample) < period_budget:
                need = period_budget - len(period_sample)
                have = set(period_sample["post_id"])
                leftover = pool[~pool["post_id"].isin(have)]
                extra = sample_cell(leftover, need, rng, one_per_creator_month)
                period_sample = pd.concat([period_sample, extra], ignore_index=True)
                report_rows.append(
                    {
                        "platform": platform,
                        "period": period,
                        "year": "TOPUP",
                        "topic_code": "TOPUP",
                        "available": len(leftover),
                        "target": need,
                        "drawn": len(extra),
                        "note": "period top-up",
                    }
                )

            if len(period_sample) > period_budget:
                period_sample = period_sample.sample(
                    n=period_budget, random_state=int(rng.integers(0, 1_000_000_000))
                )
            parts.append(period_sample)

    sample = pd.concat(parts, ignore_index=True)
    if len(sample) > budget:
        sample = sample.sample(n=budget, random_state=seed)
    report = pd.DataFrame(report_rows)
    return sample, report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--frame",
        type=Path,
        required=True,
        help="CSV/parquet scrape frame with platform, post_id, published_at, creator_id",
    )
    ap.add_argument("--budget", type=int, default=100_000)
    ap.add_argument("--pre-share", type=float, default=0.10, help="Share of each platform budget reserved for pre-ChatGPT")
    ap.add_argument("--medium-share", type=float, default=0.50, help="Share of total budget for Medium")
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--allow-multi-per-creator-month", action="store_true")
    ap.add_argument("--use-topic", action="store_true", help="Also stratify on topic_code/topic if present")
    ap.add_argument("--min-per-year-cell", type=int, default=0)
    ap.add_argument("--out", type=Path, default=Path("data/samples/detector_sample_100k.csv"))
    args = ap.parse_args()

    if args.frame.suffix == ".parquet":
        frame = pd.read_parquet(args.frame)
    else:
        frame = pd.read_csv(args.frame)

    frame = prepare_frame(frame)
    print(
        f"frame n={len(frame):,} platforms={sorted(frame.platform.unique())} "
        f"years={sorted(frame.year.unique())}"
    )

    sample, report = draw_sample(
        frame,
        budget=args.budget,
        pre_share=args.pre_share,
        seed=args.seed,
        one_per_creator_month=not args.allow_multi_per_creator_month,
        medium_share=args.medium_share,
        use_topic=args.use_topic,
        min_per_year_cell=args.min_per_year_cell,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    keep = [
        c
        for c in [
            "platform",
            "post_id",
            "creator_id",
            "published_at",
            "year",
            "year_month",
            "period",
            "topic_code",
        ]
        if c in sample.columns
    ]
    sample[keep].to_csv(args.out, index=False)
    report_path = args.out.with_name(args.out.stem + "_stratum_report.csv")
    report.to_csv(report_path, index=False)

    print(f"wrote {args.out} n={len(sample)}")
    print(f"wrote {report_path}")
    print("\nDrawn by platform × period × year:")
    print(sample.groupby(["platform", "period", "year"]).size().unstack("year").fillna(0).astype(int))


if __name__ == "__main__":
    main()
