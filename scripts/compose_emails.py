"""
Compile a personalized personality/behavior email for each respondent (row).

Big Five section
    Each respondent's five raw domain scores (sum of 12 NEO items, range
    12-60) become T-scores -- T = 50 + 10 * (raw - mean) / sd, standardized
    against this sample by default, or against published norms via --norms.
    The T-score, rounded to the nearest integer, selects one of five bands:

        0-34   very low      45-55  moderate      66+  very high
        35-44  low           56-65  high

    A radar chart of the five T-scores is embedded above the paragraphs.

C-BARQ section
    Trait scores (mean of each trait's items, range 0-4) are charted as a
    horizontal bar plot. Statements are NOT banded here: a trait's paragraph
    is included only when its score is at or above the threshold, so a dog
    with two flagged traits gets two paragraphs and one with none gets none.

Statement text is chosen by you in config/statements.yaml -- this script only
assembles the email. Each respondent gets an .html preview, two .png charts,
and a ready-to-send .eml with the charts inline.

Usage:
    python scripts/compose_emails.py path/to/data.xlsx \\
        [--statements config/statements.yaml] [--norms config/norms.yaml] \\
        [--cbarq-threshold 2.0] [--output-dir output/emails] \\
        [--summary output/emails_summary.xlsx]
"""

import argparse
import html
import re
import sys
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

import pandas as pd
import yaml

from analyze_questionnaire import big_five_scores, cbarq_scores, load_data, t_scores
from charts import has_rtl, make_cbarq_bar_chart, make_radar_chart

# Right-to-left mark: hints the direction of a paragraph in the plain-text part,
# where there is no markup to carry it.
RLM = "‏"

# Upper bound (inclusive) of each band, applied to the rounded T-score.
T_SCORE_BANDS = [
    (34, "very_low"),
    (44, "low"),
    (55, "moderate"),
    (65, "high"),
    (float("inf"), "very_high"),
]

DEFAULT_CBARQ_THRESHOLD = 2.5

# Markdown-style link in any statement: [متن لینک](https://...)
# Rendered as a real hyperlink in the HTML part and as "text: url" in the
# plain-text part, where there is no markup to carry it.
MD_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
LINK_STYLE = "color:#2a78d6;text-decoration:underline"


def linkify_html(escaped: str) -> str:
    """Turn [text](url) into an <a>. Runs AFTER html.escape, which leaves the
    brackets alone and correctly encodes any & inside the URL."""
    return MD_LINK.sub(
        lambda m: f'<a href="{m.group(2)}" style="{LINK_STYLE}">{m.group(1)}</a>', escaped
    )


def linkify_text(raw: str) -> str:
    """Plain-text fallback: keep the label and spell the URL out beside it.
    Parenthesised so it still reads as a sentence mid-paragraph."""
    return MD_LINK.sub(lambda m: f"{m.group(1)} ({m.group(2)})", raw)


def get_band(t_score: float):
    """Band for a T-score, decided on the value rounded to the nearest integer."""
    if pd.isna(t_score):
        return None
    rounded = round(t_score)
    for upper, label in T_SCORE_BANDS:
        if rounded <= upper:
            return label
    return T_SCORE_BANDS[-1][1]


def cbarq_entry(statements: dict, trait: str, default_threshold: float):
    """A C-BARQ entry is either plain text or {text:, threshold:}."""
    entry = statements.get("cbarq", {}).get(trait, "")
    if isinstance(entry, dict):
        return entry.get("text", ""), float(entry.get("threshold", default_threshold))
    return entry, default_threshold


def flagged_cbarq_traits(cbarq_row: pd.Series, statements: dict, default_threshold: float) -> list:
    """Traits at or above their threshold, highest score first."""
    flagged = []
    for trait, score in cbarq_row.items():
        if pd.isna(score):
            continue
        text, threshold = cbarq_entry(statements, trait, default_threshold)
        if score >= threshold:
            flagged.append((trait, score, text))
    flagged.sort(key=lambda item: item[1], reverse=True)
    return flagged


def sanitize_filename(text: str) -> str:
    return re.sub(r"[^\w\-]+", "_", str(text).strip()) or "respondent"


def build_paragraphs(name, t_row, cbarq_row, statements, default_threshold, url=""):
    """Returns (big_five_paragraphs, cbarq_paragraphs)."""
    big5_paras = []
    for domain, t_score in t_row.items():
        band = get_band(t_score)
        if band is None:
            continue
        text = statements.get("big_five", {}).get(domain, {}).get(band, "")
        if text:
            big5_paras.append(text.format(name=name, url=url))

    cbarq_paras = []
    flagged = flagged_cbarq_traits(cbarq_row, statements, default_threshold)
    if flagged:
        intro = statements.get("cbarq_intro", "")
        if intro:
            cbarq_paras.append(intro.format(name=name, url=url))
        for _trait, _score, text in flagged:
            if text:
                cbarq_paras.append(text.format(name=name, url=url))

    return big5_paras, cbarq_paras


