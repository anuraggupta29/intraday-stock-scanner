# Run script
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe app.py

# Intraday Stock Scanner

A Flask web app that scans the equity symbols in `ind_nifty500list.csv` using the Upstox market data API. It polls bulk 1-minute OHLC quotes every 30 seconds and displays up to 50 matching stocks, sorted by price change over the selected period.

## Requirements

- Python 3.10 or newer
- An Upstox API access token with market data access
- The Nifty 500 constituent file `ind_nifty500list.csv` in the project root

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

If PowerShell blocks environment activation, use the virtual environment's Python directly:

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

Keep `secret.env` private. The scanner reads the Nifty 500 symbols from `ind_nifty500list.csv`; it does not use `STOCK_SYMBOLS` from the example file.

## Start the app

With the virtual environment active:

```powershell
python app.py
```

Or run it without activating the environment:

```powershell
.\.venv\Scripts\python.exe app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser. The page refreshes every 30 seconds and shows a countdown to the next refresh.

## Scanner controls

- **Gain threshold**: minimum percentage price change over the selected period. A threshold of `0` includes flat prices.
- **Period**: compare current price and selected indicator slopes with their values 2–6 minutes earlier.
- **Check EMA 9 / Check EMA 20**: selected EMAs must be below the current price and rising over the selected period. When both are selected, EMA 9 must also be above EMA 20.
- **Check VWAP**: requires price above VWAP and VWAP rising over the selected period.
- **Require opening gap > 1%**: applies the opening gap filter when enabled.

The scanner keeps candle and snapshot history in process memory. It starts collecting when the app starts, so the selected comparison period needs that many polling intervals to build history. EMA 9 and EMA 20 require 9 and 20 completed candles respectively. Restarting the app clears this history.

## Troubleshooting

- **HTTP 502 / missing token**: confirm `ANALYTICS_TOKEN` is set in `secret.env` and restart the app.
- **No matching stocks**: confirm market data access is enabled for the Upstox token, that the market is open, and review the selected filters. The opening-gap filter needs a previous-session close; disable it if the current quote response does not provide one.
- **Missing CSV error**: place `ind_nifty500list.csv` in the same directory as `app.py`.
