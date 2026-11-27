"""Plot calendar-adjusted percentiles for champions’ first win and first title."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Polygon

from analyze import read_rows
from build_data import RELEASE, ROOT

OUTPUT = ROOT / "analysis/champions"


def plot(champions, output, font_dir):
    background = "#101116"
    panel = "#17191f"
    foreground = "#f6f7fa"
    secondary = "#afb6c3"
    grid = "#30343e"
    light = "#c6d0df"
    red = "#ff565d"
    headline = FontProperties(fname=font_dir / "BarlowCondensed-BoldItalic.ttf")
    body = FontProperties(fname=font_dir / "Barlow-Regular.ttf")
    label = FontProperties(fname=font_dir / "Barlow-SemiBold.ttf")

    fig, ax = plt.subplots(figsize=(9.8, 5.6), facecolor=background)
    fig.subplots_adjust(left=.099, right=.96, top=.751, bottom=.169)
    ax.set_facecolor(panel)
    ax.set_axisbelow(True)
    ax.grid(axis="both", color=grid, linewidth=.7)
    for spine in ax.spines.values():
        spine.set_color(grid)
        spine.set_linewidth(.75)

    ax.plot([0, 100], [0, 100], color="#6a7383", linestyle=(0, (4, 4)),
            linewidth=.8, zorder=2)
    annotations = {
        "Lewis Hamilton": (82, 85, "right"),
        "Max Verstappen": (68, 13, "left"),
        "Jackie Stewart": (90, 43, "left"),
        "Keke Rosberg": (13, 62, "left"),
        "Nigel Mansell": (20, 4, "left"),
        "Lando Norris": (4, 35, "left"),
        "Jenson Button": (0, 47, "left"),
    }
    for highlighted in (False, True):
        rows = [row for row in champions if (row["driver"] in annotations) == highlighted]
        ax.scatter([float(row["first_win_pace_percentile"]) for row in rows],
                   [float(row["first_title_pace_percentile"]) for row in rows],
                   s=44 if highlighted else 32, color=red if highlighted else light,
                   edgecolors=panel, linewidths=.55, zorder=3)

    for row in champions:
        driver = row["driver"]
        if driver not in annotations:
            continue
        x_text, y_text, alignment = annotations[driver]
        ax.annotate(driver,
                    xy=(float(row["first_win_pace_percentile"]), float(row["first_title_pace_percentile"])),
                    xytext=(x_text, y_text), textcoords="data",
                    color=foreground, fontproperties=label, fontsize=10.0,
                    ha=alignment, va="center", zorder=4,
                    arrowprops=dict(arrowstyle="-", color="#8791a2", linewidth=.65,
                                    shrinkA=3, shrinkB=4))

    ax.set(xlim=(-3, 104), ylim=(-4, 105),
           xticks=range(0, 101, 25), yticks=range(0, 101, 25))
    ax.tick_params(axis="both", colors=secondary, length=0, pad=7)
    for tick in [*ax.get_xticklabels(), *ax.get_yticklabels()]:
        tick.set_fontproperties(body)
        tick.set_fontsize(11)
    ax.set_xlabel("Percentile for time to first win", color=foreground, labelpad=10,
                  fontproperties=label, fontsize=11.2)

    fig.add_artist(Polygon(((.099, .957), (.137, .957), (.134, .947), (.099, .947)),
                           closed=True, transform=fig.transFigure, facecolor=red, linewidth=0))
    fig.text(.098, .9, "THE ROAD TO A FIRST TITLE", color=foreground, fontsize=26,
             fontproperties=headline, va="center")
    fig.text(.101, .841, f"{len(champions)} Formula 1 world champions, 1950–2025",
             color=secondary, fontproperties=body, fontsize=12.4, va="center")
    fig.text(.099, .779, "Percentile for time to first title",
             color=foreground, fontproperties=label, fontsize=11.2, va="center")
    fig.text(.96, .779, "Higher percentile = reached the milestone sooner",
             color=secondary, fontproperties=body, fontsize=11.2, va="center", ha="right")
    fig.text(.099, .042, "One start counts as 1 ÷ that season’s Grand Prix count  •  Indianapolis 500 excluded",
             color=secondary, fontproperties=body, fontsize=9.8)
    fig.text(.96, .042, f"Source  F1DB {RELEASE}", color=secondary, ha="right",
             fontproperties=body, fontsize=9.8)
    fig.savefig(output, dpi=170, facecolor=background,
                metadata={"Title": "The road to a first Formula 1 title"})
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=OUTPUT / "championship-milestone-percentiles.csv")
    parser.add_argument("--output", type=Path, default=OUTPUT / "championship-milestone-percentiles.png")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    plot(read_rows(args.input), args.output, ROOT / "analysis/fonts")


if __name__ == "__main__":
    main()
