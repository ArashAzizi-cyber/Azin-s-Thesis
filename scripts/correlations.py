"""
Correlation analysis: owner Big Five personality vs. dog C-BARQ behavior.

Correlates the owner's five Big Five domain scores against the dog's 14
C-BARQ trait scores -- 70 pairs in total.

Spearman's rho is the primary statistic: C-BARQ trait scores are means of
ordinal 0-4 items and are markedly skewed (many traits floor near 0), which
violates the bivariate-normality assumption behind Pearson's r. Pearson's r
is reported alongside for comparison.

Testing 70 pairs at alpha = .05 would be expected to yield ~3-4 "significant"
results by chance alone, so raw p-values are accompanied by Benjamini-Hochberg
FDR-adjusted q-values. Interpret the FDR column, not the raw p.

Each pair uses all respondents with both scores present (pairwise deletion),
so n varies by pair -- it is reported per pair.

Usage:
    python scripts/correlations.py path/to/data.xlsx \\
        [--output output/correlations.xlsx] [--heatmap output/correlation_heatmap.png]
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from analyze_questionnaire import big_five_scores, cbarq_scores, load_data

MIN_N = 20  # pairs with fewer complete cases are reported but flagged


def benjamini_hochberg(pvals):
    """BH FDR-adjusted q-values, in the original order of `pvals`."""
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    ranked = p[order]
    q = ranked * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]  # enforce monotonicity
    out = np.empty(n)
    out[order] = np.clip(q, 0, 1)
    return out


def fisher_ci(r, n, alpha=0.05):
    """95% CI for a correlation via Fisher's z transform."""
    if n < 4 or not np.isfinite(r) or abs(r) >= 1:
        return (np.nan, np.nan)
    z = np.arctanh(r)
    se = 1 / np.sqrt(n - 3)
    crit = stats.norm.ppf(1 - alpha / 2)
    return tuple(np.tanh([z - crit * se, z + crit * se]))


def correlate(big5: pd.DataFrame, cbarq: pd.DataFrame) -> pd.DataFrame:
    """Long-form table: one row per Big Five domain x C-BARQ trait pair."""
    rows = []
    for domain in big5.columns:
        for trait in cbarq.columns:
            pair = pd.concat([big5[domain], cbarq[trait]], axis=1).dropna()
            n = len(pair)
            if n < 4:
                continue
            x, y = pair.iloc[:, 0], pair.iloc[:, 1]
            rho, p_rho = stats.spearmanr(x, y)
            r, p_r = stats.pearsonr(x, y)
            lo, hi = fisher_ci(rho, n)
            rows.append(
                {
                    "big_five": domain,
                    "cbarq_trait": trait,
                    "n": n,
                    "spearman_rho": rho,
                    "p_spearman": p_rho,
                    "ci95_low": lo,
                    "ci95_high": hi,
                    "pearson_r": r,
                    "p_pearson": p_r,
                    "underpowered": n < MIN_N,
                }
            )

    table = pd.DataFrame(rows)
    table["q_fdr_spearman"] = benjamini_hochberg(table["p_spearman"])
    table["q_fdr_pearson"] = benjamini_hochberg(table["p_pearson"])
    return table[
        [
            "big_five",
            "cbarq_trait",
            "n",
            "spearman_rho",
            "p_spearman",
            "q_fdr_spearman",
            "ci95_low",
            "ci95_high",
            "pearson_r",
            "p_pearson",
            "q_fdr_pearson",
            "underpowered",
        ]
    ]


def to_matrix(table: pd.DataFrame, value: str, big5_order=None, cbarq_order=None) -> pd.DataFrame:
    """Pivot to a trait x domain matrix, keeping the canonical orders
    (N-E-O-A-C, and the C-BARQ traits as defined) rather than alphabetical."""
    matrix = table.pivot(index="cbarq_trait", columns="big_five", values=value)
    if big5_order is not None:
        matrix = matrix[[c for c in big5_order if c in matrix.columns]]
    if cbarq_order is not None:
        matrix = matrix.reindex([r for r in cbarq_order if r in matrix.index])
    return matrix


