"""
Descriptive statistics for the personality/behavior questionnaire data set.

Each row is a respondent (owner + dog), each column an attribute: NEO-60
personality items, C-BARQ (CB1-CB7) dog behavior items, and owner/dog
demographics. Individual NEO/CB items are not meaningful on their own --
they must first be combined into composite scores:

- Big Five personality domains: item i belongs to a domain by (i mod 5).
  Each domain sums its 12 items, giving a score in [12, 60] per respondent.
    i mod 5 == 1 (NEO1, NEO6, ...)  -> Neuroticism
    i mod 5 == 2 (NEO2, NEO7, ...)  -> Extraversion
    i mod 5 == 3 (NEO3, NEO8, ...)  -> Openness
    i mod 5 == 4 (NEO4, NEO9, ...)  -> Agreeableness
    i mod 5 == 0 (NEO5, NEO10, ...) -> Conscientiousness

- C-BARQ traits: each trait averages a fixed, published subset of CB
  items (see CBARQ_TRAITS below).

The export also contains PII (respondent name) and duplicate free-text
(Farsi) columns that mirror the coded numeric columns -- those are
excluded from analysis and used only to decode demographic codes into
readable labels.

Usage:
    python scripts/analyze_questionnaire.py path/to/data.xlsx [--output report.xlsx]
"""

import argparse
import sys

import pandas as pd

# Coded demographic column -> matching Farsi free-text column, used to
# build a code -> label lookup for readable frequency tables.
DEMOGRAPHIC_LABEL_SOURCE = {
    "O.age": "سن شما",
    "O.sex": "جنسیت شما",
    "O.edu": "سطح تحصیلات شما",
    "D.breed": "نژاد سگ شما",
    "D.age": "سن سگ شما",
    "D.sex": "جنسیت سگ شما",
    "D.neut": "وضعیت عقیم‌سازی سگ شما",
    "D.ownership": "چه مدت است که شما سرپرست این سگ هستید؟",
    "D.trainability": "آیا سگ شما سابقه آموزش فرمان‌پذیری داشته است؟",
    "D.chronicpain": "آیا سگ شما سابقه درد و بیماری \xa0مزمن\xa0در گذشته داشته است؟",
}

BIG_FIVE_BY_MOD = {
    1: "Neuroticism",
    2: "Extraversion",
    3: "Openness",
    4: "Agreeableness",
    0: "Conscientiousness",
}

CBARQ_TRAITS = {
    "Excitability": ["CB1-1", "CB1-2"],
    "Stranger-directed aggression": ["CB2-1", "CB2-4", "CB2-7"],
    "Owner-directed aggression": ["CB2-2", "CB2-3", "CB2-5"],
    "Dog-directed aggression": ["CB2-6", "CB2-8"],
    "Familiar dog aggression": ["CB2-9", "CB2-10"],
    "Stranger-directed fear": ["CB3-1", "CB3-3"],
    "Nonsocial fear": ["CB3-2", "CB3-4", "CB3-6"],
    "Dog-directed fear": ["CB3-5", "CB3-7"],
    "Touch sensitivity": ["CB3-8", "CB3-9"],
    "Separation-related behavior": ["CB4-1", "CB4-2", "CB4-3"],
    "Attachment and attention-seeking": ["CB5-1", "CB5-2"],
    "Training difficulty": ["CB6-1", "CB6-2", "CB6-3"],
    "Chasing": ["CB7-1", "CB7-2"],
    "Energy level": ["CB7-10", "CB7-11"],
}


def load_data(path: str) -> pd.DataFrame:
    if path.lower().endswith(".csv"):
        return pd.read_csv(path)
    return pd.read_excel(path)


def big_five_scores(df: pd.DataFrame) -> pd.DataFrame:
    """Per-respondent Big Five domain scores: sum of the 12 NEO items
    assigned to each domain by (item number mod 5). NaN if any of the
    12 items is missing for that respondent."""
    groups = {name: [] for name in BIG_FIVE_BY_MOD.values()}
    for i in range(1, 61):
        col = f"NEO{i}"
        if col in df.columns:
            groups[BIG_FIVE_BY_MOD[i % 5]].append(col)

    scores = {}
    for domain, cols in groups.items():
        numeric = df[cols].apply(pd.to_numeric, errors="coerce")
        scores[domain] = numeric.sum(axis=1, skipna=False)
    return pd.DataFrame(scores, index=df.index)


