# Sources and acknowledgments

## F1DB

Thank you to **Marcel Overdijk and the F1DB contributors**. F1DB **v2026.21.0** supplies the historical race, qualifying and sprint classifications, driver and constructor names, and event metadata used to build the CSVs. F1DB is published under **Creative Commons Attribution 4.0 International (CC BY 4.0)**. [F1DB project](https://github.com/f1db/f1db), [pinned release](https://github.com/f1db/f1db/releases/tag/v2026.21.0), [license](https://creativecommons.org/licenses/by/4.0/).

F1 Race Archive joins the original tables, adds readable names, selects the fastest documented single qualifying lap, and calculates gaps to the classified winner. The archive also applies the two qualifying time exclusions documented in the audit. [Data fields and build instructions](data/README.md#reading-the-csvs), [documented corrections](VERIFICATION.md#corrections-made-during-verification).

## Jolpica-F1

Thank you to the **Jolpica-F1 maintainers and contributors** for continuing the Ergast-compatible API and publishing reference data. The audit uses the **November 9, 2026** delayed CSV dump and the API results for the **2026 Las Vegas Grand Prix** to cross-check F1DB. Jolpica's API data is published under **Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)**. The verifier downloads the reference data to a local cache. [Jolpica-F1 project](https://github.com/jolpica/jolpica-f1), [dump documentation](https://github.com/jolpica/jolpica-f1/blob/main/docs/database_dumps.md), [terms of use](https://github.com/jolpica/jolpica-f1/blob/main/TERMS.md), [verification report](VERIFICATION.md#automated-cross-check-against-jolpica).

## Formula 1

**Formula 1's official results archive** supplied race, grid and qualifying spot checks, including the published note on Juan Pablo Montoya's deleted lap at Monaco in 2005. The results archive also corroborated the 2025 Hungarian qualifying and 2002 United States race examples in the findings report. [Formula 1 results archive](https://www.formula1.com/en/results), [official results cited in the audit](VERIFICATION.md#checks-against-official-results), [2005 Monaco qualifying](https://www.formula1.com/en/results/2005/races/776/monaco/qualifying/1), [2025 Hungary qualifying](https://www.formula1.com/en/results/2025/races/1266/hungary/qualifying), [2002 United States race](https://www.formula1.com/en/results/2002/races/735/united-states/race-result).

## Fédération Internationale de l’Automobile (FIA)

The **FIA's final classifications and stewards’ documents** supplied official checks for race and sprint timing, penalties, disqualifications and qualifying results. The 2026 Miami Sprint qualifying classification supports the correction to Alexander Albon's best lap. [FIA Formula One World Championship](https://www.fia.com/events/fia-formula-one-world-championship/season-2026/2026-fia-formula-one-world-championship), [FIA documents cited in the audit](VERIFICATION.md#checks-against-official-results), [2026 Miami Sprint qualifying final classification](https://www.fia.com/system/files/decision-document/2026_miami_grand_prix_-_final_sprint_qualifying_classification.pdf).

## Championship and dominance analysis

F1DB supplies season standings, championship-deciding rounds, entrant identities and the timing used for the championship analyses. Formula 1's results and season reviews corroborate the examples, and the FIA sporting regulations document the championship countback rules. [Analysis and example sources](CHAMPIONS.md), [FIA sporting regulations](https://api.fia.com/system/files/documents/fia_2025_formula_1_sporting_regulations_-_issue_5_-_2025-04-30.pdf).

## Chart typography

The driver-versus-constructor and championship milestone charts use **Barlow and Barlow Condensed** by the Barlow Project Authors. The included font files are distributed under the SIL Open Font License 1.1. [Barlow project](https://github.com/jpt/barlow), [included license](analysis/fonts/OFL.txt).

## Cover photograph

The README cover shows the opening lap of the **2016 Malaysian Grand Prix** at Sepang. Morio took the original photograph. The repository copy is cropped and resized and carries the original CC BY-SA 4.0 license. [Original photograph](https://commons.wikimedia.org/wiki/File:2016_Malaysian_GP_opening_lap_1.jpg), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## Race and Sprint timing

The detailed [timing sources and acknowledgments](data/seasons/README.md#sources-and-acknowledgments) credit Jolpica-F1 and Ergast for lap timing, F1DB for Grand Prix pit stops, OpenF1 for weather, and Formula 1 and the FIA for official checks.
