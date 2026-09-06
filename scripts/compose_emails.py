"""
Compile a personalized Big Five personality email for each respondent (row).

Each respondent's five raw domain scores (sum of 12 NEO items, range
12-60) are converted to T-scores -- T = 50 + 10 * (raw - mean) / sd,
standardized against this sample by default, or against published norms
via --norms. The T-score, rounded to the nearest integer, selects one of
five bands:

    0-34   very low
    35-44  low
    45-55  moderate
    56-65  high
    66+    very high

The matching statement from config/statements.yaml is then added as a
paragraph. Statement text is chosen by you -- this script only assembles
the email. C-BARQ traits are scored in analyze_questionnaire.py but are
not part of these emails.

Usage:
    python scripts/compose_emails.py path/to/data.xlsx \\
        [--statements config/statements.yaml] \\
        [--norms config/norms.yaml] \\
        [--output-dir output/emails] \\
        [--summary output/emails_summary.xlsx]
"""

import argparse
import re
import sys
from pathlib import Path

import pandas as pd
import yaml

from analyze_questionnaire import big_five_scores, load_data, t_scores

# Upper bound (inclusive) of each band, applied to the rounded T-score.
T_SCORE_BANDS = [
    (34, "very_low"),
    (44, "low"),
    (55, "moderate"),
    (65, "high"),
    (float("inf"), "very_high"),
]


def get_band(t_score: float):
    """Band for a T-score, decided on the value rounded to the nearest integer."""
    if pd.isna(t_score):
        return None
    rounded = round(t_score)
    for upper, label in T_SCORE_BANDS:
        if rounded <= upper:
            return label
    return T_SCORE_BANDS[-1][1]


def sanitize_filename(text: str) -> str:
    text = str(text).strip()
    return re.sub(r"[^\w\-]+", "_", text) or "respondent"


def compose_email(name: str, t_row: pd.Series, statements: dict) -> tuple:
    name = name or "Dog Owner"
    subject = statements.get("subject", "Your Personality Report").format(name=name)

    paragraphs = [statements.get("greeting", "Dear {name},").format(name=name), ""]

    for domain, t_score in t_row.items():
        band = get_band(t_score)
        if band is None:
            continue
        text = statements.get("big_five", {}).get(domain, {}).get(band, "")
        if text:
            paragraphs.append(text.format(name=name))

    paragraphs.append("")
    paragraphs.append(
        statements.get("closing", "Thank you for participating in our study.").format(name=name)
    )

    return subject, "\n\n".join(paragraphs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Path to the questionnaire .xlsx or .csv file")
    parser.add_argument(
        "--statements", default="config/statements.yaml", help="Path to the statement bank YAML"
    )
    parser.add_argument(
        "--norms",
        default=None,
        help="Optional YAML of published norms {domain: {mean: m, sd: s}}; "
        "default standardizes against this sample",
    )
    parser.add_argument(
        "--output-dir", default="output/emails", help="Directory for one .txt email per respondent"
    )
    parser.add_argument(
        "--summary",
        default="output/emails_summary.xlsx",
        help="Path to write a summary workbook (raw scores, T-scores, bands, email text)",
    )
    args = parser.parse_args()

    df = load_data(args.input)
    with open(args.statements, encoding="utf-8") as f:
        statements = yaml.safe_load(f)

    norms = None
    if args.norms:
        with open(args.norms, encoding="utf-8") as f:
            norms = yaml.safe_load(f)

    big5_raw = big_five_scores(df)
    big5_t = t_scores(big5_raw, norms)

    names = df["name"] if "name" in df.columns else pd.Series([None] * len(df), index=df.index)
    ids = df["شناسه پاسخ دهنده"] if "شناسه پاسخ دهنده" in df.columns else df.index.astype(str)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    summary_rows = []
    for idx in df.index:
        name = names.loc[idx]
        name = None if pd.isna(name) else str(name).strip()
        subject, body = compose_email(name, big5_t.loc[idx], statements)

        respondent_id = str(ids.loc[idx])
        (out_dir / f"{sanitize_filename(respondent_id)}.txt").write_text(
            f"Subject: {subject}\n\n{body}\n", encoding="utf-8"
        )

        row = {"respondent_id": respondent_id, "name": name, "subject": subject, "body": body}
        for domain in big5_raw.columns:
            t = big5_t.loc[idx, domain]
            row[f"{domain}_raw"] = big5_raw.loc[idx, domain]
            row[f"{domain}_T"] = t
            row[f"{domain}_band"] = get_band(t)
        summary_rows.append(row)

    summary = pd.DataFrame(summary_rows)
    Path(args.summary).parent.mkdir(parents=True, exist_ok=True)
    summary.to_excel(args.summary, index=False)

    print(f"Wrote {len(df)} emails to {out_dir}/")
    print(f"Summary workbook: {args.summary}")
    print("\nBand distribution:")
    for domain in big5_raw.columns:
        counts = summary[f"{domain}_band"].value_counts()
        print(f"  {domain}: {counts.to_dict()}")


if __name__ == "__main__":
    sys.exit(main())
