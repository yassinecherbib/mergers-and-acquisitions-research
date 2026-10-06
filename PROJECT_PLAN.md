# Detecting Pre-Announcement Market Anomalies in M&A Transactions

## Goal

Study whether unusual target-stock activity before the earliest **identified** public deal information is more common for M&A transactions later linked to SEC insider-trading cases than for comparable M&A transactions with no known case. Also show how target prices, volume, and volatility behave around public deal announcements.

An anomaly is not evidence of illegal trading. An SEC case is an enforcement-linked label, not proof that market-wide activity must be visible. A control deal means **no case found**, not a verified absence of insider trading.

## V1 scope

- US-listed, reasonably liquid public acquisition targets; prefer all-cash deals for a consistent sample.
- Use **daily** stock and broad-market data. Do not build minute-data, options, or quote pipelines for V1.
- Start with a pilot of about 3 SEC-linked deals and 6 controls. Expand only after confirming that historical prices, announcement sources, and case links are available. Aim for roughly 10–20 SEC-linked deals with 2–3 controls each if the evidence supports it; report the actual sample and avoid claims of statistical power that it cannot support.
- Favor older announcement years (for example, 2016–2022) and search SEC actions through the analysis date. Recent deals have had less time to become enforcement cases. Final dates depend on source coverage.
- One transaction is one observation, even when a case names several people.

## Small, auditable dataset

Keep a `deals.csv` with one row per transaction: target name and historical ticker, acquirer, announcement date, earliest identified public-information date, date/session confidence, sector, pre-event size or liquidity category, SEC-linked flag, case status, major-confounder flag, and source URLs. Keep a short `source_log.csv` with each relevant announcement, rumor, filing, or case URL, the date of the event it documents, and the document's own publication date. Save a reason for every exclusion.

Find SEC-linked candidates in [SEC enforcement releases](https://www.sec.gov/enforcement-litigation/litigation-releases) and verify deal announcements through company releases and [EDGAR filings](https://www.sec.gov/search-filings). For each candidate and control, manually search the 30 calendar days before the formal announcement for earlier credible deal rumors or disclosures, and note major unrelated target news in the five-day analysis window. Record the earliest **found** public date, not a claimed true first disclosure. A simple source log is enough; V1 does not need a news scraper, NLP classifier, or article database.

Match each SEC-linked deal to 2–3 other M&A deals from a similar year and sector, with roughly comparable pre-event target size and liquidity. Choose controls without inspecting their pre-announcement return or volume patterns. Do not use announcement premium or later outcomes for matching.

## Analysis

1. Obtain consistent daily as-traded and adjusted target closes, trading volume, and adjusted broad-market prices. Use adjusted closes for returns and as-traded closes for dollar-volume checks. Verify historical ticker and delisted-stock coverage in the pilot before choosing a provider.
2. Define `day 0` as the first trading session that could reflect the identified public disclosure. The **pre-public** window ends before that session, so no announcement-day information enters the anomaly measures. Keep the formal announcement date separately for the event-study chart. Record uncertain sessions and exclude them from session-sensitive results.
3. Estimate each target's normal daily return with one market model fitted on approximately trading days -250 to -30. Abnormal return is actual minus expected return. Plot average cumulative abnormal returns around the identified public date and the formal announcement date.
4. For the five trading days before the identified public date, calculate just three measures: cumulative abnormal return, mean trading volume relative to the target's earlier typical volume, and five-day return volatility. Give the return and volume measures a percentile rank against earlier five-day windows for that same target. The anomaly score is the average of those two percentiles (0–100); flag scores of 90 or above. This fixed, transparent rule is a descriptive screen, not a trained model. Show volatility separately.
5. Compare the score and each underlying measure between SEC-linked deals and matched controls. Report deal counts, group medians, the fraction flagged, and uncertainty intervals where the sample supports them. Show individual deal results so a few outliers cannot hide inside an average. Repeat the main comparison after excluding deals with a documented major confounder, if enough deals remain.

This is an association study, not a trained insider-trading classifier. A matched sample has an artificial SEC-case rate, so its precision, PR-AUC, and claimed real-world alert performance would be misleading. A train/test split and machine-learning models are unnecessary for this V1.

## Deliverables

- Reproducible Python scripts or notebooks for price collection, calculations, and charts.
- `deals.csv` and `source_log.csv` with citations and clear inclusion decisions.
- Three core visuals: event-time abnormal returns, pre-public anomaly measures by group, and one annotated deal timeline.
- A short README explaining data sources and how to rerun the analysis, plus a report describing results and limitations.

## Limitations to state plainly

The first found public disclosure may not be the true first disclosure. SEC actions are selected and can arrive years after a deal, while an absence of a case is not a negative legal finding. Trading described in a case may be too small to move aggregate stock prices. Other news can cause the same market patterns. A small student-project sample supports cautious, descriptive conclusions rather than a claim of detecting insider trading.

## Later, only if V1 works

Historical intraday data, automated news collection, options, stock-consideration deals, complex matching, and machine-learning models are separate extensions. None is needed to answer the V1 research question.