def render_text(subject, greeting, big5_paras, cbarq_paras, closing, rtl=False):
    parts = [greeting, ""]
    parts += big5_paras
    parts += cbarq_paras
    parts += ["", closing]
    parts = [linkify_text(p) for p in parts]
    if rtl:
        # Prefix each non-empty paragraph so clients lay it out right-to-left.
        parts = [RLM + p if p else p for p in parts]
    return "\n\n".join(parts)


def render_html(greeting, big5_paras, cbarq_paras, closing, radar_src, bar_src, rtl=False):
    direction = "rtl" if rtl else "ltr"
    align = "right" if rtl else "left"

    def paras(items):
        return "\n".join(
            f'<p style="margin:0 0 14px;text-align:{align}">{linkify_html(html.escape(p))}</p>'
            for p in items
        )

    radar_img = (
        f'<img src="{radar_src}" alt="Big Five profile radar chart" '
        f'style="max-width:100%;height:auto;margin:6px 0 18px">'
        if radar_src
        else ""
    )
    bar_img = (
        f'<img src="{bar_src}" alt="C-BARQ behavior bar chart" '
        f'style="max-width:100%;height:auto;margin:6px 0 18px">'
        if bar_src
        else ""
    )

    # Persian/Arabic gets a font stack with Arabic-script coverage and a taller
    # line-height, which those scripts need to stay legible.
    font_stack = (
        "Vazirmatn,Tahoma,'Noto Sans Arabic','Segoe UI',Arial,sans-serif"
        if rtl
        else "-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif"
    )
    line_height = "1.9" if rtl else "1.65"

    return f"""<!doctype html>
<html dir="{direction}" lang="{'fa' if rtl else 'en'}">
<body dir="{direction}" style="margin:0;padding:24px;background:#fcfcfb;
  font-family:{font_stack};
  font-size:15px;line-height:{line_height};color:#0b0b0b;direction:{direction}">
<div dir="{direction}" style="max-width:680px;margin:0 auto;direction:{direction};
  text-align:{align}">
<p style="margin:0 0 18px;text-align:{align}">{linkify_html(html.escape(greeting))}</p>
<div style="text-align:center">{radar_img}</div>
{paras(big5_paras)}
<div style="text-align:center">{bar_img}</div>
{paras(cbarq_paras)}
<p style="margin:22px 0 0;color:#52514e;text-align:{align}">{linkify_html(html.escape(closing))}</p>
</div>
</body></html>"""


