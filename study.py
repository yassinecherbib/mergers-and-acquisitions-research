"""Daily M&A event study. Run `python study.py --help` for the two commands."""

from __future__ import annotations

import argparse
import html
from pathlib import Path

import numpy as np
import pandas as pd


ESTIMATION_START = -250
ESTIMATION_END = -30
PRE_DAYS = 5
EVENT_START = -20
EVENT_END = 5
MIN_MODEL_DAYS = 180
MIN_BASELINE_WINDOWS = 100
ALARM_THRESHOLD = 90.0
MIN_PRE_EVENT_PRICE = 5.0
MIN_MEDIAN_DOLLAR_VOLUME = 5_000_000.0

DEAL_COLUMNS = [
    "deal_id", "target_name", "target_ticker", "acquirer_name", "sector",
    "match_group", "sec_linked", "case_status", "sec_case_url",
    "public_date", "public_session", "official_date", "official_session",
    "price_file", "confounder", "evidence_status", "public_source_url",
    "official_source_url",
]
SESSIONS = {"pre_market", "regular_hours", "after_hours", "non_trading_day"}


class StudyError(ValueError):
    """Input or data-quality problem that needs a human decision."""


def load_deals(path: Path) -> pd.DataFrame:
    deals = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = set(DEAL_COLUMNS) - set(deals.columns)
    if missing:
        raise StudyError(f"{path}: missing columns: {', '.join(sorted(missing))}")
    if deals.empty:
        raise StudyError(f"{path}: no deals")
    if deals.deal_id.duplicated().any():
        raise StudyError("deal_id must be unique: one transaction is one observation")
    if not deals.evidence_status.eq("verified").all():
        bad = deals.loc[deals.evidence_status.ne("verified"), "deal_id"].tolist()
        raise StudyError(f"Evidence review incomplete for: {', '.join(bad)}")
    for field in ("public_session", "official_session"):
        bad = deals.loc[~deals[field].isin(SESSIONS), "deal_id"].tolist()
        if bad:
            raise StudyError(f"{field} invalid or unknown for: {', '.join(bad)}")
    for field in ("public_date", "official_date"):
        parsed = pd.to_datetime(deals[field], format="%Y-%m-%d", errors="coerce")
        if parsed.isna().any():
            raise StudyError(f"{field} must be YYYY-MM-DD for every deal")
        deals[field] = parsed
    if (deals.public_date > deals.official_date).any():
        raise StudyError("public_date cannot be later than official_date")
    if not deals.sec_linked.isin(["0", "1"]).all():
        raise StudyError("sec_linked must be 0 or 1")
    if not deals.confounder.isin(["0", "1"]).all():
        raise StudyError("confounder must be 0 or 1")
    if deals["price_file"].eq("").any():
        raise StudyError("Every verified deal needs a price_file")
    if deals.loc[deals.sec_linked.eq("1"), "sec_case_url"].eq("").any():
        raise StudyError("Every SEC-linked deal needs a case source URL")
    if deals.loc[deals.sec_linked.eq("1"), "case_status"].eq("").any():
        raise StudyError("Every SEC-linked deal needs a recorded case status")
    if deals["public_source_url"].eq("").any() or deals["official_source_url"].eq("").any():
        raise StudyError("Every verified deal needs public and official source URLs")
    for group, rows in deals.groupby("match_group"):
        if not group:
            raise StudyError("Every deal needs a match_group")
        count = rows.sec_linked.eq("1").sum()
        if count != 1 or len(rows) < 2:
            raise StudyError(f"Match group {group} needs one SEC-linked deal and at least one control")
    return deals


def validate_source_log(path: Path, deals: pd.DataFrame) -> None:
    """Check that every verified event date and URL has a matching evidence row."""
    if not path.is_file():
        raise StudyError(f"Missing source log: {path}")
    sources = pd.read_csv(path, dtype=str, keep_default_na=False)
    required = {"deal_id", "source_type", "event_date", "event_session", "source_title", "source_url", "source_published_date", "notes"}
    missing = required - set(sources.columns)
    if missing:
        raise StudyError(f"{path}: missing columns: {', '.join(sorted(missing))}")
    for _, deal in deals.iterrows():
        linked = sources[sources.deal_id.eq(deal.deal_id)]
        for source_type, date, session, url in (
            ("first_public", deal.public_date.date().isoformat(), deal.public_session, deal.public_source_url),
            ("official", deal.official_date.date().isoformat(), deal.official_session, deal.official_source_url),
        ):
            evidence = linked[
                linked.source_type.eq(source_type)
                & linked.event_date.eq(date)
                & linked.event_session.eq(session)
                & linked.source_url.eq(url)
                & linked.source_title.ne("")
            ]
            if evidence.empty:
                raise StudyError(f"{deal.deal_id}: source log lacks matching {source_type} evidence")
        if deal.sec_linked == "1" and not (
            linked.source_type.eq("sec_case") & linked.source_url.eq(deal.sec_case_url)
            & linked.source_title.ne("")
        ).any():
            raise StudyError(f"{deal.deal_id}: source log lacks matching SEC case evidence")


