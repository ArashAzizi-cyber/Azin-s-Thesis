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

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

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


def make_radar_chart(t_scores: dict, path: str, title: str = "Your Big Five profile (T-scores)"):
    """Radar of the five domain T-scores. `t_scores` maps domain -> T value."""
    labels = list(t_scores.keys())
    values = [t_scores[k] for k in labels]
    n = len(labels)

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
            f"{value:.0f}",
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
    ax.set_xticklabels(labels, fontsize=11, color=INK_SECONDARY)
    ax.tick_params(axis="x", pad=14)
    # Put the radial scale midway between two axes, clear of the vertex labels.
    ax.set_rlabel_position(360 / n / 2)
    ax.set_yticks([20, 30, 40, 50, 60, 70, 80])
    ax.set_yticklabels(["20", "30", "40", "50", "60", "70", "80"], fontsize=8, color=INK_MUTED)
    ax.grid(color=GRIDLINE, linewidth=1)
    ax.spines["polar"].set_color(GRIDLINE)

    ax.set_title(title, fontsize=13, color=INK_PRIMARY, pad=28, fontweight="bold")
    fig.text(
        0.5,
        0.035,
        f"Shaded band = average range (T {T_MODERATE[0]}–{T_MODERATE[1]})",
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
    title: str = "Your dog's C-BARQ behavior profile",
):
    """Horizontal bars of C-BARQ trait scores, sorted high to low.
    Bars at or above `threshold` take the status color and are labeled."""
    pairs = [(trait, value) for trait, value in scores.items() if value == value]  # drop NaN
    dropped = len(scores) - len(pairs)
    pairs.sort(key=lambda kv: kv[1])  # ascending -> largest at top in barh

    labels = [p[0] for p in pairs]
    values = [p[1] for p in pairs]
    flagged = [v >= threshold for v in values]
    colors = [STATUS_CRITICAL if f else SERIES for f in flagged]

    fig, ax = plt.subplots(figsize=(8.4, 0.42 * len(pairs) + 1.9))
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    ax.barh(range(len(pairs)), values, height=0.62, color=colors, zorder=3)

    ax.axvline(threshold, color=INK_MUTED, linewidth=1.5, linestyle=(0, (4, 3)), zorder=4)
    ax.annotate(
        f"threshold {threshold:g}",
        xy=(threshold, len(pairs) - 0.3),
        xytext=(5, 0),
        textcoords="offset points",
        fontsize=9,
        color=INK_MUTED,
        va="center",
    )

    for i, (value, is_flagged) in enumerate(zip(values, flagged)):
        ax.annotate(
            f"{value:.1f}" + ("  ▲" if is_flagged else ""),
            xy=(value, i),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=9,
            fontweight="bold" if is_flagged else "normal",
            color=INK_PRIMARY if is_flagged else INK_SECONDARY,
        )

    ax.set_yticks(range(len(pairs)))
    ax.set_yticklabels(labels, fontsize=10, color=INK_SECONDARY)
    ax.set_xlim(CBARQ_AXIS[0], CBARQ_AXIS[1] + 0.55)
    ax.set_xticks([0, 1, 2, 3, 4])
    ax.tick_params(axis="x", colors=INK_MUTED, labelsize=9)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Score (0 = never / none, 4 = always / severe)", fontsize=9, color=INK_MUTED)

    ax.xaxis.grid(True, color=GRIDLINE, linewidth=1, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(BASELINE)

    ax.legend(
        handles=[
            Line2D([0], [0], marker="s", linestyle="", markersize=9, color=STATUS_CRITICAL,
                   label=f"At or above threshold ({threshold:g})"),
            Line2D([0], [0], marker="s", linestyle="", markersize=9, color=SERIES,
                   label="Below threshold"),
        ],
        loc="lower right",
        frameon=False,
        fontsize=9,
        labelcolor=INK_SECONDARY,
    )

    ax.set_title(title, fontsize=13, color=INK_PRIMARY, pad=14, fontweight="bold", loc="left")
    if dropped:
        fig.text(
            0.01,
            0.01,
            f"{dropped} trait(s) omitted: not enough answered items to score.",
            fontsize=8,
            color=INK_MUTED,
        )

    fig.savefig(path, dpi=150, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)
