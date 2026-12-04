"""Build a combined higher-order feature table for 2025–26 posts.

Focus groups (from detector scores):
  HUMAN, AI-GPT (OpenAI given AI), AI-CLAUDE (Anthropic given AI), AI-OTHER

Feature families:
  - meta / controls: platform, post_id, dates, P_AI, group, topic, word counts
  - lexical (from text used for scoring): token/type/ttr/entropy/hapax/...
  - Empath categories (~194; LIWC-style free alternative)
  - MFT: eMFD foundation probabilities + MFD 2.0 vice/virtue rates
  - style: POS tag rates + NER type rates (spaCy)
  - topic one-hots

Text used for features prefers the article *tail beyond DETECTOR_TOKENS_USED*
so we are not only rediscovering the detector window. Falls back to full text
when the body is shorter than that window (flagged).

Usage:
  python scripts/build_higher_order_features.py \\
    --medium-zip ~/Downloads/medium_main_text_2026-11-05.zip \\
    --substack-zip ~/Downloads/substack_main_text_2026-11-05.zip \\
    --out data/features/features_2025_26.parquet
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

TOKEN_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")

TOPIC_NAMES = {
    0: "Unknown recorded creator-year topic",
    1: "Arts, culture, media and design",
    2: "Business, finance and economics",
    3: "Health, family and personal life",
    4: "Lifestyle, food, travel, home and leisure",
    5: "Literature and creative writing",
    6: "Politics and current affairs",
    7: "Society, history and ideas",
    8: "Technology, science, education and environment",
    9: "Multiple recorded creator-year topics",
}

POS_KEEP = ["ADJ", "ADP", "ADV", "AUX", "CCONJ", "DET", "NOUN", "PRON", "PROPN", "VERB", "NUM", "PART", "SCONJ"]
NER_KEEP = ["PERSON", "ORG", "GPE", "LOC", "DATE", "MONEY", "PERCENT", "NORP", "EVENT", "PRODUCT", "WORK_OF_ART"]


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text or "")]


def lexical_features(tokens: list[str]) -> dict:
    n = len(tokens)
    if n == 0:
        return {
            "lex_token_count": 0,
            "lex_type_count": 0,
            "lex_ttr": 0.0,
            "lex_entropy": 0.0,
            "lex_entropy_norm": 0.0,
            "lex_hapax_rate": 0.0,
            "lex_mean_token_len": 0.0,
        }
    counts = Counter(tokens)
    v = len(counts)
    ent = 0.0
    hap = 0
    for c in counts.values():
        p = c / n
        ent -= p * math.log2(p)
        if c == 1:
            hap += 1
    return {
        "lex_token_count": n,
        "lex_type_count": v,
        "lex_ttr": v / n,
        "lex_entropy": ent,
        "lex_entropy_norm": (ent / math.log2(v)) if v > 1 else 0.0,
        "lex_hapax_rate": hap / v,
        "lex_mean_token_len": sum(len(t) for t in tokens) / n,
    }


def load_mfd2(path: Path) -> dict[str, str]:
    """word -> category name (e.g. care.virtue)."""
    cats: dict[int, str] = {}
    word2cat: dict[str, str] = {}
    section = None
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        if line == "%":
            section = "cats" if section is None else "words"
            continue
        if section == "cats":
            num, name = line.split("\t", 1)
            cats[int(num)] = name
        elif section == "words":
            parts = line.split("\t")
            if len(parts) >= 2:
                word2cat[parts[0].lower()] = cats[int(parts[1])]
    return word2cat


def load_emfd(path: Path) -> dict[str, dict[str, float]]:
    df = pd.read_csv(path)
    out = {}
    foundations = ["care", "fairness", "loyalty", "authority", "sanctity"]
    for _, row in df.iterrows():
        w = str(row["word"]).lower()
        out[w] = {f: float(row[f"{f}_p"]) for f in foundations}
    return out


def mfd2_features(tokens: list[str], word2cat: dict[str, str]) -> dict:
    n = max(len(tokens), 1)
    counts = Counter()
    for t in tokens:
        cat = word2cat.get(t)
        if cat:
            counts[cat] += 1
    # fixed set of 10 categories
    names = [
        "care.virtue", "care.vice", "fairness.virtue", "fairness.vice",
        "loyalty.virtue", "loyalty.vice", "authority.virtue", "authority.vice",
        "sanctity.virtue", "sanctity.vice",
    ]
    feats = {f"mfd2_{c.replace('.', '_')}": counts.get(c, 0) / n for c in names}
    feats["mfd2_total_rate"] = sum(counts.values()) / n
    # foundation totals
    for f in ["care", "fairness", "loyalty", "authority", "sanctity"]:
        feats[f"mfd2_{f}"] = feats[f"mfd2_{f}_virtue"] + feats[f"mfd2_{f}_vice"]
    return feats


def emfd_features(tokens: list[str], emfd: dict[str, dict[str, float]]) -> dict:
    n = max(len(tokens), 1)
    foundations = ["care", "fairness", "loyalty", "authority", "sanctity"]
    acc = {f: 0.0 for f in foundations}
    hits = 0
    for t in tokens:
        probs = emfd.get(t)
        if not probs:
            continue
        hits += 1
        for f in foundations:
            acc[f] += probs[f]
    feats = {f"emfd_{f}": acc[f] / n for f in foundations}
    feats["emfd_moral_load"] = sum(acc.values()) / n
    feats["emfd_hit_rate"] = hits / n
    return feats


def analysis_text(full: str, detector_tokens: float | None) -> tuple[str, str, int]:
    """Return (text_for_features, mode, n_skipped_tokens)."""
    words = (full or "").split()
    total = len(words)
    if detector_tokens is None or not (detector_tokens == detector_tokens):
        return full or "", "full_no_detector_tokens", 0
    det = int(max(0, detector_tokens))
    if total > det + 20:  # need some leftover
        return " ".join(words[det:]), "beyond_detector_window", det
    return full or "", "full_shorter_than_window", det


def assign_group(p_ai: float, given: dict[str, float]) -> str:
    if not (p_ai == p_ai) or p_ai < 0.5:
        return "HUMAN"
    # argmax among AI families
    key = max(given, key=given.get)
    if key == "P_OPENAI_GIVEN_AI":
        return "AI-GPT"
    if key == "P_ANTHROPIC_GIVEN_AI":
        return "AI-CLAUDE"
    if key == "P_GEMINI_GIVEN_AI":
        return "AI-GEMINI"
    return "AI-OTHER"


def find_member(names: list[str], suffix: str) -> str:
    hits = [n for n in names if n.endswith(suffix)]
    if len(hits) != 1:
        raise ValueError(f"expected one {suffix}, found {hits}")
    return hits[0]


def _empath_from_tokens(tokens: list[str], word_to_cats: dict[str, list[str]], cats: list[str]) -> dict:
    """Faster Empath-like rates: count lexicon hits / n_tokens (normalized)."""
    n = max(len(tokens), 1)
    counts = {c: 0 for c in cats}
    for t in tokens:
        for c in word_to_cats.get(t, ()):
            counts[c] += 1
    return {f"empath_{c}": counts[c] / n for c in cats}


def process_platform(
    archive: Path,
    year_min: int,
    year_max: int,
    empath_cats: list[str],
    word_to_cats: dict[str, list[str]],
    mfd2_map: dict[str, str],
    emfd_map: dict,
    nlp,
    max_per_group: int = 5000,
) -> list[dict]:
    import random
    rng = random.Random(0)
    csv.field_size_limit(sys.maxsize)
    rows_out: list[dict] = []
    with zipfile.ZipFile(archive) as zf:
        manifest_name = find_member(zf.namelist(), "/manifest.json")
        manifest = json.loads(zf.read(manifest_name))
        prefix = manifest_name.rsplit("/", 1)[0] + "/"
        text_name = prefix + "main_text.jsonl"
        scored_name = prefix + manifest["scored_csv"]

        scores: dict[tuple[str, str], dict] = {}
        with zf.open(scored_name) as fh:
            reader = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig", newline=""))
            for row in reader:
                pub = (row.get("published_at") or row.get("published_date") or "")[:10]
                year = int(pub[:4]) if pub[:4].isdigit() else None
                if year is None or year < year_min or year > year_max:
                    continue
                key = (row["platform"], str(row["post_id"]))
                try:
                    p_ai = float(row["P_AI"])
                except (TypeError, ValueError):
                    p_ai = float("nan")
                given = {}
                for g in ["P_OPENAI_GIVEN_AI", "P_ANTHROPIC_GIVEN_AI", "P_GEMINI_GIVEN_AI", "P_OTHER_GIVEN_AI"]:
                    try:
                        given[g] = float(row.get(g, 0) or 0)
                    except (TypeError, ValueError):
                        given[g] = 0.0
                try:
                    det = float(row.get("DETECTOR_TOKENS_USED") or float("nan"))
                except (TypeError, ValueError):
                    det = float("nan")
                try:
                    topic = int(float(row.get("topic_code", 0)))
                except (TypeError, ValueError):
                    topic = 0
                try:
                    wc = float(row.get("word_count_source") or float("nan"))
                except (TypeError, ValueError):
                    wc = float("nan")
                scores[key] = {
                    "published_date": pub,
                    "year": year,
                    "year_month": pub[:7],
                    "P_AI": p_ai,
                    "group": assign_group(p_ai, given),
                    "topic_code": topic,
                    "topic_name": TOPIC_NAMES.get(topic, str(topic)),
                    "word_count_source": wc,
                    "DETECTOR_TOKENS_USED": det,
                    "P_OPENAI_GIVEN_AI": given["P_OPENAI_GIVEN_AI"],
                    "P_ANTHROPIC_GIVEN_AI": given["P_ANTHROPIC_GIVEN_AI"],
                }

        # stratified key subset
        by_group: dict[str, list] = {}
        for k, sc in scores.items():
            by_group.setdefault(sc["group"], []).append(k)
        keep_keys: set[tuple[str, str]] = set()
        for g, keys in by_group.items():
            if max_per_group and len(keys) > max_per_group:
                keys = rng.sample(keys, max_per_group)
            keep_keys.update(keys)
            print(f"  group {g}: keep {len(keys):,} / available {len(by_group[g]):,}", flush=True)

        print(f"  scored in window {len(scores):,}; extracting {len(keep_keys):,}", flush=True)
        kept = 0
        with zf.open(text_name) as data:
            for raw in data:
                rec = json.loads(raw)
                key = (rec["platform"], str(rec["post_id"]))
                if key not in keep_keys:
                    continue
                sc = scores[key]
                full = rec.get("text") or ""
                text, mode, skipped = analysis_text(full, sc["DETECTOR_TOKENS_USED"])
                tokens = tokenize(text)

                feat: dict = {
                    "platform": key[0],
                    "post_id": key[1],
                    "published_date": sc["published_date"],
                    "year": sc["year"],
                    "year_month": sc["year_month"],
                    "group": sc["group"],
                    "P_AI": sc["P_AI"],
                    "topic_code": sc["topic_code"],
                    "topic_name": sc["topic_name"],
                    "word_count_source": sc["word_count_source"],
                    "DETECTOR_TOKENS_USED": sc["DETECTOR_TOKENS_USED"],
                    "text_mode": mode,
                    "tokens_skipped_for_detector": skipped,
                    "full_char_len": len(full),
                    "analysis_char_len": len(text),
                    "P_OPENAI_GIVEN_AI": sc["P_OPENAI_GIVEN_AI"],
                    "P_ANTHROPIC_GIVEN_AI": sc["P_ANTHROPIC_GIVEN_AI"],
                }
                feat.update(lexical_features(tokens))
                feat.update(mfd2_features(tokens, mfd2_map))
                feat.update(emfd_features(tokens, emfd_map))
                feat.update(_empath_from_tokens(tokens, word_to_cats, empath_cats))

                # spaCy style (truncate very long tails for speed)
                style_text = text if len(text) <= 60000 else text[:60000]
                if style_text.strip() and nlp is not None:
                    doc = nlp(style_text)
                    n_tok = max(len(doc), 1)
                    pos_c = Counter(t.pos_ for t in doc)
                    for p in POS_KEEP:
                        feat[f"pos_{p}"] = pos_c.get(p, 0) / n_tok
                    feat["pos_punct_rate"] = pos_c.get("PUNCT", 0) / n_tok
                    ner_c = Counter(e.label_ for e in doc.ents)
                    for lab in NER_KEEP:
                        feat[f"ner_{lab}"] = ner_c.get(lab, 0) / n_tok
                    feat["ner_entity_rate"] = len(doc.ents) / n_tok
                else:
                    for p in POS_KEEP:
                        feat[f"pos_{p}"] = 0.0
                    feat["pos_punct_rate"] = 0.0
                    for lab in NER_KEEP:
                        feat[f"ner_{lab}"] = 0.0
                    feat["ner_entity_rate"] = 0.0

                for tcode in range(10):
                    feat[f"topic_{tcode}"] = 1.0 if sc["topic_code"] == tcode else 0.0

                rows_out.append(feat)
                kept += 1
                if kept % 2000 == 0:
                    print(f"  ... {kept:,} feature rows", flush=True)

        print(f"  wrote features for {kept:,}", flush=True)
    return rows_out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--medium-zip", type=Path, required=True)
    ap.add_argument("--substack-zip", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("data/features/features_2025_26.parquet"))
    ap.add_argument("--year-min", type=int, default=2025)
    ap.add_argument("--year-max", type=int, default=2026)
    ap.add_argument("--lexicon-dir", type=Path, default=Path("data/lexicons"))
    ap.add_argument("--skip-spacy", action="store_true",
                    help="Skip POS/NER (Empath alone is already ~194 features).")
    ap.add_argument("--max-per-group", type=int, default=5000,
                    help="Cap posts per platform×group (stratified). 0 = no cap.")
    args = ap.parse_args()

    from empath import Empath

    empath_lex = Empath()
    empath_cats = sorted(empath_lex.cats.keys())
    word_to_cats: dict[str, list[str]] = {}
    for c, words in empath_lex.cats.items():
        for w in words:
            word_to_cats.setdefault(w.lower(), []).append(c)
    mfd2_map = load_mfd2(args.lexicon_dir / "mfd2.0.dic")
    emfd_map = load_emfd(args.lexicon_dir / "emfd_scoring.csv")
    print(f"Empath categories: {len(empath_cats)}; empath lexicon words: {len(word_to_cats)}")
    print(f"MFD2 words: {len(mfd2_map)}; eMFD words: {len(emfd_map)}")

    nlp = None
    if not args.skip_spacy:
        import spacy
        nlp = spacy.load("en_core_web_sm", disable=["parser", "lemmatizer"])
        nlp.max_length = 2_000_000
        print("spaCy loaded:", nlp.pipe_names)
    else:
        print("spaCy skipped — POS/NER columns will be zeros")

    all_rows: list[dict] = []
    for label, path in [("medium", args.medium_zip), ("substack", args.substack_zip)]:
        print(f"processing {label}: {path}", flush=True)
        all_rows.extend(
            process_platform(
                path, args.year_min, args.year_max,
                empath_cats, word_to_cats, mfd2_map, emfd_map, nlp,
                max_per_group=args.max_per_group,
            )
        )

    df = pd.DataFrame(all_rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    # parquet if possible else csv.gz
    try:
        df.to_parquet(args.out, index=False)
        out_path = args.out
    except Exception:
        out_path = args.out.with_suffix(".csv.gz")
        df.to_csv(out_path, index=False, compression="gzip")
    meta = {
        "n_rows": int(len(df)),
        "n_cols": int(df.shape[1]),
        "group_counts": df.groupby(["platform", "group"]).size().to_dict(),
        "text_mode_counts": df["text_mode"].value_counts().to_dict(),
        "empath_n": len(empath_cats),
        "years": [args.year_min, args.year_max],
    }
    meta_path = args.out.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2, default=str))
    print(f"saved {out_path} shape={df.shape}")
    print(json.dumps(meta, indent=2, default=str))


if __name__ == "__main__":
    main()
