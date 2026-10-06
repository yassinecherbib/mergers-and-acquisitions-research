# M&A pre-announcement market anomalies

A small, explainable research project about **market behavior**, not a tool for identifying insider traders. It compares daily target-stock activity before the earliest *identified* public M&A information for SEC enforcement-linked acquisitions and matched acquisitions with no known SEC case.

## Current status

The analysis code, data checks, charts, report generator, and synthetic demonstration work. **There are no empirical results yet.** The pilot acquisition targets were delisted, and the public daily-price feed tested for this project did not return their historical prices. `data/research_candidates.csv` contains sourced **research leads**, not reviewed observations. Their public-rumor histories, control labels, match quality, and price coverage still need review. `DATA_NOTES.md` records the access checks and one instructive rumor example. Do not describe the demonstration report as a research result on a CV.

If Bloomberg or another source of delisted-stock prices becomes available, export daily data as CSV and complete the evidence review below. The code does not depend on a particular data vendor.

## Run the synthetic demonstration

Python 3.10+ with the packages in `requirements.txt` is required. In PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe study.py demo
```

On this Codex workspace, the `py` launcher is unavailable. The bundled Python already has the required packages, so the tested command here is:

```powershell
& 'C:\Users\DELL\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' study.py demo
```

Open `demo_output/results/report.html`. The input files generated in `demo_output/input` show the exact required format. Every demonstration file and chart is labeled **SYNTHETIC**.
Use `demo` for those generated files; the `analyze` command rejects their synthetic source URLs so they cannot accidentally produce a report presented as empirical.
I also placed a free real-price CSV sample in `demo_output/real_price_sample/` to check price ranges and input parsing. It is too short and too recent for the study's historical event analysis; details and attribution notes are in `DATA_NOTES.md`.

## Run a real sample

1. Copy `data/deals_template.csv` to a new `data/deals.csv`. Start from the leads in `data/research_candidates.csv` if useful. One row represents one transaction. Form matched sets with one SEC-linked deal and at least one control; aim for two or three controls. Choose controls by announcement year, sector, and approximate **pre-event** size and liquidity, before seeing their return or volume results.
2. For each deal, search the 30 calendar days before the formal announcement for earlier credible public rumors or disclosures. Record sources in a copy of `data/source_log_template.csv`. Each verified deal needs a `first_public` and an `official` row whose `source_url`, `event_date`, and `event_session` match `deals.csv`; linked deals also need a `sec_case` row. `source_published_date` records when the cited page or filing was itself published, which may differ from the earlier event it describes. `public_date` is the **earliest found** public deal-information date. Record the formal `official_date` separately. Use `public_session` and `official_session` values `pre_market`, `regular_hours`, `after_hours`, or `non_trading_day`. If the session or earliest source is uncertain, leave `evidence_status` as `needs_review`; the analysis will stop instead of inventing a timestamp. Set `confounder` to `1` when material unrelated target news occurs in the five-day pre-public window, otherwise `0`.
3. Document an SEC case URL and its legal status for linked deals. For controls, search for known enforcement links and remember that no case found does **not** mean no illegal trading. Only mark `evidence_status=verified` after this review and after checking the deal/source URLs.
4. Export one price CSV per target to `data/prices/`. Put the filename in `price_file`. Export a broad US market benchmark, such as SPY, as `data/market.csv`. Use the same daily calendar and adjustment policy across files. The required columns are:

   ```csv
   date,close,adjusted_close,volume
   2017-01-03,35.50,35.42,1534800
   ```

   The market CSV needs only `date,adjusted_close`. Use YYYY-MM-DD dates, positive prices, and nonnegative volumes. Returns use `adjusted_close`; the $5 price and $5 million dollar-volume filters use the as-traded `close`. Obtain roughly 250 trading days before each public event and at least five sessions after each announcement. Confirm that the vendor includes delisted targets and that historical identifiers are correct. Review stock splits and volume adjustments; otherwise volume comparisons across a split can be misleading.
5. Run:

   ```powershell
   .\.venv\Scripts\python.exe study.py analyze --deals data/deals.csv --prices data/prices --market data/market.csv --sources data/source_log.csv --out results
   ```

Outputs are `features.csv` (one row per deal), `event_paths.csv` (daily abnormal returns, relative volume, and rolling volatility around both dates), `summary.md`, and `report.html` (event charts, a deal timeline, and a deal table). The report uses only local files.

## Method in plain language

The first trading session that could reflect a public disclosure is day 0. If a release is after hours, day 0 is the next trading session. For a release during regular trading, day 0 is that same session; its daily return can include trading from before the release. The five-day anomaly window is **days -5 through -1**, so day 0 prices never enter the score.

For each target, a simple market model estimates its usual relationship with the broad market using roughly days -250 through -30, requiring at least 180 complete days. The code excludes targets with a pre-event price of $5 or less or median estimation-period dollar volume of $5 million or less. Daily abnormal return is the actual log return minus the return predicted by that model. Five-day cumulative abnormal return (CAR) adds days -5 through -1. The volume ratio compares mean volume in those five days with the target's earlier median daily volume. Five-day volatility is the standard deviation of its daily returns in that same window.

The score turns five-day CAR and mean volume into separate percentile ranks against earlier five-day windows for **that same stock**, then averages the ranks. A score of 90 or more is flagged. This fixed rule is easy to audit; it is not trained on SEC labels. The report compares scores, CAR, volume, volatility, and flag rates between the two groups. With at least five matched sets it adds a matched-set bootstrap interval for the median-score difference; with fewer sets it shows descriptive results only.

The event charts plot average cumulative abnormal returns from day -20 to +5 around the earliest identified public disclosure and the formal announcement separately. The formal-announcement chart can include price adjustment after a prior rumor; interpret it accordingly.

## What the results can and cannot say

This is a small observational comparison. SEC cases are selected by enforcement processes and can appear years after an acquisition. A control has no *known* case, not a clean negative legal finding. A trader's order may be too small to affect the market, and market anomalies may reflect legal speculation or unrelated news. A 30-day news search can miss earlier or inaccessible public information. With this matched sample, the SEC-case proportion is chosen by the researcher, so precision, PR-AUC, and real-world alert rates are not valid headline claims. The findings should be phrased as an association between **observed pre-public market anomalies** and **enforcement-linked transactions**, never as proof or detection of insider trading.

## Project files

- `study.py`: validation, market model, features, comparison, charts, and command-line interface.
- `demo_data.py`: artificial example generator, kept separate from real research inputs.
- `data/research_candidates.csv`: source-linked leads that still need review.
- `DATA_NOTES.md`: price-source checks and candidate-specific research cautions.
- `data/deals_template.csv` and `data/source_log_template.csv`: real-data templates.
- `tests/test_study.py`: checks that the calculation excludes future prices and rejects incomplete event data.

The [SEC litigation releases](https://www.sec.gov/enforcement-litigation/litigation-releases) and [EDGAR search](https://www.sec.gov/search-filings) are the starting points for case and announcement records; they do not supply the historical daily stock-price panel required for this study.

## Accurate CV wording for the current stage

> Built a reproducible Python M&A event-study workflow with source checks, market-model abnormal returns, pre-announcement return and volume scores, matched-group summaries, and a self-contained HTML report. Validated the calculations on clearly labeled synthetic data; historical prices for delisted targets are still needed for empirical findings.
