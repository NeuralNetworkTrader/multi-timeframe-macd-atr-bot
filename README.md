# Multi-Timeframe Trading Strategy Bot

This repository implements a multi-timeframe swing-trading bot using **Robinhood** for execution/portfolio data and **yFinance** for real-time analysis.

## Core Strategy

This bot runs a hybrid multi-timeframe approach designed to maximize trends while rapidly minimizing downside risks:
1. **Entry Trend Validation (30-Minute MACD)**: The bot checks the 30-minute MACD crossover. It only triggers a `BUY` signal when the 30-minute MACD line crosses above the 30-minute Signal line, ensuring you enter only during verified upward momentum.
2. **Risk Mitigation (5-Minute ATR Trailing Stop)**: While holding a position, the bot tracks the highest price reached since the buy event using 5-minute bars. It sets a Chandelier Exit trailing stop-loss target at `Peak Price - (3.0 * 5m ATR)`. If the price falls below this stop-loss, it immediately triggers a `SELL` (exiting to cash) without waiting for the slower 30-minute MACD line to cross back down.
3. **Sequential Crossover Evaluation**: The analysis script scans all bars that have closed since the last execution. This prevents missing crossovers that occur during market gaps (overnight) or between cron cycles.

---

### Setup Instructions: Installing Antigravity

**1. Install the Antigravity CLI**
First, you need to pull down the Antigravity command-line interface onto your Ubuntu server:
```bash
curl -fsSL https://antigravity.google/cli/install.sh | bash
```

**2. Launch the Environment**
Once the installation is complete, simply launch the terminal user interface by typing:
```bash
agy
```

**3. Configure the Guardrails (The Crucial Step!)**
To ensure safe execution, you must apply system guardrails. Inside the Antigravity TUI, use these slash commands to establish strict boundaries:
* `/help`: Pulls up the shortcut menu to navigate the interface.
* `/config`: Adjusts specific model parameters and customizes the UI.
* `/permissions`: **This is the most important command for trading.** This sets the agentic behaviors, allowing you to define whether the AI requires strict human approval before executing a trade, or if it is granted "always-proceed" clearance.

**4. Establish the Dual-Scope MCP Bridge**
To connect your local trading logic to the AI agent, ensure your Node-based `mcp-remote` bridges are actively running alongside your Python strategy scripts. You must verify that your scheduled cron jobs and the MCP bridge processes are both alive and communicating via your system logs.

**5. Secure Remote Piloting**
You will need to configure your firewall rules, secure SSH tunnels, and routing to pilot this system remotely.

---

### 1. Requirements for setting up
* Python 3.8+
* A virtual environment is highly recommended. And SNAPSHOT!
* Make an image or backup just in case if you do this on your main box.

### 2. Installation
Clone the repository and set up a Python virtual environment:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r - <<EOF
yfinance
pandas
requests
python-dotenv
robin_stocks
EOF
```

### 3. Configuration
1. **Credentials**: Copy `.env.example` to `.env` and enter your Robinhood credentials:
   ```bash
   cp .env.example .env
   ```
2. **Portfolio State**: Copy `state.json.example` to `state.json` and configure your allocation weights, target budget, and Discord webhook URL:
   ```bash
   cp state.json.example state.json
   ```

### 4. Running the Bot
Make scripts executable:
```bash
chmod +x fetch_data.py trader.py run_cycle.sh
```
Run manually to test connection and initialize state files:
```bash
./run_cycle.sh
```

### 5. Automated Scheduling (Cron Job)
To run the checks automatically every 5 minutes during trading hours (6:30 AM to 1:00 PM Pacific Time), add the following line to your crontab (`crontab -e`):
```cron
# Run every 5 minutes during trading hours (Monday-Friday)
*/5 6-13 * * 1-5 /path/to/your/trading_bot_release/run_cycle.sh >> /path/to/your/trading_bot_release/cron.log 2>&1
```
*(Adjust the hour bounds `6-13` if your system is in a different timezone than Pacific).*
