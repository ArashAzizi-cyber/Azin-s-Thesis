"""
Per-respondent charts for the personality/behavior email.

Two static PNGs per respondent:
  - a radar chart of the five Big Five T-scores
  - a horizontal bar chart of the 14 C-BARQ trait scores, with bars at or
    above the statement threshold marked in the status color

Colors come from the validated default data-viz palette (light surface,
since these are static images in an email).
"""

import math
import re

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    _CAN_RESHAPE = True
except ImportError:  # charts still render, Persian just won't join up
    _CAN_RESHAPE = False

# Arabic, Persian, and the presentation-form blocks reshaping produces.
_RTL_RE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")

# First font on the system that carries Arabic-script glyphs; DejaVu Sans is the
# fallback for Latin (and does cover the Arabic presentation forms).
_ARABIC_FONTS = ["Noto Sans Arabic", "Vazirmatn", "Noto Naskh Arabic", "Tahoma", "DejaVu Sans"]

_PERSIAN_DIGITS = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")


def _available_fonts():
    installed = {f.name for f in font_manager.fontManager.ttflist}
    fonts = [f for f in _ARABIC_FONTS if f in installed]
    return fonts + ["DejaVu Sans"]


# Per-glyph fallback: Persian glyphs come from the Arabic font, Latin and symbols
# from DejaVu. The chain only engages when font.family is an explicit list of
# families -- pointing it at the generic "sans-serif" alias does not fall back.
plt.rcParams["font.family"] = _available_fonts()
plt.rcParams["axes.unicode_minus"] = False


def has_rtl(text) -> bool:
    return bool(_RTL_RE.search(str(text)))


def shape(text) -> str:
    """Join and bidi-order Persian/Arabic text so matplotlib draws it correctly.
    Latin text is returned untouched."""
    text = str(text)
    if _CAN_RESHAPE and has_rtl(text):
        return get_display(arabic_reshaper.reshape(text))
    return text


def fmt_number(value: str, persian_digits: bool) -> str:
    return value.translate(_PERSIAN_DIGITS) if persian_digits else value


DEFAULT_CHART_TEXT = {
    "radar_title": "Your Big Five profile (T-scores)",
    "radar_note": "Shaded band = average range (T 45–55)",
    "cbarq_title": "Your dog's C-BARQ behavior profile",
    "cbarq_xlabel": "Score (0 = never / none, 4 = always / severe)",
    "threshold_label": "threshold {value}",
    "legend_above": "At or above threshold ({value})",
    "legend_below": "Below threshold",
    "omitted_note": "{n} trait(s) omitted: not enough answered items to score.",
}

SURFACE = "#fcfcfb"
INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRIDLINE = "#e1e0d9"
BASELINE = "#c3c2b7"
SERIES = "#2a78d6"
STATUS_CRITICAL = "#d03b3b"

# T-score band shaded on the radar as the "average" reference range.
T_MODERATE = (45, 55)
T_AXIS = (20, 80)
CBARQ_AXIS = (0, 4)


