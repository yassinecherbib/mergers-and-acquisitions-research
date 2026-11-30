# M&A Event Study

**Do target stocks show unusual returns or trading volume before the first public deal information?** This project implements a daily event study that compares SEC enforcement-linked US acquisitions with matched deals that have no known SEC case.

The repository includes a Python pipeline, a worked Excel model with assumptions and event paths, and a self-contained HTML report generator. The reproducible demo uses synthetic inputs. Empirical analysis is pending independently verified deal timelines and historical prices for delisted targets.

[Open the Excel model](M%26A_Demo_Event_Study_Model.xlsx) · [Read the data notes](DATA_NOTES.md) · [Review the study design](PROJECT_PLAN.md)

## Run the synthetic study

Use **Python 3.10+**. In PowerShell, from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe study.py demo
```

Open `demo_output/results/report.html`. The report includes event-time charts and a deal comparison table. The run also produces `features.csv`, `event_paths.csv`, and `summary.md`. The `demo` command labels the outputs synthetic, and `analyze` rejects synthetic source records.

## Study design

| Decision | Implementation |
| --- | --- |
| **Two event dates** | Track the earliest identified public rumor or disclosure and the formal announcement separately. After-hours disclosures move day 0 to the next trading session. |
| **Pre-public window** | Measure days **−5 to −1**. Fit a market model on earlier data, targeting days −250 to −30 with at least 180 complete sessions. |
| **Anomaly score** | Average the within-stock historical percentile ranks of five-day cumulative abnormal return (CAR) and mean volume. Flag scores of 90 or above. |
| **Matched comparison** | Compare CAR, relative volume, volatility, and anomaly scores across matched sets. Report a bootstrap interval for the median-score difference when at least five sets are available. |

The study measures stock-level market behavior. The strength of any association depends on disclosure timing, data coverage, control selection, and whether unrelated news affected the target during the event window.

## Bring your own historical data

1. Start with the [deal template](data/deals_template.csv) and [source log](data/source_log_template.csv). Verify public and official release dates, trading sessions, and enforcement references. The [candidate list](data/research_candidates.csv) contains leads for review.
2. Export daily dates, closes, adjusted closes, and volume for targets, plus daily adjusted closes for a broad market benchmark. CSV exports from Bloomberg or another data provider work if they include adequate delisted-stock history.
3. Run the analysis from the repository root.

```powershell
.\.venv\Scripts\python.exe study.py analyze --deals data/deals.csv --prices data/prices --market data/market.csv --sources data/source_log.csv --out results
```

[Python analysis](study.py) · [Synthetic data generator](demo_data.py) · [Validation tests](tests/test_study.py)