def load_prices(path: Path, *, market: bool = False) -> pd.DataFrame:
    if not path.is_file():
        raise StudyError(f"Missing price file: {path}")
    prices = pd.read_csv(path)
    required = {"date", "adjusted_close"} if market else {"date", "close", "adjusted_close", "volume"}
    missing = required - set(prices.columns)
    if missing:
        raise StudyError(f"{path}: missing columns: {', '.join(sorted(missing))}")
    prices["date"] = pd.to_datetime(prices.date, format="%Y-%m-%d", errors="coerce")
    if prices.date.isna().any() or prices.date.duplicated().any():
        raise StudyError(f"{path}: invalid or duplicate dates")
    prices["adjusted_close"] = pd.to_numeric(prices.adjusted_close, errors="coerce")
    if not np.isfinite(prices.adjusted_close).all() or (prices.adjusted_close <= 0).any():
        raise StudyError(f"{path}: adjusted_close must be finite and positive")
    if not market:
        prices["close"] = pd.to_numeric(prices.close, errors="coerce")
        if not np.isfinite(prices.close).all() or (prices.close <= 0).any():
            raise StudyError(f"{path}: close must be finite and positive")
        prices["volume"] = pd.to_numeric(prices.volume, errors="coerce")
        if not np.isfinite(prices.volume).all() or (prices.volume < 0).any():
            raise StudyError(f"{path}: volume must be finite and nonnegative")
    return prices.sort_values("date").set_index("date")


def event_position(calendar: pd.DatetimeIndex, date: pd.Timestamp, session: str) -> int:
    """First session able to reflect disclosure; after-hours moves to next session."""
    is_trading_day = date in calendar
    if (session == "non_trading_day") == is_trading_day:
        raise StudyError(f"Event session conflicts with market calendar on {date.date()}")
    side = "right" if session in {"after_hours", "non_trading_day"} else "left"
    position = int(calendar.searchsorted(date, side=side))
    if position >= len(calendar):
        raise StudyError(f"No trading session after {date.date()} ({session})")
    return position


def percentile(value: float, baseline: np.ndarray) -> float:
    if len(baseline) < MIN_BASELINE_WINDOWS:
        raise StudyError("Too few clean five-day estimation windows")
    return float(100.0 * np.mean(baseline <= value))


