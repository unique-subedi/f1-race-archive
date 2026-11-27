"""Plot calendar-adjusted percentiles for champions’ first win and first title."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import patheffects
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon

from analyze import read_rows
from build_data import RELEASE, ROOT

OUTPUT = ROOT / "analysis/champions"
# Champions on the official 2026 grid as of the Qatar Grand Prix.
GRID_CHAMPIONS = {
    "Fernando Alonso", "Kimi Antonelli", "Lewis Hamilton", "Lando Norris", "Max Verstappen",
}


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

    fig, ax = plt.subplots(figsize=(12.6, 7.45), facecolor=background)
    fig.subplots_adjust(left=.086, right=.96, top=.799, bottom=.145)
    ax.set_facecolor(panel)
    ax.set_axisbelow(True)
    ax.grid(axis="both", color=grid, linewidth=.7)
    for spine in ax.spines.values():
        spine.set_color(grid)
        spine.set_linewidth(.75)

    ax.plot([0, 100], [0, 100], color="#6a7383", linestyle=(0, (4, 4)),
            linewidth=.8, zorder=2)
    # Offsets keep surname labels clear of adjacent points.
    offsets = {
        "Nino Farina": (-1.0, 0, "right"),
        "Juan Manuel Fangio": (0.6, 3.5, "center"),
        "Jacques Villeneuve": (1.0, 0.5, "left"),
        "Lewis Hamilton": (-0.9, -2.6, "right"),
        "Emerson Fittipaldi": (1.0, -1.2, "left"),
        "Alberto Ascari": (1.0, 0.8, "left"),
        "Kimi Antonelli": (1.15, 0.2, "left"),
        "Michael Schumacher": (1.2, 0.3, "left"),
        "Denny Hulme": (-1.05, 0.3, "right"),
        "Jack Brabham": (-1.0, 0.7, "right"),
        "Phil Hill": (-1.05, -0.2, "right"),
        "Nelson Piquet": (-1.0, 0.7, "right"),
        "Jim Clark": (-1.0, 0.6, "right"),
        "James Hunt": (-1.0, -0.4, "right"),
        "Fernando Alonso": (-1.0, 0.5, "right"),
        "John Surtees": (-1.0, 0.2, "right"),
        "Niki Lauda": (-1.0, 0.3, "right"),
        "Keke Rosberg": (1.1, 0.4, "left"),
        "Jackie Stewart": (1.0, 0.1, "left"),
        "Alain Prost": (-1.05, 0.8, "right"),
        "Mike Hawthorn": (1.15, 0.7, "left"),
        "Jody Scheckter": (1.15, -1.3, "left"),
        "Mario Andretti": (1.1, 0.4, "left"),
        "Ayrton Senna": (-1.1, 0.7, "right"),
        "Max Verstappen": (1.1, 0.3, "left"),
        "Jenson Button": (1.0, 0.7, "left"),
        "Nico Rosberg": (1.0, -1.0, "left"),
    }
    for row in champions:
        name = row["driver"]
        on_grid = name in GRID_CHAMPIONS
        x = float(row["first_win_pace_percentile"])
        y = float(row["first_title_pace_percentile"])
        ax.plot(
            x, y, marker="o", linestyle="none", markersize=7.6 if on_grid else 5.1,
            markerfacecolor=red if on_grid else light, markeredgecolor=panel,
            markeredgewidth=.55, zorder=4,
        )
        dx, dy, align = offsets.get(name, (1.05, 0.35, "left"))
        surname = name.rsplit(" ", 1)[-1]
        ax.text(
            x + dx, y + dy, surname, ha=align, va="center",
            color=red if on_grid else foreground, fontproperties=label,
            fontsize=12.1 if on_grid else 10.8, zorder=5,
            path_effects=[patheffects.withStroke(linewidth=2.4, foreground=panel)],
        )

    ax.set(xlim=(-4, 108), ylim=(-5, 105),
           xticks=range(0, 101, 25), yticks=range(0, 101, 25))
    ax.tick_params(axis="both", colors=secondary, length=0, pad=7)
    for tick in [*ax.get_xticklabels(), *ax.get_yticklabels()]:
        tick.set_fontproperties(body)
        tick.set_fontsize(11)
    ax.set_xlabel("Percentile for time to first win", color=foreground, labelpad=10,
                  fontproperties=label, fontsize=11.2)

    fig.add_artist(Polygon(((.086, .957), (.124, .957), (.121, .949), (.086, .949)),
                           closed=True, transform=fig.transFigure, facecolor=red, linewidth=0))
    fig.text(.085, .914, "THE ROAD TO A FIRST TITLE", color=foreground, fontsize=26,
             fontproperties=headline, va="center")
    subtitle = f"{len(champions)} Formula 1 world champions through the 2026 Mexico City Grand Prix"
    fig.text(.087, .867, subtitle, color=secondary, fontproperties=body, fontsize=12.4, va="center")
    grid_key = Line2D([], [], marker="o", color=red, linestyle="none", markersize=6,
                      label="On the 2026 grid")
    legend_font = label.copy()
    legend_font.set_size(12)
    fig.legend(handles=[grid_key], loc="center right", bbox_to_anchor=(.96, .867),
               frameon=False, labelcolor=red, prop=legend_font,
               borderaxespad=0, handletextpad=.35)
    fig.text(.086, .822, "Percentile for time to first title",
             color=foreground, fontproperties=label, fontsize=11.2, va="center")
    fig.text(.96, .822, "Higher percentile = reached the milestone sooner",
             color=secondary, fontproperties=body, fontsize=11.2, va="center", ha="right")
    fig.text(.086, .047, "One start counts as 1 ÷ that season’s Grand Prix count  •  Indianapolis 500 excluded",
             color=secondary, fontproperties=body, fontsize=9.8)
    fig.text(.96, .047, f"Source  F1DB {RELEASE}", color=secondary, ha="right",
             fontproperties=body, fontsize=9.8)
    fig.savefig(output, dpi=160, facecolor=background,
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
