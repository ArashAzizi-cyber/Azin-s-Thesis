"""
Descriptive statistics for the personality/behavior questionnaire data set.

Each row is a respondent (owner + dog), each column is an attribute:
NEO-60 personality items, C-BARQ (CB1-CB7) dog behavior items, and
owner/dog demographics. The export also contains PII (respondent name)
and duplicate free-text (Farsi) columns that mirror the coded numeric
columns -- those are excluded from the numeric analysis and used only
to decode the demographic codes into readable labels.

Usage:
    python scripts/analyze_questionnaire.py path/to/data.xlsx [--output report.xlsx]
"""

import argparse
import re
import sys

import pandas as pd

# Columns that are identifiers/metadata/PII, not analysis attributes.
ID_COLUMNS = [
    "name",
    "شناسه پاسخ دهنده",
    "پاسخنامه",
    "تاریخ شروع",
    "تاریخ اتمام",
    "امتیاز",
]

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

NEO_ITEM_RE = re.compile(r"^NEO\d+$")
CB_ITEM_RE = re.compile(r"^CB(\d+)-\d+$")


def load_data(path: str) -> pd.DataFrame:
    if path.lower().endswith(".csv"):
        return pd.read_csv(path)
    return pd.read_excel(path)


def get_numeric_item_columns(df: pd.DataFrame) -> list:
    """NEO items, CB items, and coded demographics -- the analyzable attributes."""
    cols = []
    for c in df.columns:
        if NEO_ITEM_RE.match(str(c)) or CB_ITEM_RE.match(str(c)):
            cols.append(c)
        elif c in DEMOGRAPHIC_LABEL_SOURCE:
            cols.append(c)
    return cols


def numeric_item_stats(df: pd.DataFrame, columns: list) -> pd.DataFrame:
    n = len(df)
    rows = []
    for c in columns:
        s = pd.to_numeric(df[c], errors="coerce")
        missing = s.isna().sum()
        rows.append(
            {
                "attribute": c,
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
    return pd.DataFrame(rows).set_index("attribute")


def domain_block_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Per-respondent mean of each item block (NEO, CB1..CB7), then
    descriptive stats of those block means across the sample.

    Note: this is a simple mean of raw items, not the official
    reverse-keyed NEO-FFI / C-BARQ subscale scoring formula. Plug in
    the real scoring key here if/when you have it.
    """
    blocks = {}
    for c in df.columns:
        if NEO_ITEM_RE.match(str(c)):
            blocks.setdefault("NEO (all 60 items)", []).append(c)
        else:
            m = CB_ITEM_RE.match(str(c))
            if m:
                blocks.setdefault(f"CB{m.group(1)}", []).append(c)

    rows = []
    for block_name, cols in blocks.items():
        block_mean = df[cols].apply(pd.to_numeric, errors="coerce").mean(axis=1)
        rows.append(
            {
                "block": block_name,
                "n_items": len(cols),
                "n_respondents": block_mean.notna().sum(),
                "mean": block_mean.mean(),
                "std": block_mean.std(),
                "min": block_mean.min(),
                "median": block_mean.median(),
                "max": block_mean.max(),
            }
        )
    return pd.DataFrame(rows).set_index("block")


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

    item_cols = get_numeric_item_columns(df)
    print(f"Analyzing {len(item_cols)} numeric attributes (NEO items, CB items, coded demographics)")

    item_stats = numeric_item_stats(df, item_cols)
    block_stats = domain_block_stats(df)
    demo_freq = demographic_frequencies(df)

    with pd.ExcelWriter(args.output) as writer:
        item_stats.to_excel(writer, sheet_name="Numeric_Item_Stats")
        block_stats.to_excel(writer, sheet_name="Domain_Block_Stats")
        demo_freq.to_excel(writer, sheet_name="Demographics_Freq", index=False)

    print(f"Report written to {args.output}")
    print("\n=== Domain block summary ===")
    print(block_stats.round(2).to_string())


if __name__ == "__main__":
    sys.exit(main())
