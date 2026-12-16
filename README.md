# Intraday Stock Scanner

A Flask app that scans the equity symbols in `ind_nifty500list.csv` using Upstox market data. It polls bulk 1-minute OHLC quotes every 30 seconds and groups matches into Large cap (Nifty 100), Midcap (Nifty Midcap 150), and Smallcap (Nifty Smallcap 250). It shows up to 30 stocks in each group, sorted by price change.

## Requirements

- Python 3.10 or newer
- An Upstox API access token with market data access
- These CSV files in the project root: `ind_nifty500list.csv`, `ind_nifty100list.csv`, `ind_niftymidcap150list.csv`, and `ind_niftysmallcap250list.csv`

## Install

Open PowerShell in the project directory and create a virtual environment:

```powershell
py -m venv .venv
```

Activate it and install the dependencies:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks environment activation, install with the virtual environment's Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Configure the Upstox token

Copy the example configuration to `secret.env`:

```powershell
Copy-Item secret.env_example secret.env
```

Edit `secret.env` and set your Upstox access token:

```dotenv
ANALYTICS_TOKEN=your_upstox_access_token
```

Keep `secret.env` private. Stock universe and cap categories come from the Nifty CSV files; `STOCK_SYMBOLS` in the example file is not used.

## Start the app

With the virtual environment active:

```powershell
python app.py
```

Or run it without activating the environment:

```powershell
.\.venv\Scripts\python.exe app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The page refreshes every 30 seconds and shows a countdown.

## Scanner controls

- **Gain threshold**: choose 0.0% to 2.0% in 0.1% steps. A threshold of 0.0% includes flat prices.
- **Period**: choose 1–10, 15, 20, 30, or 60 minutes. Gain is calculated as `(latest completed candle close / earliest candle open - 1) × 100` across the selected number of candles.
- **Check EMA 9 / Check EMA 20**: selected EMAs must be below the current price and rising over the selected period. If both are checked and available, EMA 9 must be above EMA 20. A selected EMA filter is skipped until the EMA is available.
- **Check VWAP**: requires price above VWAP and VWAP rising over the selected period.
- **Require opening gap > 1%**: applies the opening gap filter when enabled.

Results are split using the Nifty 100, Nifty Midcap 150, and Nifty Smallcap 250 CSVs. The app shows up to 30 matches per group and reports the total number of matches.

## Candle history

The scanner stores completed candles and snapshots in process memory. It starts collecting when the app starts, so a selected period needs that many candles to build history. EMA 9 and EMA 20 need 9 and 20 completed candles respectively. The page polls every 30 seconds, but a new completed 1-minute candle is recorded only when Upstox reports one. Restarting the app clears the in-memory history.

## Troubleshooting

- **HTTP 502 / missing token**: confirm `ANALYTICS_TOKEN` is set in `secret.env` and restart the app.
- **No matching stocks**: confirm Upstox market data access, check the selected filters, and allow enough candles to accumulate. The opening gap filter needs a previous-session close; turn it off if Upstox's current quote response doesn’t provide one.
- **Missing CSV error**: place all four Nifty constituent CSV files beside `app.py`.
