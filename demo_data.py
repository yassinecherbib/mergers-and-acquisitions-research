"""Make artificial prices to demonstrate the workflow; never use as research evidence."""

from pathlib import Path

import numpy as np
import pandas as pd

from study import DEAL_COLUMNS


def make_demo(folder: Path) -> tuple[Path, Path, Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    prices_dir = folder / "prices"
    prices_dir.mkdir(exist_ok=True)
    rng = np.random.default_rng(20261001)
    dates = pd.bdate_range("2017-01-02", "2019-03-29")
    market_returns = rng.normal(0.00025, 0.008, len(dates))
    market_close = 230 * np.exp(np.cumsum(market_returns))
    market_file = folder / "SPY_SYNTHETIC.csv"
    pd.DataFrame({"date": dates.strftime("%Y-%m-%d"), "adjusted_close": market_close}).to_csv(market_file, index=False)

    rows = []
    sources = []
    event_starts = ["2018-05-07", "2018-07-09", "2018-10-01"]
    for group_number, start in enumerate(event_starts, start=1):
        for member in range(3):
            linked = int(member == 0)
            deal_id = f"SYN_G{group_number}_{'CASE' if linked else f'CTRL{member}'}"
            ticker = f"SYN{group_number}{member}"
            public_date = pd.Timestamp(start) + pd.offsets.BDay(member * 3)
            official_date = public_date + pd.offsets.BDay(7 if group_number == 1 else 0)
            public_pos = dates.get_loc(public_date)
            official_pos = dates.get_loc(official_date)
            returns = 0.0001 + 1.1 * market_returns + rng.normal(0, 0.012, len(dates))
            returns[public_pos - 5:public_pos] += 0.006 if linked else 0.0005
            returns[public_pos] += 0.08
            if official_pos != public_pos:
                returns[official_pos] += 0.04
            close = 35 * np.exp(np.cumsum(returns))
            volume = rng.lognormal(np.log(1_500_000), 0.3, len(dates))
            volume[public_pos - 5:public_pos] *= 2.6 if linked else 1.05
            volume[public_pos] *= 6
            price_file = f"{ticker}.csv"
            pd.DataFrame({
                "date": dates.strftime("%Y-%m-%d"),
                "close": close.round(4),
                "adjusted_close": close.round(4),
                "volume": volume.astype(int),
            }).to_csv(prices_dir / price_file, index=False)
            rows.append({
                "deal_id": deal_id,
                "target_name": f"Synthetic Target {group_number}-{member}",
                "target_ticker": ticker,
                "acquirer_name": "Synthetic Acquirer",
                "sector": "synthetic",
                "match_group": f"SYN_G{group_number}",
                "sec_linked": str(linked),
                "case_status": "synthetic",
                "sec_case_url": "synthetic://generated" if linked else "",
                "public_date": public_date.date().isoformat(),
                "public_session": "pre_market",
                "official_date": official_date.date().isoformat(),
                "official_session": "pre_market",
                "price_file": price_file,
                "confounder": "1" if group_number == 3 and member == 2 else "0",
                "evidence_status": "verified",
                "public_source_url": "synthetic://generated",
                "official_source_url": "synthetic://generated",
            })
            for source_type, date in (("first_public", public_date), ("official", official_date)):
                sources.append({
                    "deal_id": deal_id,
                    "source_type": source_type,
                    "event_date": date.date().isoformat(),
                    "event_session": "pre_market",
                    "source_title": f"Synthetic {source_type} event",
                    "source_url": "synthetic://generated",
                    "source_published_date": date.date().isoformat(),
                    "notes": "Artificial demonstration; no real-world source",
                })
            if linked:
                sources.append({
                    "deal_id": deal_id,
                    "source_type": "sec_case",
                    "event_date": "2019-01-01",
                    "event_session": "non_trading_day",
                    "source_title": "Synthetic SEC case",
                    "source_url": "synthetic://generated",
                    "source_published_date": "2019-01-01",
                    "notes": "Artificial demonstration; no real SEC case",
                })
    deals_file = folder / "deals_SYNTHETIC.csv"
    source_log_file = folder / "source_log_SYNTHETIC.csv"
    pd.DataFrame(rows, columns=DEAL_COLUMNS).to_csv(deals_file, index=False)
    pd.DataFrame(sources).to_csv(source_log_file, index=False)
    return deals_file, prices_dir, market_file, source_log_file
