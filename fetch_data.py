#!/usr/bin/env python3
"""
Fetch Robinhood market data and write the JSON files used by the multi-timeframe strategy.

- Historical bars: 5-minute interval, regular-hours, last 5 days.
- Positions: current equity positions for the logged-in account.
"""

import os
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load credentials from .env
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
USERNAME = os.getenv("ROBINHOOD_USERNAME")
PASSWORD = os.getenv("ROBINHOOD_PASSWORD")
MFA_CODE = os.getenv("ROBINHOOD_MFA_CODE")  # optional
ACCOUNT_NUMBER = os.getenv("ROBINHOOD_ACCOUNT_NUMBER")

if not USERNAME or not PASSWORD or not ACCOUNT_NUMBER:
    raise RuntimeError("Please fill in ROBINHOOD_USERNAME, ROBINHOOD_PASSWORD, and ROBINHOOD_ACCOUNT_NUMBER in .env")

# Install / import robin_stocks
try:
    import robin_stocks.robinhood as rh
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "robin_stocks"])
    import robin_stocks.robinhood as rh

# Login
login_kwargs = {"username": USERNAME, "password": PASSWORD}
if MFA_CODE:
    login_kwargs["mfa_code"] = MFA_CODE
rh.login(**login_kwargs)

# Fetch 5-minute historicals for the symbols specified in the environment or a default list
symbols = ["CRDO", "STRL", "MPWR", "VRT"]
results = []
for s in symbols:
    print(f"Fetching 5-minute historicals for {s}...")
    raw_data = rh.get_stock_historicals(
        s,
        interval="5minute",
        span="week",
        bounds="regular",
    )
    results.append({"symbol": s, "bars": raw_data})

historicals_payload = {"data": {"results": results}}

# Write to local file
scratch_dir = "./data"
os.makedirs(scratch_dir, exist_ok=True)
historicals_path = os.path.join(scratch_dir, "historicals.json")
with open(historicals_path, "w") as f:
    json.dump(historicals_payload, f, indent=2)

# Fetch positions & cash for the specified account
print("Fetching positions and account cash...")
positions = rh.get_open_stock_positions(account_number=ACCOUNT_NUMBER)
profile = rh.load_account_profile(account_number=ACCOUNT_NUMBER)
cash = float(profile.get("cash", 0.0))

positions_payload = {
    "data": {
        "positions": positions,
        "cash": cash
    }
}
positions_path = os.path.join(scratch_dir, "positions.json")
with open(positions_path, "w") as f:
    json.dump(positions_payload, f, indent=2)

print("✅  Data fetched and written:")
print(f"  • Historicals → {historicals_path}")
print(f"  • Positions   → {positions_path}")

# Logout
rh.logout()
