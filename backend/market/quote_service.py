import csv
import re
import logging
import os
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests

from backend.auth import get_upstox_token

API_BASE = "https://api.upstox.com"
MARKET_TZ = ZoneInfo("Asia/Kolkata")
POLL_SECONDS = 30
NIFTY_500_CSV = Path(__file__).resolve().parents[2] / "ind_nifty500list.csv"
CAP_CSVS = {
    "Large cap (Nifty 100)": Path(__file__).resolve().parents[2] / "ind_nifty100list.csv",
    "Midcap (Nifty Midcap 150)": Path(__file__).resolve().parents[2] / "ind_niftymidcap150list.csv",
    "Smallcap (Nifty Smallcap 250)": Path(__file__).resolve().parents[2] / "ind_niftysmallcap250list.csv",
}
logger = logging.getLogger(__name__)
_lock = threading.Lock()
_last_poll = 0.0
_last_poll_at: datetime | None = None
_state_date = datetime.now(MARKET_TZ).date()
_error: str | None = None
_instruments: dict[str, str] | None = None
_company_names: dict[str, str] = {}
_cap_categories: dict[str, str] = {}
# Completed minute candles observed since this process started.
_history: dict[str, deque] = {}


def _configured_instruments() -> dict[str, str]:
    """Load Nifty 500 symbols and ISINs from the local NSE constituent CSV."""
    global _company_names, _cap_categories
    if not NIFTY_500_CSV.exists():
        raise ValueError(f"Nifty 500 constituent file not found: {NIFTY_500_CSV}")
    result = {}
    with NIFTY_500_CSV.open(encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            symbol = row.get("Symbol", "").strip().upper()
            isin = row.get("ISIN Code", "").strip()
            if symbol and isin and row.get("Series", "EQ").strip() == "EQ":
                result[symbol] = f"NSE_EQ|{isin}"
                _company_names[symbol] = row.get("Company Name", "").strip() or symbol
    if not result:
        raise ValueError(f"No equity instruments found in {NIFTY_500_CSV.name}")
    _cap_categories = _load_cap_categories()
    return result


def _load_cap_categories() -> dict[str, str]:
    categories = {}
    for category, csv_path in CAP_CSVS.items():
        if not csv_path.exists():
            raise ValueError(f"Market-cap constituent file not found: {csv_path.name}")
        with csv_path.open(encoding="utf-8-sig", newline="") as csv_file:
            for row in csv.DictReader(csv_file):
                symbol = row.get("Symbol", "").strip().upper()
                if symbol:
                    categories[symbol] = category
    return categories


def _get_bulk_ohlc(instruments: dict[str, str], interval: str) -> dict:
    """Fetch up to 500 instruments in one Upstox OHLC V3 request."""
    response = requests.get(
        f"{API_BASE}/v3/market-quote/ohlc",
        headers={"Authorization": f"Bearer {get_upstox_token()}", "Accept": "application/json"},
        params={"instrument_key": ",".join(instruments.values()), "interval": interval},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "success":
        raise ValueError(f"Upstox OHLC request failed: {payload}")
    # The returned dictionary is keyed by exchange symbol, not instrument key.
    data = payload.get("data") or {}
    by_key = {}
    for quote_data in data.values():
        key = quote_data.get("instrument_token")
        if key:
            by_key[key] = quote_data
    return by_key


def _ema(values: list[float], period: int) -> float:
    multiplier = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = (value - result) * multiplier + result
    return result


def _groww_chart_url(company_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", company_name.lower()).strip("-")
    return f"https://groww.in/charts/stocks/{slug}?exchange=NSE"


def _append_completed_candle(symbol: str, candle: dict) -> bool:
    timestamp = candle.get("ts")
    if timestamp is None:
        return False
    history = _history.setdefault(symbol, deque(maxlen=400))
    if history and history[-1]["ts"] == timestamp:
        return False
    if history and timestamp < history[-1]["ts"]:
        return False
    history.append({
        "ts": timestamp,
        "open": float(candle.get("open") or 0),
        "high": float(candle.get("high") or 0),
        "low": float(candle.get("low") or 0),
        "close": float(candle.get("close") or 0),
        "volume": float(candle.get("volume") or 0),
    })
    return True


def _indicators(history: deque) -> tuple[float | None, float | None, float | None]:
    candles = list(history)
    if not candles:
        return None, None, None
    closes = [candle["close"] for candle in candles]
    volume = sum(candle["volume"] for candle in candles)
    typical_volume = sum(
        ((candle["high"] + candle["low"] + candle["close"]) / 3) * candle["volume"]
        for candle in candles
    )
    ema9 = _ema(closes[-9:], 9) if len(closes) >= 9 else None
    ema20 = _ema(closes[-20:], 20) if len(closes) >= 20 else None
    vwap = typical_volume / volume if volume > 0 else None
    return ema9, ema20, vwap


def _scan_once() -> list[dict]:
    global _instruments, _state_date
    current_date = datetime.now(MARKET_TZ).date()
    if current_date != _state_date:
        _history.clear()
        _snapshots.clear()
        _state_date = current_date
    if _instruments is None:
        _instruments = _configured_instruments()
    # 500 keys fit the documented single-request OHLC V3 limit.
    intraday = _get_bulk_ohlc(_instruments, "I1")
    daily = _get_bulk_ohlc(_instruments, "1d")
    matches = []
    for symbol, instrument_key in _instruments.items():
        minute_quote = intraday.get(instrument_key)
        day_quote = daily.get(instrument_key)
        if not minute_quote or not day_quote:
            continue

        # prev_ohlc on I1 is the previous minute; add it once as a completed candle.
        previous = minute_quote.get("prev_ohlc") or {}
        is_new_candle = _append_completed_candle(symbol, previous)
        if not is_new_candle:
            continue
        history = _history.setdefault(symbol, deque(maxlen=400))
        ema9, ema20, vwap = _indicators(history)

        # Compare against the indicator/price snapshots from two completed minutes ago.
        # Store current snapshots; require a 2-step history before considering the signal.
        snapshot = {
            "price": float(previous.get("close") or 0),
            "candle_open": float(previous.get("open") or 0),
            "candle_close": float(previous.get("close") or 0),
            "vwap": vwap,
            "ema9": ema9,
            "ema20": ema20,
        }
        snapshots = _snapshots.setdefault(symbol, deque(maxlen=61))
        if not snapshot["price"]:
            continue
        day_live = day_quote.get("live_ohlc") or {}
        day_prev = day_quote.get("prev_ohlc") or {}
        day_open, previous_close = day_live.get("open"), day_prev.get("close")
        snapshot["gap_pct"] = (
            (float(day_open) / float(previous_close) - 1) * 100
            if day_open and previous_close
            else None
        )
        snapshots.append(snapshot)

    return []


_snapshots: dict[str, deque] = {}


def find_matching_stocks(
    threshold: float = 0.2,
    period: int = 2,
    check_ema9: bool = True,
    check_ema20: bool = True,
    check_vwap: bool = True,
    check_day_gap: bool = True,
) -> tuple[dict[str, list[dict]], dict[str, int], int, datetime | None, str | None]:
    """Poll at most once every 30 seconds and return matching stocks."""
    global _last_poll, _last_poll_at, _error
    with _lock:
        now = time.monotonic()
        if now - _last_poll >= POLL_SECONDS:
            try:
                _scan_once()
                _error = None
                _last_poll_at = datetime.now(MARKET_TZ)
            except Exception as exc:
                logger.exception("Upstox stock scan failed")
                _error = str(exc)
            _last_poll = now
        matches = []
        for symbol, snapshots in _snapshots.items():
            if len(snapshots) < period:
                continue
            current, old = snapshots[-1], snapshots[-period]
            if (
                check_day_gap
                and (current["gap_pct"] is None or current["gap_pct"] <= 1)
            ) or old["price"] <= 0:
                continue
            if old["candle_open"] <= 0:
                continue
            change_pct = (current["candle_close"] / old["candle_open"] - 1) * 100
            if change_pct < threshold:
                continue
            if check_vwap and (
                current["vwap"] is None or old["vwap"] is None
                or current["price"] <= current["vwap"]
                or current["vwap"] <= old["vwap"]
            ):
                continue
            ema9_ready = current["ema9"] is not None and old["ema9"] is not None
            ema20_ready = current["ema20"] is not None and old["ema20"] is not None
            if check_ema9 and ema9_ready and (
                current["ema9"] >= current["price"]
                or current["ema9"] <= old["ema9"]
            ):
                continue
            if check_ema20 and ema20_ready and (
                current["ema20"] >= current["price"]
                or current["ema20"] <= old["ema20"]
            ):
                continue
            if (
                check_ema9 and check_ema20 and ema9_ready and ema20_ready
                and current["ema9"] <= current["ema20"]
            ):
                continue
            matches.append({
                "symbol": symbol,
                "company_name": _company_names.get(symbol, symbol),
                "chart_url": _groww_chart_url(_company_names.get(symbol, symbol)),
                "price": current["price"],
                "gap_pct": current["gap_pct"],
                "price_change_pct": change_pct,
                "vwap": current["vwap"],
                "ema9": current["ema9"],
                "ema20": current["ema20"],
                "candle_count": len(_history.get(symbol, ())),
            })
        matches.sort(key=lambda item: item["price_change_pct"], reverse=True)
        category_counts = {category: 0 for category in CAP_CSVS}
        for item in matches:
            item["cap_category"] = _cap_categories.get(item["symbol"])
            if item["cap_category"] in category_counts:
                category_counts[item["cap_category"]] += 1
        groups = {
            category: [
                item for item in matches if item["cap_category"] == category
            ][:30]
            for category in CAP_CSVS
        }
        return groups, category_counts, len(matches), _last_poll_at, _error