def analyze_deal(row: pd.Series, target: pd.DataFrame, market: pd.DataFrame) -> tuple[dict, list[dict]]:
    # Reindex first: a missing target session cannot silently become a multi-day return.
    frame = market[["adjusted_close"]].rename(columns={"adjusted_close": "market_price"}).join(
        target[["close", "adjusted_close", "volume"]].rename(columns={"adjusted_close": "target_price"}),
        how="left",
    )
    frame["market_return"] = np.log(frame.market_price / frame.market_price.shift(1))
    frame["target_return"] = np.log(frame.target_price / frame.target_price.shift(1))
    public_pos = event_position(frame.index, row.public_date, row.public_session)
    official_pos = event_position(frame.index, row.official_date, row.official_session)
    if official_pos < public_pos:
        raise StudyError(f"{row.deal_id}: official trading day precedes public trading day")
    if public_pos + EVENT_END >= len(frame) or public_pos + ESTIMATION_END < 0:
        raise StudyError(f"{row.deal_id}: insufficient history around public event")
    estimation = frame.iloc[max(0, public_pos + ESTIMATION_START): public_pos + ESTIMATION_END + 1]
    fit = estimation[["target_return", "market_return"]].dropna()
    if len(fit) < MIN_MODEL_DAYS:
        raise StudyError(f"{row.deal_id}: {len(fit)} clean model days; need {MIN_MODEL_DAYS}")
    x = np.column_stack((np.ones(len(fit)), fit.market_return.to_numpy()))
    alpha, beta = np.linalg.lstsq(x, fit.target_return.to_numpy(), rcond=None)[0]
    frame["abnormal_return"] = frame.target_return - alpha - beta * frame.market_return

    pre = frame.iloc[public_pos - PRE_DAYS:public_pos]
    if len(pre) != PRE_DAYS or pre[["abnormal_return", "volume"]].isna().any().any():
        raise StudyError(f"{row.deal_id}: incomplete pre-public five-day window")
    public_window = frame.iloc[public_pos + EVENT_START:public_pos + EVENT_END + 1]
    if len(public_window) != EVENT_END - EVENT_START + 1 or public_window.abnormal_return.isna().any():
        raise StudyError(f"{row.deal_id}: incomplete public event window")

    history = frame.iloc[max(0, public_pos + ESTIMATION_START):public_pos + ESTIMATION_END + 1]
    return_baseline = history.abnormal_return.rolling(PRE_DAYS).sum().dropna().to_numpy()
    volume_baseline = history.volume.rolling(PRE_DAYS).mean().dropna().to_numpy()
    car5 = float(pre.abnormal_return.sum())
    volume5 = float(pre.volume.mean())
    typical_volume = float(history.volume.median())
    if typical_volume <= 0:
        raise StudyError(f"{row.deal_id}: zero typical volume")
    median_dollar_volume = float((history.close * history.volume).median())
    if pre.close.iloc[-1] <= MIN_PRE_EVENT_PRICE or median_dollar_volume <= MIN_MEDIAN_DOLLAR_VOLUME:
        raise StudyError(f"{row.deal_id}: below predeclared price/liquidity filters")
    frame["volume_multiple"] = frame.volume / typical_volume
    frame["rolling_volatility_5"] = frame.target_return.rolling(PRE_DAYS).std(ddof=1)
    return_pct = percentile(car5, return_baseline)
    volume_pct = percentile(volume5, volume_baseline)
    score = (return_pct + volume_pct) / 2.0
    features = {
        "deal_id": row.deal_id,
        "target_name": row.target_name,
        "target_ticker": row.target_ticker,
        "match_group": row.match_group,
        "sec_linked": int(row.sec_linked),
        "confounder": int(row.confounder),
        "public_date": row.public_date.date().isoformat(),
        "public_session": row.public_session,
        "public_source_url": row.public_source_url,
        "official_date": row.official_date.date().isoformat(),
        "official_session": row.official_session,
        "official_source_url": row.official_source_url,
        "sec_case_url": row.sec_case_url,
        "case_status": row.case_status,
        "public_day0": frame.index[public_pos].date().isoformat(),
        "official_day0": frame.index[official_pos].date().isoformat(),
        "model_days": len(fit),
        "pre_event_price": float(pre.close.iloc[-1]),
        "median_estimation_dollar_volume": median_dollar_volume,
        "market_alpha": float(alpha),
        "market_beta": float(beta),
        "car_5": car5,
        "volume_ratio_5": volume5 / typical_volume,
        "volatility_5": float(pre.target_return.std(ddof=1)),
        "return_percentile": return_pct,
        "volume_percentile": volume_pct,
        "anomaly_score": score,
        "flagged": int(score >= ALARM_THRESHOLD),
    }
    paths: list[dict] = []
    for clock, center in (("public", public_pos), ("official", official_pos)):
        event = frame.iloc[center + EVENT_START:center + EVENT_END + 1]
        if len(event) != EVENT_END - EVENT_START + 1 or event.abnormal_return.isna().any():
            raise StudyError(f"{row.deal_id}: incomplete {clock} event window")
        cumulative = event.abnormal_return.cumsum()
        for relative_day, (date, values) in enumerate(event.iterrows(), start=EVENT_START):
            paths.append({
                "deal_id": row.deal_id,
                "match_group": row.match_group,
                "sec_linked": int(row.sec_linked),
                "clock": clock,
                "date": date.date().isoformat(),
                "relative_day": relative_day,
                "abnormal_return": float(values.abnormal_return),
                "cumulative_abnormal_return": float(cumulative.loc[date]),
                "volume_multiple": float(values.volume_multiple),
                "rolling_volatility_5": float(values.rolling_volatility_5),
            })
    # A deal-level path spanning any gap between a rumor and formal announcement.
    timeline = frame.iloc[public_pos + EVENT_START:official_pos + EVENT_END + 1]
    if timeline[["abnormal_return", "volume_multiple", "rolling_volatility_5"]].isna().any().any():
        raise StudyError(f"{row.deal_id}: incomplete disclosure timeline")
    cumulative = timeline.abnormal_return.cumsum()
    for relative_day, (date, values) in enumerate(timeline.iterrows(), start=EVENT_START):
        paths.append({
            "deal_id": row.deal_id,
            "match_group": row.match_group,
            "sec_linked": int(row.sec_linked),
            "clock": "timeline",
            "date": date.date().isoformat(),
            "relative_day": relative_day,
            "abnormal_return": float(values.abnormal_return),
            "cumulative_abnormal_return": float(cumulative.loc[date]),
            "volume_multiple": float(values.volume_multiple),
            "rolling_volatility_5": float(values.rolling_volatility_5),
        })
    return features, paths