def make_radar_chart(t_scores: dict, path: str, labels: dict = None, text: dict = None,
                     persian_digits: bool = False):
    """Radar of the five domain T-scores. `t_scores` maps domain -> T value;
    `labels` optionally maps domain -> display label (e.g. Persian)."""
    labels = labels or {}
    text = {**DEFAULT_CHART_TEXT, **(text or {})}

    domains = list(t_scores.keys())
    axis_labels = [shape(labels.get(d, d)) for d in domains]
    values = [t_scores[k] for k in domains]
    n = len(domains)

    angles = [i / n * 2 * math.pi for i in range(n)]
    closed_angles = angles + angles[:1]
    closed_values = values + values[:1]

    fig, ax = plt.subplots(figsize=(6.2, 6.2), subplot_kw={"projection": "polar"})
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    ax.set_theta_offset(math.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_ylim(*T_AXIS)

    # Reference band for the average range, plus the T=50 mean line.
    ax.fill_between(
        [i / 180 * math.pi for i in range(361)],
        T_MODERATE[0],
        T_MODERATE[1],
        color=GRIDLINE,
        alpha=0.75,
        linewidth=0,
        zorder=0,
    )
    ax.plot(
        [i / 180 * math.pi for i in range(361)],
        [50] * 361,
        color=BASELINE,
        linewidth=1,
        zorder=1,
    )

    ax.plot(closed_angles, closed_values, color=SERIES, linewidth=2, zorder=3)
    ax.fill(closed_angles, closed_values, color=SERIES, alpha=0.18, zorder=2)
    ax.scatter(angles, values, color=SERIES, s=44, zorder=4, edgecolors=SURFACE, linewidths=1.5)

    # Direct-label every vertex -- only five points, and the number is the message.
    # Offset each label radially outward so it never sits on the polygon edge.
    for angle, value in zip(angles, values):
        dx = 13 * math.sin(angle)
        dy = 13 * math.cos(angle)
        ax.annotate(
            fmt_number(f"{value:.0f}", persian_digits),
            xy=(angle, value),
            xytext=(dx, dy),
            textcoords="offset points",
            ha="center",
            va="center",
            fontsize=10,
            fontweight="bold",
            color=INK_PRIMARY,
        )

    ax.set_xticks(angles)
    ax.set_xticklabels(axis_labels, fontsize=11, color=INK_SECONDARY)
    ax.tick_params(axis="x", pad=14)
    # Put the radial scale midway between two axes, clear of the vertex labels.
    ax.set_rlabel_position(360 / n / 2)
    ticks = [20, 30, 40, 50, 60, 70, 80]
    ax.set_yticks(ticks)
    ax.set_yticklabels(
        [fmt_number(str(t), persian_digits) for t in ticks], fontsize=8, color=INK_MUTED
    )
    ax.grid(color=GRIDLINE, linewidth=1)
    ax.spines["polar"].set_color(GRIDLINE)

    ax.set_title(shape(text["radar_title"]), fontsize=13, color=INK_PRIMARY, pad=28,
                 fontweight="bold")
    fig.text(
        0.5,
        0.035,
        shape(text["radar_note"]),
        ha="center",
        fontsize=9,
        color=INK_MUTED,
    )

    fig.savefig(path, dpi=150, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)


def make_cbarq_bar_chart(
    scores: dict,
    path: str,
    threshold: float = 2.0,
    labels: dict = None,
    text: dict = None,
    persian_digits: bool = False,
):
    """Horizontal bars of C-BARQ trait scores, sorted high to low.
    Bars at or above `threshold` take the status color and are labeled.
    `labels` optionally maps trait -> display label (e.g. Persian)."""
    labels = labels or {}
    text = {**DEFAULT_CHART_TEXT, **(text or {})}
    thr_str = fmt_number(f"{threshold:g}", persian_digits)

    pairs = [(trait, value) for trait, value in scores.items() if value == value]  # drop NaN
    dropped = len(scores) - len(pairs)
    pairs.sort(key=lambda kv: kv[1])  # ascending -> largest at top in barh

    display = [labels.get(p[0], p[0]) for p in pairs]
    # With Persian labels the whole chart is mirrored: bars grow right-to-left
    # from the right edge and the trait names sit on the right, so it reads in
    # the same direction as the text.
    rtl = any(has_rtl(d) for d in display) or has_rtl(text["cbarq_title"])
    tick_labels = [shape(d) for d in display]
    values = [p[1] for p in pairs]
    flagged = [v >= threshold for v in values]
    colors = [STATUS_CRITICAL if f else SERIES for f in flagged]

    fig, ax = plt.subplots(figsize=(8.4, 0.42 * len(pairs) + 1.9))
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    ax.barh(range(len(pairs)), values, height=0.62, color=colors, zorder=3)

    # Mirrored layout pushes labels and annotations the other way.
    nudge = -1 if rtl else 1
    align = "right" if rtl else "left"

    ax.axvline(threshold, color=INK_MUTED, linewidth=1.5, linestyle=(0, (4, 3)), zorder=4)
    ax.annotate(
        shape(text["threshold_label"].format(value=thr_str)),
        xy=(threshold, len(pairs) - 0.3),
        xytext=(5 * nudge, 0),
        textcoords="offset points",
        fontsize=9,
        color=INK_MUTED,
        va="center",
        ha=align,
    )

    for i, (value, is_flagged) in enumerate(zip(values, flagged)):
        mark = "▲  " if (is_flagged and rtl) else ("  ▲" if is_flagged else "")
        label = (mark + fmt_number(f"{value:.1f}", persian_digits)) if rtl else (
            fmt_number(f"{value:.1f}", persian_digits) + mark
        )
        ax.annotate(
            label,
            xy=(value, i),
            xytext=(6 * nudge, 0),
            textcoords="offset points",
            va="center",
            ha=align,
            fontsize=9,
            fontweight="bold" if is_flagged else "normal",
            color=INK_PRIMARY if is_flagged else INK_SECONDARY,
        )

    ax.set_yticks(range(len(pairs)))
    ax.set_yticklabels(tick_labels, fontsize=10, color=INK_SECONDARY)
    ax.set_xlim(CBARQ_AXIS[0], CBARQ_AXIS[1] + 0.55)
    if rtl:
        ax.invert_xaxis()  # bars grow leftward from the right edge
        ax.yaxis.tick_right()
    xticks = [0, 1, 2, 3, 4]
    ax.set_xticks(xticks)
    ax.set_xticklabels([fmt_number(str(t), persian_digits) for t in xticks])
    ax.tick_params(axis="x", colors=INK_MUTED, labelsize=9)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel(shape(text["cbarq_xlabel"]), fontsize=9, color=INK_MUTED)

    ax.xaxis.grid(True, color=GRIDLINE, linewidth=1, zorder=0)
    ax.set_axisbelow(True)
    baseline_side = "right" if rtl else "left"
    for side in ("top", "right", "bottom", "left"):
        ax.spines[side].set_visible(side == baseline_side)
    ax.spines[baseline_side].set_color(BASELINE)

    ax.legend(
        handles=[
            Line2D([0], [0], marker="s", linestyle="", markersize=9, color=STATUS_CRITICAL,
                   label=shape(text["legend_above"].format(value=thr_str))),
            Line2D([0], [0], marker="s", linestyle="", markersize=9, color=SERIES,
                   label=shape(text["legend_below"])),
        ],
        loc="lower left" if rtl else "lower right",
        frameon=False,
        fontsize=9,
        labelcolor=INK_SECONDARY,
    )

    ax.set_title(shape(text["cbarq_title"]), fontsize=13, color=INK_PRIMARY, pad=14,
                 fontweight="bold", loc="right" if rtl else "left")
    if dropped:
        fig.text(
            0.99 if rtl else 0.01,
            0.01,
            shape(text["omitted_note"].format(n=fmt_number(str(dropped), persian_digits))),
            fontsize=8,
            color=INK_MUTED,
            ha="right" if rtl else "left",
        )

    fig.savefig(path, dpi=150, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)
