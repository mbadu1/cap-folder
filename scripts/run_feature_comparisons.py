"""Pairwise feature comparisons for HUMAN / AI-CLAUDE / AI-GPT (2025–26).

Comparisons:
  MEDIUM: HUMAN vs ALL AI; HUMAN vs AI-CLAUDE; HUMAN vs AI-GPT; AI-CLAUDE vs AI-GPT
  SUBSTACK: same
  CROSS: SUBSTACK AI-CLAUDE vs MEDIUM AI-CLAUDE; SUBSTACK AI-GPT vs MEDIUM AI-GPT

Guardrails:
  - Rank by residualized Cohen's d (controls: log1p(word_count) + topic dummies)
  - FDR (Benjamini–Hochberg) on Welch p-values of residuals
  - Optional L1 logistic predictive check
  - Dot plots of top ~15 |d| features per comparison
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import cross_val_predict
from sklearn.preprocessing import StandardScaler


META_COLS = {
    "platform", "post_id", "published_date", "year", "year_month", "group",
    "P_AI", "topic_code", "topic_name", "word_count_source", "DETECTOR_TOKENS_USED",
    "text_mode", "tokens_skipped_for_detector", "full_char_len", "analysis_char_len",
    "P_OPENAI_GIVEN_AI", "P_ANTHROPIC_GIVEN_AI",
}

# Do not treat topic one-hots / raw counts as "distinctive content features" for ranking
# (topic is a control). Still keep lex_token_count out of ranking since we control length.
EXCLUDE_FROM_RANK = {
    "lex_token_count", "lex_type_count", "word_count_source", "full_char_len",
    "analysis_char_len", "tokens_skipped_for_detector", "DETECTOR_TOKENS_USED",
    "P_AI", "year", "topic_code",
} | {f"topic_{i}" for i in range(10)}


def load_table(path: Path) -> pd.DataFrame:
    if path.suffix == ".parquet" or path.name.endswith(".parquet"):
        return pd.read_parquet(path)
    if str(path).endswith(".csv.gz"):
        return pd.read_csv(path)
    return pd.read_csv(path)


def feature_columns(df: pd.DataFrame) -> list[str]:
    cols = []
    for c in df.columns:
        if c in META_COLS or c in EXCLUDE_FROM_RANK:
            continue
        if not pd.api.types.is_numeric_dtype(df[c]):
            continue
        cols.append(c)
    return cols


def fdr_bh(pvals: np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    ranked = p[order]
    q = ranked * n / (np.arange(1, n + 1))
    q = np.minimum.accumulate(q[::-1])[::-1]
    q = np.clip(q, 0, 1)
    out = np.empty(n)
    out[order] = q
    return out


def residualize(y: np.ndarray, X: np.ndarray) -> np.ndarray:
    """OLS residuals; y = Xb + e. Adds intercept column."""
    Xd = np.column_stack([np.ones(len(X)), X])
    # ridge-ish for stability when a topic is rare
    beta, *_ = np.linalg.lstsq(Xd, y, rcond=None)
    return y - Xd @ beta


def cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    b = b[np.isfinite(b)]
    if len(a) < 5 or len(b) < 5:
        return float("nan")
    va, vb = a.var(ddof=1), b.var(ddof=1)
    # pooled
    sp = np.sqrt(((len(a) - 1) * va + (len(b) - 1) * vb) / (len(a) + len(b) - 2))
    if sp == 0 or not np.isfinite(sp):
        return 0.0
    return (a.mean() - b.mean()) / sp


def control_matrix(df: pd.DataFrame) -> np.ndarray:
    wc = np.log1p(pd.to_numeric(df["word_count_source"], errors="coerce").fillna(0).to_numpy())
    topics = pd.get_dummies(df["topic_code"].astype(int), prefix="t").to_numpy(dtype=float)
    return np.column_stack([wc, topics])


def compare_groups(df: pd.DataFrame, mask_a: pd.Series, mask_b: pd.Series, feats: list[str], label_a: str, label_b: str) -> pd.DataFrame:
    sub = df.loc[mask_a | mask_b].copy()
    y_group = mask_a.loc[sub.index].astype(int)  # 1 = A
    Xc = control_matrix(sub)
    rows = []
    for f in feats:
        y = pd.to_numeric(sub[f], errors="coerce").to_numpy(dtype=float)
        if np.nanstd(y) < 1e-12:
            continue
        # impute nan with median for residualization
        med = np.nanmedian(y)
        y = np.where(np.isfinite(y), y, med)
        resid = residualize(y, Xc)
        a = resid[y_group.to_numpy() == 1]
        b = resid[y_group.to_numpy() == 0]
        d = cohens_d(a, b)  # A - B
        # Welch on residuals
        if len(a) >= 5 and len(b) >= 5:
            tstat, p = stats.ttest_ind(a, b, equal_var=False)
        else:
            tstat, p = np.nan, np.nan
        rows.append({
            "feature": f,
            "label_a": label_a,
            "label_b": label_b,
            "n_a": int((y_group == 1).sum()),
            "n_b": int((y_group == 0).sum()),
            "mean_a_raw": float(sub.loc[y_group == 1, f].mean()),
            "mean_b_raw": float(sub.loc[y_group == 0, f].mean()),
            "cohens_d_resid": float(d),
            "t_resid": float(tstat) if tstat == tstat else np.nan,
            "p_resid": float(p) if p == p else np.nan,
        })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["q_fdr"] = fdr_bh(out["p_resid"].fillna(1.0).to_numpy())
    out["abs_d"] = out["cohens_d_resid"].abs()
    out = out.sort_values("abs_d", ascending=False).reset_index(drop=True)
    return out


def l1_check(df: pd.DataFrame, mask_a: pd.Series, mask_b: pd.Series, feats: list[str]) -> dict:
    sub = df.loc[mask_a | mask_b].copy()
    y = mask_a.loc[sub.index].astype(int).to_numpy()
    X = sub[feats].apply(pd.to_numeric, errors="coerce")
    X = X.fillna(X.median(numeric_only=True)).to_numpy(dtype=float)
    # append controls
    Xc = control_matrix(sub)
    X = np.column_stack([X, Xc])
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    clf = LogisticRegression(
        penalty="l1", solver="saga", C=0.2, max_iter=4000, n_jobs=-1,
    )
    try:
        prob = cross_val_predict(clf, Xs, y, cv=3, method="predict_proba")[:, 1]
        auc = float(roc_auc_score(y, prob))
    except Exception as e:
        return {"auc": None, "error": str(e)}
    clf.fit(Xs, y)
    coefs = clf.coef_.ravel()[: len(feats)]
    top_idx = np.argsort(np.abs(coefs))[::-1][:15]
    top = [{"feature": feats[i], "coef": float(coefs[i])} for i in top_idx if abs(coefs[i]) > 1e-8]
    return {"auc": auc, "top_l1": top, "n": int(len(y))}


def dot_plot(res: pd.DataFrame, title: str, out_path: Path, top_n: int = 15):
    top = res.head(top_n).iloc[::-1].copy()
    fig, ax = plt.subplots(figsize=(8, 6))
    colors = ["#c45c26" if d > 0 else "#1b3a4b" for d in top["cohens_d_resid"]]
    ax.scatter(top["cohens_d_resid"], range(len(top)), c=colors, s=60)
    ax.axvline(0, color="#888", lw=1)
    ax.set_yticks(range(len(top)))
    ax.set_yticklabels(top["feature"])
    ax.set_xlabel(f"Cohen's d residualized ({res.iloc[0]['label_a']} − {res.iloc[0]['label_b']})")
    ax.set_title(title)
    # star FDR
    for i, (_, row) in enumerate(top.iterrows()):
        if row["q_fdr"] < 0.05:
            ax.text(row["cohens_d_resid"], i, " *", va="center", fontsize=10)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def takeaway_paragraph(name: str, res: pd.DataFrame, direction_note: str) -> str:
    top = res.head(8)
    bits = []
    for _, r in top.iterrows():
        higher = r["label_a"] if r["cohens_d_resid"] > 0 else r["label_b"]
        bits.append(f"{r['feature']} (d={r['cohens_d_resid']:+.2f}, higher in {higher})")
    return (
        f"{name}: after residualizing on length and topic, the largest |d| features are "
        + "; ".join(bits[:6])
        + ". "
        + direction_note
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--features", type=Path, default=Path("data/features/features_2025_26.parquet"))
    ap.add_argument("--out-dir", type=Path, default=Path("outputs/feature_comparisons"))
    ap.add_argument("--top-n", type=int, default=50, help="Top features by |d| for plots and story tables")
    ap.add_argument("--plot-n", type=int, default=15, help="How many features to show on the dot plot")
    ap.add_argument("--skip-l1", action="store_true")
    args = ap.parse_args()

    df = load_table(args.features)
    # keep beyond-window rows when possible, but don't drop the shorter ones
    feats = feature_columns(df)
    print(f"loaded {df.shape}, ranking on {len(feats)} features")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "plots").mkdir(exist_ok=True)

    comparisons = []
    for platform in ["medium", "substack"]:
        base = df["platform"] == platform
        human = base & (df["group"] == "HUMAN")
        all_ai = base & df["group"].str.startswith("AI-")
        claude = base & (df["group"] == "AI-CLAUDE")
        gpt = base & (df["group"] == "AI-GPT")
        comparisons.extend([
            (f"{platform}_HUMAN_vs_ALL_AI", human, all_ai, "HUMAN", "ALL_AI"),
            (f"{platform}_HUMAN_vs_AI_CLAUDE", human, claude, "HUMAN", "AI-CLAUDE"),
            (f"{platform}_HUMAN_vs_AI_GPT", human, gpt, "HUMAN", "AI-GPT"),
            (f"{platform}_AI_CLAUDE_vs_AI_GPT", claude, gpt, "AI-CLAUDE", "AI-GPT"),
        ])
    comparisons.extend([
        ("cross_SUBSTACK_CLAUDE_vs_MEDIUM_CLAUDE",
         (df["platform"] == "substack") & (df["group"] == "AI-CLAUDE"),
         (df["platform"] == "medium") & (df["group"] == "AI-CLAUDE"),
         "SUBSTACK_AI-CLAUDE", "MEDIUM_AI-CLAUDE"),
        ("cross_SUBSTACK_GPT_vs_MEDIUM_GPT",
         (df["platform"] == "substack") & (df["group"] == "AI-GPT"),
         (df["platform"] == "medium") & (df["group"] == "AI-GPT"),
         "SUBSTACK_AI-GPT", "MEDIUM_AI-GPT"),
    ])

    summaries = []
    takeaways = []
    l1_results = {}

    for name, mask_a, mask_b, la, lb in comparisons:
        print(f"running {name}: n_a={(mask_a).sum()}, n_b={(mask_b).sum()}", flush=True)
        if mask_a.sum() < 30 or mask_b.sum() < 30:
            print(f"  skip (too few)")
            continue
        res = compare_groups(df, mask_a, mask_b, feats, la, lb)
        res_path = args.out_dir / f"{name}.csv"
        res.to_csv(res_path, index=False)
        # Story table: top-N by |d| among FDR-significant (fall back to top-N overall)
        sig = res[res["q_fdr"] < 0.05]
        story = (sig if len(sig) else res).head(args.top_n).copy()
        story_path = args.out_dir / f"{name}_top{args.top_n}_story.csv"
        story.to_csv(story_path, index=False)
        plot_path = args.out_dir / "plots" / f"{name}_top{args.plot_n}.png"
        dot_plot(res, name.replace("_", " "), plot_path, top_n=args.plot_n)
        takeaways.append(takeaway_paragraph(name, res, f"Positive d ⇒ higher in {la} than {lb}."))
        summaries.append({
            "comparison": name,
            "n_a": int(mask_a.sum()),
            "n_b": int(mask_b.sum()),
            "top_feature": res.iloc[0]["feature"],
            "top_d": float(res.iloc[0]["cohens_d_resid"]),
            "n_sig_fdr05": int((res["q_fdr"] < 0.05).sum()),
            "n_story_top": int(len(story)),
            "csv": str(res_path),
            "story_csv": str(story_path),
            "plot": str(plot_path),
        })
        if not args.skip_l1:
            l1_results[name] = l1_check(df, mask_a, mask_b, feats)

    # write takeaways
    take_path = args.out_dir / "takeaways.md"
    lines = ["# Feature comparison takeaways (2025–26)\n",
             "Effect sizes are Cohen's d on residuals after controlling for log word count and topic.\n",
             "Stars on plots mark FDR q < 0.05.\n"]
    for t in takeaways:
        lines.append(f"- {t}\n")
    # short overall
    lines.append("\n## Short overall read\n")
    lines.append(
        "We ranked features by residualized effect size (not raw p-values) within a fixed 2025–26 window, "
        "focusing on HUMAN vs AI and Claude vs GPT. Empath / MFT / POS–NER differences that survive length and "
        "topic controls are the ones to treat as distinctive; L1 logistic AUCs (if present below) are only a "
        "predictive sanity check because features are highly correlated.\n"
    )
    take_path.write_text("".join(lines))

    meta = {"summaries": summaries, "l1": l1_results, "n_features_ranked": len(feats)}
    (args.out_dir / "summary.json").write_text(json.dumps(meta, indent=2))
    print(f"wrote {take_path}")
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