def compare_groups(features: pd.DataFrame) -> dict:
    def describe(sample: pd.DataFrame) -> dict:
        positives = sample[sample.sec_linked.eq(1)]
        controls = sample[sample.sec_linked.eq(0)]
        return {
            "deals": len(sample),
            "sec_linked": len(positives),
            "controls": len(controls),
            "sec_median_score": float(positives.anomaly_score.median()),
            "control_median_score": float(controls.anomaly_score.median()),
            "sec_flag_rate": float(positives.flagged.mean()),
            "control_flag_rate": float(controls.flagged.mean()),
            "sec_median_car5": float(positives.car_5.median()),
            "control_median_car5": float(controls.car_5.median()),
            "sec_median_volume_ratio": float(positives.volume_ratio_5.median()),
            "control_median_volume_ratio": float(controls.volume_ratio_5.median()),
            "sec_median_volatility": float(positives.volatility_5.median()),
            "control_median_volatility": float(controls.volatility_5.median()),
        }

    full = describe(features)
    clean = features[features.confounder.eq(0)].copy()
    valid_groups = [
        group for group, rows in clean.groupby("match_group")
        if rows.sec_linked.eq(1).sum() == 1 and rows.sec_linked.eq(0).sum() >= 1
    ]
    clean = clean[clean.match_group.isin(valid_groups)]
    # Resample entire matched sets, keeping each case with its controls.
    interval = None
    groups = list(features.match_group.unique())
    if len(groups) >= 5:
        rng = np.random.default_rng(42)
        differences = []
        grouped = {group: features[features.match_group.eq(group)] for group in groups}
        for _ in range(2000):
            sample = pd.concat([grouped[group] for group in rng.choice(groups, size=len(groups), replace=True)])
            positive = sample.loc[sample.sec_linked.eq(1), "anomaly_score"].median()
            control = sample.loc[sample.sec_linked.eq(0), "anomaly_score"].median()
            differences.append(positive - control)
        interval = tuple(float(x) for x in np.percentile(differences, [2.5, 97.5]))
    return {"full": full, "clean": describe(clean) if not clean.empty else None, "score_difference_ci": interval}


def _svg_line_chart(paths: pd.DataFrame, clock: str, metric: str, label: str, scale: float = 1.0, reference: float = 0.0) -> str:
    subset = paths[paths.clock.eq(clock)]
    means = subset.groupby(["sec_linked", "relative_day"])[metric].mean()
    all_y = (means.to_numpy() * scale).tolist() + [reference]
    minimum, maximum = min(all_y), max(all_y)
    if maximum - minimum < 1:
        minimum -= 0.5
        maximum += 0.5
    padding = (maximum - minimum) * 0.1
    minimum -= padding
    maximum += padding
    x0, x1, y0, y1 = 70, 680, 45, 265
    px = lambda day: x0 + (day - EVENT_START) / (EVENT_END - EVENT_START) * (x1 - x0)
    py = lambda value: y1 - (value - minimum) / (maximum - minimum) * (y1 - y0)
    parts = [f'<svg viewBox="0 0 730 320" role="img" aria-label="{html.escape(label)} around {clock} disclosure">']
    parts.append('<rect width="730" height="320" fill="white"/>')
    parts.append(f'<line x1="{x0}" x2="{x1}" y1="{py(reference):.1f}" y2="{py(reference):.1f}" stroke="#ccd3dc"/>')
    parts.append(f'<line x1="{px(0):.1f}" x2="{px(0):.1f}" y1="{y0}" y2="{y1}" stroke="#9aa7b7" stroke-dasharray="4 4"/>')
    for label, color, group in (("SEC-linked", "#b54531", 1), ("Controls", "#206b86", 0)):
        values = means.loc[group] * scale
        points = " ".join(f"{px(day):.1f},{py(value):.1f}" for day, value in values.items())
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="3"/>')
        legend_x = 410 if group else 550
        parts.append(f'<line x1="{legend_x}" x2="{legend_x + 20}" y1="20" y2="20" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{legend_x + 25}" y="24" font-size="12">{label}</text>')
    for day in (-20, -10, -5, 0, 5):
        parts.append(f'<text x="{px(day):.1f}" y="285" text-anchor="middle" font-size="12">{day}</text>')
    parts.append(f'<text x="{x0}" y="36" font-size="12">{html.escape(label)}</text>')
    parts.append(f'<text x="{x0}" y="304" font-size="12">Trading days from {clock} disclosure</text>')
    parts.append(f'<text x="{x0-8}" y="{y0+4}" text-anchor="end" font-size="11">{maximum:.1f}</text>')
    parts.append(f'<text x="{x0-8}" y="{y1+4}" text-anchor="end" font-size="11">{minimum:.1f}</text>')
    parts.append('</svg>')
    return "".join(parts)


