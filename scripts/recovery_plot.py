from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

TEAL = "#4C72B0"
AMBER = "#B44A3F"
INK = "#202020"
GREY = "#666666"
GRID = "#D6D6D6"


def draw_recovery(summary: dict[str, Any], output_path: Path) -> None:
    """Render the distribution and line summaries from computed results."""
    stations = summary["stations"]
    line_medians = summary["line_medians"]
    median = float(summary["median_recovery"])
    weighted = float(summary["weighted_recovery"])

    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10.5,
            "axes.titlesize": 12.2,
            "axes.labelsize": 10.5,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "axes.edgecolor": GREY,
            "axes.labelcolor": INK,
            "text.color": INK,
            "xtick.color": GREY,
            "ytick.color": GREY,
        }
    )

    figure, (left, right) = plt.subplots(
        1,
        2,
        figsize=(9, 3.15),
        dpi=220,
        gridspec_kw={"width_ratios": [1.05, 1]},
    )
    figure.patch.set_facecolor("white")

    low = int(np.floor(stations["recovery"].min() / 10) * 10)
    high = int(np.ceil(stations["recovery"].max() / 10) * 10)
    bins = np.arange(low, high + 10, 10)
    left.hist(
        stations["recovery"],
        bins=bins,
        color=TEAL,
        edgecolor="white",
        linewidth=0.8,
    )
    left.axvline(median, color=INK, linewidth=1.4)
    left.text(
        0.97,
        0.95,
        f"Median {median:.1f}%\nWeighted {weighted:.1f}%",
        transform=left.transAxes,
        ha="right",
        va="top",
        fontsize=9.5,
        color=INK,
        bbox={"facecolor": "white", "edgecolor": GRID, "pad": 4},
    )
    left.set_title("Distribution of station recovery", loc="left")
    left.set_xlabel("2025 entries / 2019 entries (%)")
    left.set_ylabel("Number of stations")
    left.set_xlim(low, high)
    left.grid(axis="y", color=GRID, linewidth=0.6, alpha=0.8)
    left.set_axisbelow(True)

    colors = [AMBER if value < median else TEAL for value in line_medians]
    right.barh(line_medians.index.astype(str), line_medians.values, color=colors)
    for index, value in enumerate(line_medians.values):
        right.text(value + 1.2, index, f"{value:.1f}%", va="center", fontsize=9.5)
    right.axvline(median, color=INK, linewidth=1.2, linestyle="--")
    right.set_title("Median recovery by reporting group", loc="left")
    right.set_xlabel("Median station recovery (%)")
    right.set_xlim(0, max(100, float(line_medians.max()) + 12))
    right.grid(axis="x", color=GRID, linewidth=0.6, alpha=0.8)
    right.set_axisbelow(True)

    for axis in (left, right):
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)

    figure.tight_layout(pad=1.4, w_pad=2.4)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(figure)
