# Source verification

Audit run on **November 27, 2026** against the archive built from F1DB v2026.21.0, through the 2026 Las Vegas Grand Prix. [Source credits and terms](ATTRIBUTION.md).

## Automated cross-check against Jolpica

| Session | Events in Jolpica | Entry matches within those events | Rank matches | Time matches |
| --- | ---: | ---: | ---: | --- |
| Grand Prix race | 1,170 / 1,170 | 26,238 / 27,753 | 16,543 / 16,585 (99.75%) | Elapsed 7,576 / 8,223 (92.13%). Gap 7,901 / 8,226 (96.05%). |
| Grand Prix qualifying | 539 / 1,170 | 11,417 / 11,469 | 11,066 / 11,311 (97.83%) | Best lap 11,088 / 11,128 (99.64%). |
| Sprint race | 30 / 30 | 612 / 612 | 564 / 567 (99.47%) | Elapsed and gap each 549 / 552 (99.46%). |
| Sprint qualifying | 23 / 24 | 468 / 468 | 464 / 464 (100%) | Best lap 466 / 466 (100%). |

Jolpica agreed on the winner of all **1,170 Grands Prix** and all **30 sprints**, including the shared Grand Prix wins. Its qualifying coverage spans all 2003–2026 races in the archive and 66 earlier events between 1994 and 2002. The FIA's final classification supplied the remaining 2024 Austrian Sprint qualifying check.

The verifier reads race, sprint and qualifying results from the November 9 open CSV dump and supplements the Las Vegas race and qualifying results through the live API. For qualifying, it uses the position from the driver's last recorded stage and the fastest eligible laps in the dump. The two datasets can draw on common underlying records. Agreement measures consistency across sources. [Jolpica dump documentation](https://github.com/jolpica/jolpica-f1/blob/main/docs/database_dumps.md), [results endpoint](https://github.com/jolpica/jolpica-f1/blob/main/docs/endpoints/results.md), [qualifying endpoint](https://github.com/jolpica/jolpica-f1/blob/main/docs/endpoints/qualifying.md).

Events are matched by season and round. Within an event, the verifier matches driver names or surname and date of birth. It allows for documented aliases and prefers the same car number where there are multiple entries. The finish-rank and timing denominators count matched entries for which both sources have the relevant values. Timing agreement is exact at millisecond precision. Gaps are calculated against the classified winner in each source. Qualifying best-lap checks exclude multi-lap classification totals. The constructor check compares normalized labels or IDs. Older constructor labels can include an engine or entrant name, such as Jolpica's “Cooper-Climax” for the archive's “Cooper.”

## Checks against official results

| Event | What the official source shows |
| --- | --- |
| 1950 British Grand Prix | Nino Farina qualified first in 1:50.800 and won in 2:13:23.600. Both values match the archive. [Qualifying](https://www.formula1.com/en/results/1950/races/94/great-britain/qualifying), [race](https://www.formula1.com/en/results/1950/races). |
| 1951 Italian Grand Prix | Formula 1 and the archive give José Froilán González a gap of 44.600 seconds. Jolpica's elapsed times yield 24.600 seconds. [Formula 1 race classification](https://www.formula1.com/en/results/1951/races/107/italy/race-result). |
| 1983 Brazilian Grand Prix | The archive and Formula 1 put Niki Lauda third and leave second place vacant. Jolpica lists him second. [Formula 1 race classification](https://www.formula1.com/en/results/1983/races/9/brazil/race-result). |
| 1994 Pacific Grand Prix | Formula 1 and the archive give Roland Ratzenberger a best lap of 1:16.356. Jolpica gives 1:16.536. [Formula 1 qualifying session 2](https://www.formula1.com/en/results/1994/races/606/pacific/qualifying/2). |
| 2005 Monaco Grand Prix | Kimi Räikkönen's 2:30.323 aggregate and 1:13.644 single lap match the archive's separate timing fields. [Overall qualifying](https://www.formula1.com/en/results/2005/races/776/monaco/qualifying/0), [qualifying session 1](https://www.formula1.com/en/results/2005/races/776/monaco/qualifying/1). |
| 2023 Qatar Sprint | Lance Stroll was 15th after a five-second penalty, 29.523 seconds behind the winner, as recorded in the archive. Jolpica lists him 13th with a 24.523-second gap calculated from its elapsed times. [FIA final classification](https://www.fia.com/sites/default/files/decision-document/2023%20Qatar%20Grand%20Prix%20-%20Final%20Sprint%20Classification.pdf). |
| 2024 Austrian Sprint qualifying | All 20 ranks and recorded stage times match the FIA final classification. [FIA final classification](https://www.fia.com/sites/default/files/decision-document/2024%20Austrian%20Grand%20Prix%20-%20Final%20Sprint%20Qualifying%20Classification.pdf). |
| 2024 Belgian Grand Prix | Lewis Hamilton won after a disqualification. The FIA's elapsed times give Oscar Piastri a 0.647-second gap to Hamilton, which matches the archive's gap to the classified winner. [FIA final classification](https://www.fia.com/sites/default/files/decision-document/2024%20Belgian%20Grand%20Prix%20-%20Final%20Race%20Classification.pdf). |
| 2025 Chinese Grand Prix Sprint | Lewis Hamilton's sprint qualifying P1 and 1:30.849 lap, then his sprint win in 30:39.965, match the archive. [FIA sprint qualifying](https://www.fia.com/system/files/decision-document/2025_chinese_grand_prix_-_final_sprint_qualifying_classification.pdf), [FIA sprint](https://www.fia.com/system/files/decision-document/2025_chinese_grand_prix_-_final_sprint_classification.pdf). |
| 2026 Las Vegas Grand Prix | Kimi Antonelli qualified first in 1:33.893 and started sixth. Max Verstappen started first and won in 1:27:39.624. Lando Norris finished 0.639 seconds behind. The archive matches the published classifications. [FIA qualifying](https://www.fia.com/system/files/decision-document/2026_las_vegas_grand_prix_-_final_qualifying_classification.pdf), [Formula 1 grid](https://www.formula1.com/en/results/2026/races/1300/las-vegas/starting-grid), [FIA race](https://www.fia.com/system/files/decision-document/2026_las_vegas_grand_prix_-_final_race_classification.pdf). |

## Corrections made during verification

- **2005 Monaco qualifying.** Formula 1 marks Juan Pablo Montoya's 1:14.858 in session one as deleted. The archive now leaves his session-one time and overall best lap blank. [Formula 1 qualifying session 1](https://www.formula1.com/en/results/2005/races/776/monaco/qualifying/1).
- **2026 Miami Sprint qualifying.** The FIA deleted Alexander Albon's fastest SQ1 lap for track limits. Its final classification places him 19th with a 1:31.322 SQ1 and no SQ2 result. The archive now excludes the 1:30.216 SQ2 time and reports 1:31.322 as his best lap. [FIA final classification](https://www.fia.com/system/files/decision-document/2026_miami_grand_prix_-_final_sprint_qualifying_classification.pdf).

## Reproduce the comparison

```sh
python3 scripts/verify_sources.py --details .cache/source-discrepancies.csv
```

The first run downloads the reference data into `.cache/source-audit`. A repeat run can use `--offline` with that cache. For a fresh comparison, pass a new directory to `--cache`. Jolpica's live API and rolling dump can change, so a later download can produce different counts. The original dump SHA-256 was `d322ad30ece51acc51c724cfaed02beaaf03193e3ea98d67fd77fc1f5d7160fc`. The optional details CSV lists missing sessions, unmatched entries and competing values for local review.
