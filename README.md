# F1 Race Archive

![Formula 1 cars racing side by side on the opening lap at Sepang](analysis/assets/sepang-opening-lap.jpg)

<sub>2016 Malaysian Grand Prix opening lap · <a href="https://commons.wikimedia.org/wiki/File:2016_Malaysian_GP_opening_lap_1.jpg">Morio</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a> · cropped and resized</sub>

**1,170 Grands Prix · 1950 to 2026 Las Vegas**

Explore Formula 1 race and qualifying results, then follow individual weekends through lap times, running positions, pit stops and weather where available.

| Explore | What’s inside |
| --- | --- |
| [Archive](data/README.md) | [Browse by season](data/seasons/), [open the Grand Prix results CSV](data/grand_prix_results.csv), or look up fields and coverage. |
| [Research](analysis/README.md) | Driver versus constructor, championship careers, race-time dominance and forecasting experiments. |
| [Next-race model](analysis/selected-xgboost/README.md) | One XGBoost ranker, all 82 inputs, and a rolling backtest across 686 Grands Prix. |

## Run a forecast

With Python 3.12, fit the selected model from the prepared data. This example recreates the forecast for the 2026 Las Vegas Grand Prix.

```sh
python -m pip install -r modeling/requirements.txt
python scripts/fit_ranking_model.py --event-id 1170 --output /tmp/f1-forecast.csv
```

[Modeling and backtest guide](modeling/README.md) · [Rebuild the archive](data/README.md#rebuild-the-archive)

---

[Source verification](VERIFICATION.md) · [Attribution and licenses](ATTRIBUTION.md)