def _svg_timeline(paths: pd.DataFrame, feature: pd.Series) -> str:
    selected = paths[paths.deal_id.eq(feature.deal_id) & paths.clock.eq("timeline")]
    values = selected.cumulative_abnormal_return.to_numpy() * 100
    low, high = min(0.0, float(values.min())), max(0.0, float(values.max()))
    if high - low < 1:
        low -= 0.5
        high += 0.5
    low -= (high - low) * 0.1
    high += (high - low) * 0.1
    days = selected.relative_day.to_numpy()
    x0, x1, y0, y1 = 70, 680, 45, 220
    px = lambda day: x0 + (day - days.min()) / (days.max() - days.min()) * (x1 - x0)
    py = lambda value: y1 - (value - low) / (high - low) * (y1 - y0)
    official_offset = int(np.flatnonzero(selected.date.eq(feature.official_day0))[0]) + EVENT_START
    points = " ".join(f"{px(day):.1f},{py(value):.1f}" for day, value in zip(days, values))
    parts = ['<svg viewBox="0 0 730 285" role="img" aria-label="Annotated deal disclosure timeline">', '<rect width="730" height="285" fill="white"/>']
    parts.append(f'<polyline points="{points}" fill="none" stroke="#206b86" stroke-width="3"/>')
    markers = ((0, feature.public_day0, "First found public disclosure", "#b54531"), (official_offset, feature.official_day0, "Formal announcement", "#6653a5"))
    if official_offset == 0:
        markers = ((0, feature.public_day0, "Public disclosure and formal announcement", "#b54531"),)
    for offset, date, title, color in markers:
        xp = px(offset)
        parts.append(f'<line x1="{xp:.1f}" x2="{xp:.1f}" y1="{y0}" y2="{y1}" stroke="{color}" stroke-dasharray="4 4"/>')
        parts.append(f'<circle cx="{xp:.1f}" cy="{py(values[offset - EVENT_START]):.1f}" r="5" fill="{color}"/>')
        parts.append(f'<text x="{xp:.1f}" y="{250 if offset else 235}" text-anchor="middle" font-size="11">{title}: {date}</text>')
    parts.append('<text x="70" y="25" font-size="12">Cumulative abnormal return (%)</text></svg>')
    return "".join(parts)


def _svg_score_chart(features: pd.DataFrame) -> str:
    parts = ['<svg viewBox="0 0 730 240" role="img" aria-label="Anomaly scores by deal and group">', '<rect width="730" height="240" fill="white"/>']
    x0, x1 = 160, 680
    x = lambda score: x0 + score / 100 * (x1 - x0)
    parts.append(f'<line x1="{x(90)}" x2="{x(90)}" y1="25" y2="190" stroke="#9aa7b7" stroke-dasharray="4 4"/>')
    for group, y, label, color in ((1, 75, "SEC-linked", "#b54531"), (0, 155, "Controls", "#206b86")):
        parts.append(f'<text x="20" y="{y+4}" font-size="14">{label}</text>')
        scores = features.loc[features.sec_linked.eq(group), "anomaly_score"].sort_values().to_numpy()
        for i, score in enumerate(scores):
            offset = ((i % 5) - 2) * 8
            parts.append(f'<circle cx="{x(score):.1f}" cy="{y+offset}" r="5" fill="{color}" opacity="0.82"/>')
    for value in (0, 25, 50, 75, 90, 100):
        parts.append(f'<text x="{x(value):.1f}" y="215" text-anchor="middle" font-size="11">{value}</text>')
    parts.append('<text x="160" y="20" font-size="12">Pre-public anomaly score; dashed line = 90 flag threshold</text></svg>')
    return "".join(parts)