def build_eml(subject, text_body, greeting, big5_paras, cbarq_paras, closing, radar_path, bar_path,
              rtl=False):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg.set_content(text_body)

    radar_cid = make_msgid()[1:-1] if radar_path else None
    bar_cid = make_msgid()[1:-1] if bar_path else None
    html_body = render_html(
        greeting,
        big5_paras,
        cbarq_paras,
        closing,
        f"cid:{radar_cid}" if radar_cid else None,
        f"cid:{bar_cid}" if bar_cid else None,
        rtl=rtl,
    )
    msg.add_alternative(html_body, subtype="html")

    html_part = msg.get_payload()[-1]
    for path, cid in ((radar_path, radar_cid), (bar_path, bar_cid)):
        if path and cid:
            html_part.add_related(
                Path(path).read_bytes(), maintype="image", subtype="png", cid=f"<{cid}>"
            )
    return msg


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
        "--labels",
        default="config/labels.yaml",
        help="Chart display labels (Persian by default); ignored if the file is absent",
    )
    parser.add_argument(
        "--direction",
        choices=["auto", "rtl", "ltr"],
        default="auto",
        help="Email text direction. 'auto' (default) uses RTL when the statements "
        "contain Persian/Arabic text",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="Public questionnaire link, available to any statement as {url}; "
        "overrides questionnaire_url in the statements file",
    )
    parser.add_argument(
        "--cbarq-threshold",
        type=float,
        default=None,
        help="Override the global C-BARQ statement threshold from the statements file",
    )
    parser.add_argument(
        "--output-dir", default="output/emails", help="Directory for the per-respondent output"
    )
    parser.add_argument(
        "--summary",
        default="output/emails_summary.xlsx",
        help="Path to write a summary workbook (scores, T-scores, bands, flagged traits, text)",
    )
    args = parser.parse_args()

    df = load_data(args.input)
    with open(args.statements, encoding="utf-8") as f:
        statements = yaml.safe_load(f)

    norms = None
    if args.norms:
        with open(args.norms, encoding="utf-8") as f:
            norms = yaml.safe_load(f)

    labels_cfg = {}
    if Path(args.labels).exists():
        with open(args.labels, encoding="utf-8") as f:
            labels_cfg = yaml.safe_load(f) or {}
    big5_labels = labels_cfg.get("big_five", {})
    cbarq_labels = labels_cfg.get("cbarq", {})
    chart_text = labels_cfg.get("charts", {})
    persian_digits = bool(labels_cfg.get("persian_digits", False))

    # RTL is decided by the statements themselves, so a Persian statement bank
    # needs no extra configuration.
    if args.direction == "auto":
        sample = yaml.dump(statements, allow_unicode=True)
        rtl = has_rtl(sample)
    else:
        rtl = args.direction == "rtl"

    threshold = args.cbarq_threshold
    if threshold is None:
        threshold = float(statements.get("cbarq_threshold", DEFAULT_CBARQ_THRESHOLD))

    # Shareable link to the live questionnaire, available to any statement as {url}.
    questionnaire_url = args.url or statements.get("questionnaire_url", "") or ""
    if "{url}" in yaml.dump(statements, allow_unicode=True) and not questionnaire_url.startswith(
        ("http://", "https://")
    ):
        print(
            "WARNING: a statement uses {url}, but questionnaire_url is not a real link "
            f"(currently {questionnaire_url!r}). Set it in config/statements.yaml or pass "
            "--url, otherwise the emails go out with a broken share link."
        )

    big5_raw = big_five_scores(df)
    big5_t = t_scores(big5_raw, norms)
    cbarq = cbarq_scores(df)

    names = df["name"] if "name" in df.columns else pd.Series([None] * len(df), index=df.index)
    ids = df["شناسه پاسخ دهنده"] if "شناسه پاسخ دهنده" in df.columns else df.index.astype(str)

    out_dir = Path(args.output_dir)
    charts_dir = out_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    summary_rows = []
    for idx in df.index:
        name = names.loc[idx]
        name = "Dog Owner" if pd.isna(name) else str(name).strip()
        respondent_id = sanitize_filename(ids.loc[idx])

        t_row = big5_t.loc[idx]
        cbarq_row = cbarq.loc[idx]

        radar_path = None
        if not t_row.isna().any():
            radar_path = charts_dir / f"{respondent_id}_bigfive.png"
            make_radar_chart(
                t_row.to_dict(), str(radar_path),
                labels=big5_labels, text=chart_text, persian_digits=persian_digits,
            )

        bar_path = None
        if not cbarq_row.isna().all():
            bar_path = charts_dir / f"{respondent_id}_cbarq.png"
            make_cbarq_bar_chart(
                cbarq_row.to_dict(), str(bar_path), threshold=threshold,
                labels=cbarq_labels, text=chart_text, persian_digits=persian_digits,
            )

        subject = statements.get("subject", "Your Personality Report").format(
            name=name, url=questionnaire_url
        )
        greeting = statements.get("greeting", "Dear {name},").format(
            name=name, url=questionnaire_url
        )
        closing = statements.get(
            "closing", "Thank you for participating in our study."
        ).format(name=name, url=questionnaire_url)

        big5_paras, cbarq_paras = build_paragraphs(
            name, t_row, cbarq_row, statements, threshold, url=questionnaire_url
        )
        text_body = render_text(subject, greeting, big5_paras, cbarq_paras, closing, rtl=rtl)

        (out_dir / f"{respondent_id}.html").write_text(
            render_html(
                greeting,
                big5_paras,
                cbarq_paras,
                closing,
                f"charts/{radar_path.name}" if radar_path else None,
                f"charts/{bar_path.name}" if bar_path else None,
                rtl=rtl,
            ),
            encoding="utf-8",
        )

        msg = build_eml(
            subject, text_body, greeting, big5_paras, cbarq_paras, closing, radar_path, bar_path,
            rtl=rtl,
        )
        (out_dir / f"{respondent_id}.eml").write_bytes(bytes(msg))

        flagged = flagged_cbarq_traits(cbarq_row, statements, threshold)
        row = {
            "respondent_id": respondent_id,
            "name": None if pd.isna(names.loc[idx]) else name,
            "subject": subject,
            "n_flagged_cbarq": len(flagged),
            "flagged_cbarq": "; ".join(f"{t} ({s:.2f})" for t, s, _ in flagged),
            "body": text_body,
        }
        for domain in big5_raw.columns:
            t = big5_t.loc[idx, domain]
            row[f"{domain}_raw"] = big5_raw.loc[idx, domain]
            row[f"{domain}_T"] = t
            row[f"{domain}_band"] = get_band(t)
        for trait in cbarq.columns:
            row[f"{trait}_score"] = cbarq_row[trait]
        summary_rows.append(row)

    summary = pd.DataFrame(summary_rows)
    Path(args.summary).parent.mkdir(parents=True, exist_ok=True)
    summary.to_excel(args.summary, index=False)

    print(f"Wrote {len(df)} emails (.html + .eml) and charts to {out_dir}/")
    print(f"Text direction: {'rtl' if rtl else 'ltr'}"
          + (" (auto-detected)" if args.direction == "auto" else ""))
    print(f"Chart labels: {args.labels if labels_cfg else 'English defaults (no labels file)'}")
    print(f"Summary workbook: {args.summary}")
    print(f"\nC-BARQ threshold: {threshold:g}")
    print(f"Flagged traits per respondent: {summary['n_flagged_cbarq'].describe()[['mean','min','max']].to_dict()}")
    counts = summary["n_flagged_cbarq"].value_counts().sort_index()
    print(f"Respondents by number of flagged traits: {counts.to_dict()}")


if __name__ == "__main__":
    sys.exit(main())
