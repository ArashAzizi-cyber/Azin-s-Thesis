"""
Compile a personalized personality/behavior email for each respondent (row).

For every Big Five domain and C-BARQ trait, each respondent's composite
score is placed into a low/mid/high band based on fixed thirds of that
trait's theoretical range (not sample percentiles -- see BAND_RANGES),
and the matching statement from config/statements.yaml is added as a
paragraph. The statement text for each trait/band is chosen by you --
this script only assembles them.

Usage:
    python scripts/compose_emails.py path/to/data.xlsx \\
        [--statements config/statements.yaml] \\
        [--output-dir output/emails] \\
        [--summary output/emails_summary.xlsx]
"""

import argparse
import re
import sys
from pathlib import Path

import pandas as pd
import yaml

from analyze_questionnaire import (
    DEMOGRAPHIC_LABEL_SOURCE,  # noqa: F401  (re-exported for convenience)
    big_five_scores,
    cbarq_scores,
    load_data,
)

# (min, max) theoretical range for each composite -> defines the low/mid/high cutoffs.
BAND_RANGES = {
    "big_five": (12, 60),
    "cbarq": (0, 4),
}


def get_band(score: float, vmin: float, vmax: float):
    if pd.isna(score):
        return None
    third = (vmax - vmin) / 3
    t1 = vmin + third
    t2 = vmin + 2 * third
    if score < t1:
        return "low"
    elif score < t2:
        return "mid"
    return "high"


def sanitize_filename(text: str) -> str:
    text = str(text).strip()
    return re.sub(r"[^\w\-]+", "_", text) or "respondent"


def compose_email(name: str, big5_row: pd.Series, cbarq_row: pd.Series, statements: dict) -> tuple:
    name = name or "Dog Owner"
    subject = statements.get("subject", "Your Personality & Dog Behavior Report").format(name=name)

    paragraphs = [statements.get("greeting", "Dear {name},").format(name=name), ""]

    vmin, vmax = BAND_RANGES["big_five"]
    for trait, score in big5_row.items():
        band = get_band(score, vmin, vmax)
        if band is None:
            continue
        text = statements.get("big_five", {}).get(trait, {}).get(band, "")
        if text:
            paragraphs.append(text.format(name=name))

    vmin, vmax = BAND_RANGES["cbarq"]
    for trait, score in cbarq_row.items():
        band = get_band(score, vmin, vmax)
        if band is None:
            continue
        text = statements.get("cbarq", {}).get(trait, {}).get(band, "")
        if text:
            paragraphs.append(text.format(name=name))

    paragraphs.append("")
    paragraphs.append(statements.get("closing", "Thank you for participating in our study.").format(name=name))

    return subject, "\n\n".join(paragraphs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Path to the questionnaire .xlsx or .csv file")
    parser.add_argument("--statements", default="config/statements.yaml", help="Path to the statement bank YAML")
    parser.add_argument("--output-dir", default="output/emails", help="Directory to write one .txt email per respondent")
    parser.add_argument("--summary", default="output/emails_summary.xlsx", help="Path to write a summary workbook (bands + email text)")
    args = parser.parse_args()

    df = load_data(args.input)
    with open(args.statements, encoding="utf-8") as f:
        statements = yaml.safe_load(f)

    big5 = big_five_scores(df)
    cbarq = cbarq_scores(df)

    names = df["name"] if "name" in df.columns else pd.Series([None] * len(df), index=df.index)
    ids = df["شناسه پاسخ دهنده"] if "شناسه پاسخ دهنده" in df.columns else df.index.astype(str)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    summary_rows = []
    for idx in df.index:
        name = names.loc[idx]
        name = None if pd.isna(name) else str(name).strip()
        subject, body = compose_email(name, big5.loc[idx], cbarq.loc[idx], statements)

        respondent_id = str(ids.loc[idx])
        filename = sanitize_filename(respondent_id) + ".txt"
        (out_dir / filename).write_text(f"Subject: {subject}\n\n{body}\n", encoding="utf-8")

        row = {"respondent_id": respondent_id, "name": name, "subject": subject, "body": body}
        vmin, vmax = BAND_RANGES["big_five"]
        for trait, score in big5.loc[idx].items():
            row[f"{trait}_score"] = score
            row[f"{trait}_band"] = get_band(score, vmin, vmax)
        vmin, vmax = BAND_RANGES["cbarq"]
        for trait, score in cbarq.loc[idx].items():
            row[f"{trait}_score"] = score
            row[f"{trait}_band"] = get_band(score, vmin, vmax)
        summary_rows.append(row)

    summary = pd.DataFrame(summary_rows)
    Path(args.summary).parent.mkdir(parents=True, exist_ok=True)
    summary.to_excel(args.summary, index=False)

    print(f"Wrote {len(df)} emails to {out_dir}/")
    print(f"Summary workbook: {args.summary}")


if __name__ == "__main__":
    sys.exit(main())
