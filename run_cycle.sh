#!/usr/bin/env bash
set -euo pipefail

# ------------------------------------------------------------
# Multi-Timeframe Automation Wrapper
# ------------------------------------------------------------

# Path to the local virtual environment (adjust if using a global path)
VENV_PATH="./.venv"

if [[ -d "$VENV_PATH" ]]; then
  source "$VENV_PATH/bin/activate"
else
  echo "[INFO] Local virtual environment .venv not found. Running with global python3."
fi

# 1. Fetch fresh data
python3 ./fetch_data.py

# 2. Run the strategy checker
python3 ./trader.py
