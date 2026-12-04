"""Draw the nested pilot / 100k / 200k sample for new-detector scoring.

Matches Zherui's Dec 3 plan:
  - Frame = full eligible scrape (NOT the old 700k scored release)
  - Strata = platform × publication month (NO AI-family labels)
  - Per platform: 20% pre-launch; post-launch tilted to 2025–26
  - Within month: proportional to eligible N (largest remainder)
  - Rank by SHA256(capstone-analysis-annual-v1 + NUL + platform + NUL + post_id)
  - Waves nest: pilot (first 10% of each month quota) ⊂ 100k ⊂ 200k
  - weight = N_month / n_month

Frame columns required: platform, post_id, published_at
Optional: creator_id (passed through only)

Example:
  python scripts/draw_detector_sample.py \\
    --frame path/to/eligible_posts.csv \\
    --budget 100000 \\
    --out data/samples/selection_100k.csv
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HASH_SALT = "capstone-analysis-annual-v1"
NUL = "\x00"
CUT = pd.Timestamp("2022-11-30", tz="UTC")
END = pd.Timestamp("2026-09-17", tz="UTC")
START = pd.Timestamp("2020-01-01", tz="UTC")

# Per-platform quotas at budget=100_000 (50k each). 200k doubles these.
PERIOD_QUOTAS_100K = {
    "pre": 10_000,          # Jan 2020 – Nov 29, 2022
    "post_2022_2023": 8_000,  # Nov 30, 2022 – Dec 2023
    "y2024": 8_000,
    "y2025": 12_000,
    "y2026": 12_000,
}

FORBIDDEN = {
    "P_AI", "P_HUMAN", "group", "PREDICTION", "PREDICTION_SCORE",
    "P_OPENAI", "P_ANTHROPIC", "P_GEMINI", "P_OTHER",
    "P_OPENAI_GIVEN_AI", "P_ANTHROPIC_GIVEN_AI", "P_GEMINI_GIVEN_AI", "P_OTHER_GIVEN_AI",
}


def period_label(ts: pd.Timestamp) -> str:
    if ts < CUT:
        return "pre"
    if ts.year <= 2023:
        return "post_2022_2023"
    if ts.year == 2024:
        return "y2024"
    if ts.year == 2025:
        return "y2025"
    return "y2026"


def post_hash(platform: str, post_id: str) -> str:
    payload = f"{HASH_SALT}{NUL}{platform}{NUL}{post_id}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def largest_remainder(counts: dict[str, int], budget: int) -> dict[str, int]:
    months = list(counts.keys())
    total = sum(counts.values()) or 1
    raw = {m: budget * counts[m] / total for m in months}
    base = {m: int(np.floor(raw[m])) for m in months}
    rem = budget - sum(base.values())
    order = sorted(months, key=lambda m: (raw[m] - base[m], m), reverse=True)
    for m in order:
        if rem <= 0:
            break
        if base[m] < counts[m]:
            base[m] += 1
            rem -= 1
    # clip to availability
    for m in months:
        base[m] = min(base[m], counts[m])
    # if still short, add where room remains
    rem = budget - sum(base.values())
    for m in order:
        if rem <= 0:
            break
        room = counts[m] - base[m]
        if room > 0:
            take = min(room, rem)
            base[m] += take
            rem -= take
    return base


def prepare_frame(df: pd.DataFrame) -> pd.DataFrame:
    need = {"platform", "post_id", "published_at"}
    missing = need - set(df.columns)
    if missing:
        raise ValueError(f"frame missing columns: {sorted(missing)}")

    out = df.copy()
    drop = [c for c in out.columns if c in FORBIDDEN]
    if drop:
        out = out.drop(columns=drop)

    out["platform"] = out["platform"].astype(str).str.lower().str.strip()
    out["post_id"] = out["post_id"].astype(str)
    out["published_at"] = pd.to_datetime(out["published_at"], utc=True, errors="coerce")
    out = out.dropna(subset=["published_at"])
    out = out[(out["published_at"] >= START) & (out["published_at"] <= END)]
    out["month"] = out["published_at"].dt.strftime("%Y-%m")
    out["period"] = out["published_at"].map(period_label)
    if "creator_id" not in out.columns:
        out["creator_id"] = ""
    # dedupe
    out = out.drop_duplicates(["platform", "post_id"], keep="first")
    return out


def assign_quotas(frame: pd.DataFrame, budget: int) -> pd.DataFrame:
    """Return platform-month rows with target n for this budget."""
    scale = budget / 100_000
    rows = []
    for platform in ["medium", "substack"]:
        sub = frame[frame["platform"] == platform]
        for period, base_q in PERIOD_QUOTAS_100K.items():
            period_budget = int(round(base_q * scale))
            pool = sub[sub["period"] == period]
            counts = pool.groupby("month").size().to_dict()
            if not counts:
                continue
            month_n = largest_remainder(counts, period_budget)
            for month, n in sorted(month_n.items()):
                rows.append(
                    {
                        "platform": platform,
                        "period": period,
                        "month": month,
                        "eligible_N": int(counts[month]),
                        "quota_n": int(n),
                    }
                )
    return pd.DataFrame(rows)


def draw(
    frame: pd.DataFrame,
    quotas: pd.DataFrame,
    budget: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    pieces = []
    frame_counts = (
        frame.groupby(["platform", "month"], as_index=False)
        .size()
        .rename(columns={"size": "eligible_N"})
    )

    for _, q in quotas.iterrows():
        pool = frame[(frame["platform"] == q["platform"]) & (frame["month"] == q["month"])].copy()
        if pool.empty or q["quota_n"] <= 0:
            continue
        pool["rank_hash"] = [
            post_hash(p, i) for p, i in zip(pool["platform"], pool["post_id"])
        ]
        pool = pool.sort_values(["rank_hash", "post_id"], kind="mergesort").reset_index(drop=True)
        pool["rank"] = np.arange(1, len(pool) + 1)

        n100 = int(q["quota_n"])
        # At budget 100k, quota_n is the 100k month target.
        # Pilot = first 10% of that target; expansion adds another full target beyond 100k.
        # When --budget 200000, quotas are already doubled: treat half as 100k tier.
        if budget >= 200_000:
            n_main = n100 // 2  # 100k-equivalent month quota
            n_expand = n100     # full 200k month take
        else:
            n_main = n100
            n_expand = n100  # not used for selection length when budget=100k

        n_pilot = max(1, int(round(0.10 * n_main))) if n_main >= 10 else max(0, n_main // 10)
        n_take = n_expand if budget >= 200_000 else n_main
        n_take = min(n_take, len(pool))

        take = pool.iloc[:n_take].copy()
        take["eligible_N"] = int(q["eligible_N"])
        take["quota_100k_n"] = int(n_main)
        take["selected_n"] = int(n_take)
        take["inclusion_prob"] = take["selected_n"] / take["eligible_N"]
        take["weight"] = take["eligible_N"] / take["selected_n"]

        def wave(rank: int) -> str:
            if rank <= n_pilot:
                return "pilot"
            if rank <= n_main:
                return "main"
            return "expansion"

        take["wave"] = take["rank"].map(wave)
        pieces.append(take)

    selection = pd.concat(pieces, ignore_index=True) if pieces else frame.iloc[0:0]
    return selection, frame_counts


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--frame", type=Path, required=True, help="Eligible scrape frame CSV/parquet")
    ap.add_argument("--budget", type=int, default=100_000, choices=[100_000, 200_000])
    ap.add_argument("--out", type=Path, default=Path("data/samples/selection.csv"))
    ap.add_argument("--frame-counts-out", type=Path, default=None)
    args = ap.parse_args()

    if args.frame.suffix == ".parquet":
        raw = pd.read_parquet(args.frame)
    else:
        raw = pd.read_csv(args.frame)

    frame = prepare_frame(raw)
    print(
        f"eligible frame n={len(frame):,} "
        f"medium={((frame.platform=='medium')).sum():,} "
        f"substack={((frame.platform=='substack')).sum():,}"
    )

    quotas = assign_quotas(frame, args.budget)
    selection, frame_counts = draw(frame, quotas, args.budget)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    cols = [
        "platform", "post_id", "published_at", "month", "period", "creator_id",
        "rank", "rank_hash", "wave", "eligible_N", "quota_100k_n", "selected_n",
        "inclusion_prob", "weight",
    ]
    cols = [c for c in cols if c in selection.columns]
    selection[cols].to_csv(args.out, index=False)

    fc_out = args.frame_counts_out or args.out.with_name("frame_counts.csv")
    # enrich frame counts with period
    fc = frame.groupby(["platform", "month", "period"], as_index=False).size().rename(columns={"size": "eligible_N"})
    fc.to_csv(fc_out, index=False)

    quotas_out = args.out.with_name(args.out.stem + "_quotas.csv")
    quotas.to_csv(quotas_out, index=False)

    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "budget": args.budget,
        "hash_salt": HASH_SALT,
        "frame_path": str(args.frame),
        "frame_n": int(len(frame)),
        "selected_n": int(len(selection)),
        "wave_counts": selection["wave"].value_counts().to_dict() if len(selection) else {},
        "period_quotas_100k": PERIOD_QUOTAS_100K,
        "cut": str(CUT),
        "window": [str(START.date()), str(END.date())],
        "note": "Old detector labels are never used in selection.",
    }
    man_out = args.out.with_name(args.out.stem + "_manifest.json")
    man_out.write_text(json.dumps(manifest, indent=2))

    print(f"wrote {args.out} n={len(selection)}")
    print(f"wrote {fc_out}")
    print(f"wrote {quotas_out}")
    print(f"wrote {man_out}")
    if len(selection):
        print("\nwaves:")
        print(selection["wave"].value_counts())
        print("\nplatform × period:")
        print(selection.groupby(["platform", "period"]).size().unstack("period").fillna(0).astype(int))


if __name__ == "__main__":
    main()