def write_report(features: pd.DataFrame, paths: pd.DataFrame, out: Path, *, demo: bool) -> None:
    out.mkdir(parents=True, exist_ok=True)
    features.to_csv(out / "features.csv", index=False)
    paths.to_csv(out / "event_paths.csv", index=False)
    comparisons = compare_groups(features)
    def line(label: str, key: str, *, percent: bool = False) -> str:
        a, b = comparisons["full"]["sec_" + key], comparisons["full"]["control_" + key]
        if percent:
            a, b = a * 100, b * 100
        return f"| {label} | {a:.2f} | {b:.2f} |"
    note = "**SYNTHETIC DEMO — no empirical finding.**" if demo else ""
    summary = [
        "# M&A daily event study", "", note,
        f"Analyzed {len(features)} deals: {comparisons['full']['sec_linked']} SEC-linked and {comparisons['full']['controls']} controls.",
        "", "| Measure | SEC-linked | Controls |", "| --- | ---: | ---: |",
        line("Median anomaly score (0–100)", "median_score"),
        line("Flagged at score ≥90 (%)", "flag_rate", percent=True),
        line("Median five-day CAR (%)", "median_car5", percent=True),
        line("Median volume / earlier typical volume", "median_volume_ratio"),
        line("Median five-day daily volatility (%)", "median_volatility", percent=True),
        "", "Matched-sample flag rates are descriptive. They do not estimate real-world precision or the prevalence of insider trading.",
        "SEC-linked is an enforcement association; controls have no *known* SEC case. Anomalies do not establish illegal conduct.",
    ]
    clean = comparisons["clean"]
    if clean:
        summary += ["", f"Clean sample after excluding documented confounders: {clean['deals']} deals in valid matched sets; median scores {clean['sec_median_score']:.2f} (SEC-linked) and {clean['control_median_score']:.2f} (controls)."]
    interval = comparisons["score_difference_ci"]
    if interval:
        summary += ["", f"95% matched-set bootstrap interval for the median-score difference (SEC-linked minus controls): {interval[0]:.2f} to {interval[1]:.2f} points. This is descriptive uncertainty for the curated sample, not a population prediction interval."]
    else:
        summary += ["", "No uncertainty interval is reported with fewer than five matched sets."]
    (out / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    def source_link(url: str, label: str) -> str:
        if not url.startswith(("https://", "http://")):
            return "demo" if demo else "missing"
        return f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener">{html.escape(label)}</a>'

    rows = ""
    for row in features.sort_values("anomaly_score", ascending=False).itertuples():
        cells = (
            row.deal_id, "SEC-linked" if row.sec_linked else "Control", f"{row.anomaly_score:.1f}",
            f"{100*row.car_5:.2f}%", f"{row.volume_ratio_5:.2f}×", "Yes" if row.flagged else "No",
        )
        rows += "<tr>" + "".join(f"<td>{html.escape(str(value))}</td>" for value in cells)
        rows += f"<td>{source_link(row.public_source_url, 'public')}</td>"
        rows += f"<td>{source_link(row.official_source_url, 'official')}</td>"
        rows += f"<td>{source_link(row.sec_case_url, 'case') if row.sec_linked else '—'}</td></tr>"
    banner = '<div class="banner">SYNTHETIC DEMO — these charts are not research findings.</div>' if demo else ""
    document = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>M&A daily event study</title>
<style>body{{font:16px system-ui,sans-serif;max-width:900px;margin:40px auto;padding:0 20px;color:#172334;line-height:1.5}}h1,h2{{line-height:1.2}}.banner{{background:#fff2d6;border:1px solid #d8942d;padding:12px;border-radius:8px;font-weight:700}}svg{{max-width:100%;height:auto;border:1px solid #e1e5ea;border-radius:8px}}.table-wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%}}th,td{{padding:8px;border-bottom:1px solid #d8dfe6;text-align:left;white-space:nowrap}}.muted{{color:#536272}}</style>
{banner}<h1>Daily M&A event study</h1><p>{len(features)} deals · {comparisons['full']['sec_linked']} SEC-linked · {comparisons['full']['controls']} controls</p>
<h2>Before identified public information</h2>{_svg_score_chart(features)}
<p class="muted">Score = average of a target's historical five-day return and volume percentile ranks. A score of 90 or more is flagged.</p>
<h2>Public-information event</h2>{_svg_line_chart(paths, 'public', 'cumulative_abnormal_return', 'Average cumulative abnormal return (%)', 100)}
<h2>Trading volume around public information</h2>{_svg_line_chart(paths, 'public', 'volume_multiple', 'Average volume / earlier typical volume', reference=1)}
<h2>Volatility around public information</h2>{_svg_line_chart(paths, 'public', 'rolling_volatility_5', 'Average rolling five-day volatility (%)', 100)}
<h2>Formal announcement event</h2>{_svg_line_chart(paths, 'official', 'cumulative_abnormal_return', 'Average cumulative abnormal return (%)', 100)}
<h2>Trading volume around formal announcement</h2>{_svg_line_chart(paths, 'official', 'volume_multiple', 'Average volume / earlier typical volume', reference=1)}
<h2>Volatility around formal announcement</h2>{_svg_line_chart(paths, 'official', 'rolling_volatility_5', 'Average rolling five-day volatility (%)', 100)}
<h2>Example deal timeline</h2>{_svg_timeline(paths, features[features.sec_linked.eq(1)].iloc[0])}
<h2>Deal-level results</h2><div class="table-wrap"><table><thead><tr><th>Deal</th><th>Group</th><th>Score</th><th>Five-day CAR</th><th>Volume ratio</th><th>Flag</th><th>Public source</th><th>Official source</th><th>SEC case</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="muted">Anomaly does not imply insider trading. The first identified public disclosure may be later than the true first disclosure. Controls mean no known enforcement case.</p></html>"""
    (out / "report.html").write_text(document, encoding="utf-8")


def run_analysis(deals_file: Path, price_dir: Path, market_file: Path, source_log_file: Path, out: Path, *, demo: bool = False) -> None:
    deals = load_deals(deals_file)
    if not demo:
        source_urls = deals[["public_source_url", "official_source_url"]].to_numpy().ravel().tolist()
        source_urls += deals.loc[deals.sec_linked.eq("1"), "sec_case_url"].tolist()
        if any(not url.startswith(("https://", "http://")) for url in source_urls):
            raise StudyError("Real analysis needs web source URLs; synthetic demo inputs must use the demo command")
    validate_source_log(source_log_file, deals)
    market = load_prices(market_file, market=True)
    features, paths = [], []
    for _, row in deals.iterrows():
        target = load_prices(price_dir / row.price_file)
        try:
            feature, path = analyze_deal(row, target, market)
        except StudyError as error:
            raise StudyError(f"{row.deal_id}: {error}") from error
        features.append(feature)
        paths.extend(path)
    write_report(pd.DataFrame(features), pd.DataFrame(paths), out, demo=demo)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    analyze = sub.add_parser("analyze", help="Analyze verified real deals and local CSV prices")
    analyze.add_argument("--deals", type=Path, required=True)
    analyze.add_argument("--prices", type=Path, required=True, help="Folder containing each deal's price_file")
    analyze.add_argument("--market", type=Path, required=True, help="Broad-market daily price CSV")
    analyze.add_argument("--sources", type=Path, required=True, help="Manually reviewed source log CSV")
    analyze.add_argument("--out", type=Path, default=Path("results"))
    demo = sub.add_parser("demo", help="Generate and analyze clearly synthetic example data")
    demo.add_argument("--out", type=Path, default=Path("demo_output"))
    args = parser.parse_args()
    try:
        if args.command == "demo":
            from demo_data import make_demo
            deals_file, price_dir, market_file, source_log_file = make_demo(args.out / "input")
            run_analysis(deals_file, price_dir, market_file, source_log_file, args.out / "results", demo=True)
            print(f"Synthetic demo: {args.out / 'results' / 'report.html'}")
        else:
            run_analysis(args.deals, args.prices, args.market, args.sources, args.out)
            print(f"Analysis: {args.out / 'report.html'}")
    except StudyError as error:
        parser.exit(2, f"Data check failed: {error}\n")


if __name__ == "__main__":
    main()