def cbarq_scores(df: pd.DataFrame) -> pd.DataFrame:
    """Per-respondent C-BARQ trait scores: mean of each trait's items.
    NaN if any assigned item is missing for that respondent."""
    scores = {}
    for trait, cols in CBARQ_TRAITS.items():
        present = [c for c in cols if c in df.columns]
        numeric = df[present].apply(pd.to_numeric, errors="coerce")
        scores[trait] = numeric.mean(axis=1, skipna=False)
    return pd.DataFrame(scores, index=df.index)


def t_scores(raw: pd.DataFrame, norms: dict = None) -> pd.DataFrame:
    """Convert raw domain scores to T-scores: T = 50 + 10 * (x - mean) / sd.

    By default the mean/sd come from this sample. Pass `norms` as
    {domain: {"mean": m, "sd": s}} to standardize against published
    normative values instead.
    """
    out = {}
    for col in raw.columns:
        s = raw[col]
        if norms and col in norms:
            mean, sd = norms[col]["mean"], norms[col]["sd"]
        else:
            mean, sd = s.mean(), s.std()
        out[col] = 50 + 10 * (s - mean) / sd if sd else pd.Series(50.0, index=s.index)
    return pd.DataFrame(out, index=raw.index)


def composite_stats(scores: pd.DataFrame) -> pd.DataFrame:
    n = len(scores)
    rows = []
    for col in scores.columns:
        s = scores[col]
        missing = s.isna().sum()
        rows.append(
            {
                "trait": col,
                "n": n - missing,
                "missing": missing,
                "missing_pct": round(100 * missing / n, 1) if n else 0,
                "mean": s.mean(),
                "std": s.std(),
                "min": s.min(),
                "q1": s.quantile(0.25),
                "median": s.median(),
                "q3": s.quantile(0.75),
                "max": s.max(),
                "skew": s.skew(),
                "kurtosis": s.kurt(),
            }
        )
    return pd.DataFrame(rows).set_index("trait")


def demographic_frequencies(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for code_col, label_col in DEMOGRAPHIC_LABEL_SOURCE.items():
        if code_col not in df.columns:
            continue
        codes = df[code_col]
        labels = df[label_col] if label_col in df.columns else None

        code_to_label = {}
        if labels is not None:
            paired = pd.DataFrame({"code": codes, "label": labels}).dropna()
            for code, sub in paired.groupby("code"):
                code_to_label[code] = sub["label"].mode().iat[0]

        counts = codes.value_counts(dropna=False).sort_index()
        total = counts.sum()
        for code, count in counts.items():
            rows.append(
                {
                    "attribute": code_col,
                    "code": code,
                    "label": code_to_label.get(code, ""),
                    "count": count,
                    "pct": round(100 * count / total, 1),
                }
            )
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Path to the questionnaire .xlsx or .csv file")
    parser.add_argument(
        "--output", default="questionnaire_report.xlsx", help="Path to write the Excel report"
    )
    args = parser.parse_args()

    df = load_data(args.input)
    print(f"Loaded {len(df)} respondents, {len(df.columns)} columns from {args.input}")

    big5 = big_five_scores(df)
    big5_t = t_scores(big5)
    cbarq = cbarq_scores(df)
    composites = pd.concat([big5, cbarq], axis=1)
    trait_stats = composite_stats(composites)
    demo_freq = demographic_frequencies(df)

    with pd.ExcelWriter(args.output) as writer:
        composites.to_excel(writer, sheet_name="Per_Respondent_Scores")
        big5_t.to_excel(writer, sheet_name="BigFive_T_Scores")
        trait_stats.to_excel(writer, sheet_name="Trait_Stats")
        demo_freq.to_excel(writer, sheet_name="Demographics_Freq", index=False)

    print(f"Report written to {args.output}")
    print("\n=== Big Five domain stats ===")
    print(trait_stats.loc[big5.columns].round(2).to_string())
    print("\n=== C-BARQ trait stats ===")
    print(trait_stats.loc[cbarq.columns].round(2).to_string())


if __name__ == "__main__":
    sys.exit(main())
