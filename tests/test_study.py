import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from demo_data import make_demo
from study import StudyError, analyze_deal, event_position, load_deals, load_prices, run_analysis, validate_source_log


class StudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.deals_file, cls.prices_dir, cls.market_file, cls.source_log_file = make_demo(cls.root / "input")
        cls.deals = load_deals(cls.deals_file)
        cls.market = load_prices(cls.market_file, market=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_after_hours_moves_to_next_session(self):
        days = pd.bdate_range("2024-01-05", "2024-01-10")
        self.assertEqual(event_position(days, pd.Timestamp("2024-01-05"), "pre_market"), 0)
        self.assertEqual(event_position(days, pd.Timestamp("2024-01-05"), "after_hours"), 1)
        self.assertEqual(event_position(days, pd.Timestamp("2024-01-06"), "non_trading_day"), 1)
        with self.assertRaisesRegex(StudyError, "conflicts with market calendar"):
            event_position(days, pd.Timestamp("2024-01-06"), "regular_hours")

    def test_post_public_prices_do_not_change_pre_public_score(self):
        row = self.deals.iloc[0]
        target = load_prices(self.prices_dir / row.price_file)
        original, _ = analyze_deal(row, target, self.market)
        altered = target.copy()
        altered.loc[altered.index >= row.public_date, "adjusted_close"] *= 1.5
        altered.loc[altered.index >= row.public_date, "volume"] *= 5
        revised, _ = analyze_deal(row, altered, self.market)
        for field in ("car_5", "volume_ratio_5", "return_percentile", "volume_percentile", "anomaly_score"):
            self.assertAlmostEqual(original[field], revised[field])

    def test_missing_pre_public_session_fails(self):
        row = self.deals.iloc[0]
        target = load_prices(self.prices_dir / row.price_file)
        event_day = pd.Timestamp(row.public_date)
        prior_day = target.index[target.index.get_loc(event_day) - 2]
        target = target.drop(prior_day)
        with self.assertRaisesRegex(StudyError, "incomplete pre-public"):
            analyze_deal(row, target, self.market)

    def test_known_market_model_and_pre_public_spike(self):
        days = pd.bdate_range("2017-01-02", periods=390)
        market_returns = np.zeros(len(days))
        market_returns[1:] = 0.003 * np.sin(np.arange(1, len(days)))
        target_returns = 0.0002 + 1.2 * market_returns
        target_returns[315:320] += 0.01
        target_returns[320] += 0.08
        market = pd.DataFrame({"adjusted_close": 200 * np.exp(np.cumsum(market_returns))}, index=days)
        target_price = 30 * np.exp(np.cumsum(target_returns))
        volume = np.full(len(days), 1_000_000)
        volume[315:320] = 3_000_000
        target = pd.DataFrame({"close": target_price, "adjusted_close": target_price, "volume": volume}, index=days)
        row = self.deals.iloc[0].copy()
        row["public_date"] = days[320]
        row["official_date"] = days[320]
        feature, _ = analyze_deal(row, target, market)
        self.assertAlmostEqual(feature["market_beta"], 1.2, places=6)
        self.assertAlmostEqual(feature["car_5"], 0.05, places=6)
        self.assertEqual(feature["return_percentile"], 100)
        self.assertEqual(feature["volume_percentile"], 100)
        self.assertEqual(feature["flagged"], 1)

    def test_full_demo_writes_labeled_report(self):
        out = self.root / "results"
        run_analysis(self.deals_file, self.prices_dir, self.market_file, self.source_log_file, out, demo=True)
        report = (out / "report.html").read_text(encoding="utf-8")
        self.assertIn("SYNTHETIC DEMO", report)
        self.assertIn("Public-information event", report)
        self.assertIn("Volatility around public information", report)
        self.assertIn("Example deal timeline", report)
        self.assertIn("Public source", report)
        features = pd.read_csv(out / "features.csv")
        self.assertEqual(len(features), 9)
        self.assertTrue(np.allclose((features.return_percentile + features.volume_percentile) / 2, features.anomaly_score))

    def test_unreviewed_deal_is_rejected(self):
        path = self.root / "unreviewed.csv"
        altered = pd.read_csv(self.deals_file, dtype=str, keep_default_na=False)
        altered.loc[0, "evidence_status"] = "needs_review"
        altered.to_csv(path, index=False)
        with self.assertRaisesRegex(StudyError, "Evidence review incomplete"):
            load_deals(path)

    def test_synthetic_inputs_cannot_be_reported_as_real(self):
        with self.assertRaisesRegex(StudyError, "synthetic demo inputs"):
            run_analysis(
                self.deals_file, self.prices_dir, self.market_file,
                self.source_log_file, self.root / "wrongly_real",
            )

    def test_nonfinite_price_is_rejected(self):
        path = self.root / "bad_price.csv"
        prices = pd.read_csv(self.market_file)
        prices.loc[0, "adjusted_close"] = np.inf
        prices.to_csv(path, index=False)
        with self.assertRaisesRegex(StudyError, "finite and positive"):
            load_prices(path, market=True)

    def test_source_log_must_match_claimed_first_public_date(self):
        path = self.root / "wrong_sources.csv"
        sources = pd.read_csv(self.source_log_file, dtype=str, keep_default_na=False)
        sources.loc[0, "event_date"] = "2018-01-01"
        sources.to_csv(path, index=False)
        with self.assertRaisesRegex(StudyError, "source log lacks matching first_public"):
            validate_source_log(path, self.deals)


if __name__ == "__main__":
    unittest.main()
