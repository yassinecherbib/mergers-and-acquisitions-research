# Data and candidate notes

This file records checks made while preparing the **research leads** in `data/research_candidates.csv`. These are not final deal observations or research findings.

## Why the real price panel is still empty

On 2026-10-01, a public Yahoo Finance daily-chart request returned data for SPY but returned HTTP 404 for several delisted targets tested here (including BIVV, VR, and TA). A Stooq CSV request returned a browser-verification page. A request to Nasdaq Data Link's archived WIKI/BIVV endpoint returned HTTP 403. [Alpha Vantage's adjusted daily-history endpoint](https://www.alphavantage.co/documentation/#dailyadj) is marked premium in its documentation. None of these checks establishes a complete, comparable target-and-control price panel.

The practical next input is a historical daily export from Bloomberg, WRDS/CRSP, or another source that covers **delisted** targets. Export each target's as-traded close, adjusted close, and volume plus a broad-market adjusted close; preserve the historical ticker/security identifier. Returns use adjusted close, while liquidity checks use as-traded close and volume. Keep licensed raw price exports under `data/prices/` (ignored by Git). The program accepts CSV and does not depend on a vendor API.

## A two-date example worth keeping

An [SEC tender-offer document](https://www.sec.gov/Archives/edgar/data/816284/000157104918000074/tv484477-exa1a.htm) says *The Wall Street Journal* reported Celgene–Juno acquisition talks **after Nasdaq closed on January 16, 2018**. The [formal joint announcement](https://www.sec.gov/Archives/edgar/data/1594864/000114420418002936/tv483708_ex99-2.htm) was dated **January 22, 2018**, before market open according to the tender document. If the 30-day historical search finds nothing earlier, Juno's first market session able to reflect the identified rumor is January 17, while the formal-announcement day is January 22. This candidate still needs full source review and prices before analysis.

The source-log columns intentionally distinguish `event_date`/`event_session` from `source_published_date`. A later filing may document when an earlier report became public. Do not enter the filing's later publication date as the event date, or imply the later filing itself was public earlier.

## Candidate-specific caution

[Bioverativ's regular-way trading began February 2, 2017](https://www.sec.gov/Archives/edgar/data/875045/000087504517000007/ex991pressrelease2-1x17.htm), less than a year before its January 22, 2018 acquisition announcement. It may have fewer than 250 pre-event trading sessions. The code accepts a shorter estimation history only when at least 180 complete model days and 100 clean five-day baseline windows remain; `model_days` is reported for every deal. Do not fill missing pre-listing prices from Biogen.

The [SEC Bioverativ case](https://www.sec.gov/enforcement-litigation/litigation-releases/lr-24984) concerns options trading. The stock-only analysis could show no market-wide anomaly even if the case is linked correctly. This is a limitation of the chosen V1 signal, not a reason to alter the stock data or the case label.

## Free real-price sample for testing file handling

On 2026-10-04, I downloaded the provider's free [2022 second-half sample](https://historicaldata.net/stocks.html?direct=1). It contains real daily and minute data for TSLA, KO, SPY, and delisted Twitter (TWTR). I normalized the four daily files to the project's `date,close,adjusted_close,volume` format under `demo_output/real_price_sample/`; this directory is ignored by Git. The TWTR sample has 83 daily rows through its last trading day, October 27, 2022. SPY has 127 rows through December 30.

This sample is useful to check real prices, volumes, CSV parsing, and the distinction between raw and adjusted closes. It does **not** cover the 2017–2019 candidates or provide the 180 estimation days required by the study, so it is not used for event-study results. The synthetic demo remains the end-to-end test. The provider's sample license permits evaluation, requires attribution for published research, and restricts redistribution of the data files; see its [license terms](https://historicaldata.net/terms.html#license).
