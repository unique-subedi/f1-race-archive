"""Render season-level race-model scores with motorsport-inspired typography."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]


def plot_season_scores(scores, output, font_directory, partial_season):
    background = "#101116"
    panel = "#17191f"
    foreground = "#f6f7fa"
    secondary = "#aab1bf"
    grid = "#30343e"
    driver_color = "#c6d0df"
    constructor_color = "#ff474e"
    headline = FontProperties(fname=font_directory / "BarlowCondensed-BoldItalic.ttf")
    body = FontProperties(fname=font_directory / "Barlow-Regular.ttf")
    label = FontProperties(fname=font_directory / "Barlow-SemiBold.ttf")
    series = (
        (1, driver_color, (0, (4, 2.7)), "Driver only"),
        (2, constructor_color, "-", "Constructor-season only"),
    )
    years = [record[0] for record in scores]
    has_partial_season = years[-1] == partial_season
    complete_count = len(years) - int(has_partial_season)

    with plt.rc_context(matplotlib.rcParamsDefault):
        figure, axis = plt.subplots(figsize=(10.4, 5.08), facecolor=background)
        figure.subplots_adjust(left=.077, right=.966, top=.741, bottom=.143)
        axis.set_facecolor(panel)
        axis.set_axisbelow(True)
        axis.grid(axis="y", color=grid, linewidth=.7)
        axis.axhline(0, color="#6d7584", linewidth=.85, zorder=1)
        for spine in axis.spines.values():
            spine.set_color(grid)
            spine.set_linewidth(.75)

        for column, color, pattern, _ in series:
            values = [record[column] for record in scores]
            axis.plot(years[:complete_count], values[:complete_count], color=color,
                      linewidth=1.75 if column == 1 else 2.2, linestyle=pattern,
                      solid_capstyle="round", zorder=3 + column)
            if has_partial_season:
                axis.plot(years[-2:], values[-2:], color=color, linewidth=1.65, linestyle=pattern,
                          alpha=.58, zorder=3 + column)
                axis.plot(years[-1], values[-1], marker="o", markersize=5, markerfacecolor=panel,
                          markeredgewidth=1.4, markeredgecolor=color, zorder=6)

        axis.set_xlim(years[0] - .9, years[-1] + .9)
        minimum = min(min(row[1:3]) for row in scores)
        maximum = max(max(row[1:3]) for row in scores)
        axis.set_ylim(min(-10, minimum - 3), max(89, maximum + 3))
        axis.set_yticks([-10, 0, 20, 40, 60, 80])
        axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:.0f}%".replace("-", "−")))
        axis.set_xticks(sorted({year for year in years if year % 10 == 0} | {years[-1]}))
        axis.tick_params(axis="both", colors=secondary, length=0, pad=7)
        for tick in [*axis.get_xticklabels(), *axis.get_yticklabels()]:
            tick.set_fontproperties(body)
            tick.set_fontsize(11)
        axis.set_xlabel("Season", color=secondary, labelpad=9, fontproperties=label, fontsize=10.5)

        figure.add_artist(Polygon(((.077, .965), (.113, .965), (.110, .957), (.077, .957)),
                                  closed=True, transform=figure.transFigure,
                                  facecolor=constructor_color, linewidth=0))
        figure.text(.075, .906, "DRIVER VS. CONSTRUCTOR", color=foreground, fontsize=26,
                    fontproperties=headline, va="center", linespacing=1)
        figure.text(.078, .844, "Classified Grand Prix finishes on held-out weekends",
                    color=secondary, fontproperties=body, fontsize=12, va="center")
        figure.text(.077, .771, "Variation in finishing order explained (%)",
                    color=foreground, fontproperties=label, fontsize=11.3, va="center")
        handles = [
            Line2D([], [], color=color, linestyle=pattern, linewidth=2, label=name)
            for _, color, pattern, name in series
        ]
        legend_font = label.copy()
        legend_font.set_size(10.4)
        figure.legend(handles=handles, loc="center right", bbox_to_anchor=(.966, .771), ncols=2,
                      frameon=False, labelcolor=foreground, prop=legend_font,
                      handlelength=2.3, handletextpad=.55, borderaxespad=0, columnspacing=1.45)
        if has_partial_season:
            note = ("2026 through the Las Vegas Grand Prix" if partial_season == 2026
                    else f"{partial_season} is a partial season")
            figure.text(.966, .046, note, ha="right", color=secondary,
                        fontproperties=body, fontsize=9.5)
        metadata = {"Title": "Driver vs. constructor by season",
                    "Description": "Variation in classified Formula 1 finishing order explained on held-out weekends."}
        figure.savefig(output, dpi=170, facecolor=background, metadata=metadata)
        plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "analysis" / "driver-vs-constructor-by-season.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "analysis" / "driver-vs-constructor-by-season.png")
    parser.add_argument("--partial-season", type=int, default=2026,
                        help="Mark this season as partial if it is the final year in the scores")
    args = parser.parse_args()
    with args.input.open(encoding="utf-8", newline="") as handle:
        scores = [
            (int(row["season"]), float(row["driver_r2_pct"]), float(row["constructor_season_r2_pct"]))
            for row in csv.DictReader(handle)
        ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    plot_season_scores(scores, args.output, ROOT / "analysis" / "fonts", args.partial_season)


if __name__ == "__main__":
    main()