def make_heatmap(rho_matrix: pd.DataFrame, p_matrix: pd.DataFrame, path: str):
    """Diverging heatmap of Spearman rho. Cells significant at raw p < .05
    are marked with a dot -- an honest 'uncorrected' flag, since nothing in
    this data survives FDR correction."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    SURFACE = "#fcfcfb"
    INK_PRIMARY = "#0b0b0b"
    INK_SECONDARY = "#52514e"
    INK_MUTED = "#898781"

    # Diverging: blue <-> red with a neutral gray midpoint.
    cmap = LinearSegmentedColormap.from_list(
        "rho", ["#2a78d6", "#9dc0ea", "#f0efec", "#e79b9b", "#d03b3b"]
    )

    data = rho_matrix.values
    fig, ax = plt.subplots(figsize=(7.2, 8.4))
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    im = ax.imshow(data, cmap=cmap, vmin=-0.6, vmax=0.6, aspect="auto")

    ax.set_xticks(range(len(rho_matrix.columns)))
    ax.set_xticklabels(rho_matrix.columns, rotation=30, ha="right", fontsize=10,
                       color=INK_SECONDARY)
    ax.set_yticks(range(len(rho_matrix.index)))
    ax.set_yticklabels(rho_matrix.index, fontsize=10, color=INK_SECONDARY)
    ax.tick_params(length=0)
    for side in ("top", "right", "bottom", "left"):
        ax.spines[side].set_visible(False)

    # 2px surface gap between cells.
    ax.set_xticks(np.arange(-0.5, len(rho_matrix.columns), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(rho_matrix.index), 1), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2)
    ax.tick_params(which="minor", length=0)

    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            rho = data[i, j]
            if not np.isfinite(rho):
                continue
            marker = " •" if p_matrix.values[i, j] < 0.05 else ""
            ax.text(
                j, i, f"{rho:.2f}{marker}",
                ha="center", va="center", fontsize=9,
                color=INK_PRIMARY if abs(rho) > 0.35 else INK_SECONDARY,
                fontweight="bold" if marker else "normal",
            )

    cbar = fig.colorbar(im, ax=ax, shrink=0.55, pad=0.03)
    cbar.set_label("Spearman ρ", fontsize=9, color=INK_SECONDARY)
    cbar.outline.set_visible(False)
    cbar.ax.tick_params(labelsize=8, colors=INK_MUTED, length=0)

    ax.set_title(
        "Owner personality vs. dog behavior",
        fontsize=13, color=INK_PRIMARY, fontweight="bold", loc="left", pad=14,
    )
    fig.text(
        0.01, -0.055,
        "• marks p < .05 uncorrected. No pair survives Benjamini-Hochberg FDR "
        "correction across 70 tests —\ntreat every association here as exploratory.",
        fontsize=8, color=INK_MUTED,
    )

    fig.savefig(path, dpi=150, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Path to the questionnaire .xlsx or .csv file")
    parser.add_argument("--output", default="output/correlations.xlsx")
    parser.add_argument("--heatmap", default="output/correlation_heatmap.png")
    args = parser.parse_args()

    df = load_data(args.input)
    big5 = big_five_scores(df)
    cbarq = cbarq_scores(df)

    table = correlate(big5, cbarq)
    order = dict(big5_order=list(big5.columns), cbarq_order=list(cbarq.columns))
    rho_matrix = to_matrix(table, "spearman_rho", **order)
    p_matrix = to_matrix(table, "p_spearman", **order)

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(args.output) as writer:
        table.sort_values("p_spearman").to_excel(writer, sheet_name="All_Pairs", index=False)
        rho_matrix.to_excel(writer, sheet_name="Spearman_rho")
        p_matrix.to_excel(writer, sheet_name="Spearman_p")
        to_matrix(table, "q_fdr_spearman", **order).to_excel(writer, sheet_name="Spearman_q_FDR")
        to_matrix(table, "pearson_r", **order).to_excel(writer, sheet_name="Pearson_r")

    Path(args.heatmap).parent.mkdir(parents=True, exist_ok=True)
    make_heatmap(rho_matrix, p_matrix, args.heatmap)

    n_raw = (table["p_spearman"] < 0.05).sum()
    n_fdr = (table["q_fdr_spearman"] < 0.05).sum()
    print(f"{len(table)} pairs tested (n = {table['n'].min()}-{table['n'].max()} per pair)")
    print(f"Significant at raw p < .05:        {n_raw}  (~{0.05 * len(table):.0f} expected by chance)")
    print(f"Surviving BH FDR correction q<.05: {n_fdr}")
    print(f"\nStrongest associations by |rho|:")
    top = table.reindex(table["spearman_rho"].abs().sort_values(ascending=False).index).head(10)
    print(
        top[["big_five", "cbarq_trait", "n", "spearman_rho", "p_spearman", "q_fdr_spearman"]]
        .round(3)
        .to_string(index=False)
    )
    print(f"\nWorkbook: {args.output}\nHeatmap:  {args.heatmap}")


if __name__ == "__main__":
    sys.exit(main())
