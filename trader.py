#!/usr/bin/env python3
import json
import sys
import os
import argparse
from datetime import datetime, time
import urllib.request

# Default settings
DEFAULT_HISTORICALS = "./data/historicals.json"
DEFAULT_POSITIONS = "./data/positions.json"
DEFAULT_STATE_FILE = "./state.json"
DEFAULT_SYMBOLS = "CRDO,STRL,MPWR,VRT"

# Target allocation weights and total budget
ALLOCATION_WEIGHTS = {
    "CRDO": 0.30,
    "STRL": 0.20,
    "MPWR": 0.25,
    "VRT": 0.25
}
TOTAL_BUDGET = 1000.00

def calculate_ema(prices, period):
    if len(prices) < period:
        raise ValueError(f"Not enough data to calculate EMA of period {period}. Needed {period}, got {len(prices)}")
    ema = []
    sma = sum(prices[:period]) / period
    ema.append(sma)
    
    k = 2 / (period + 1)
    for price in prices[period:]:
        next_ema = price * k + ema[-1] * (1 - k)
        ema.append(next_ema)
    
    aligned_ema = [None] * (period - 1) + ema
    return aligned_ema

def calculate_macd(prices, fast_period=12, slow_period=26, signal_period=9):
    if len(prices) < slow_period + signal_period:
        raise ValueError(f"Not enough data to calculate MACD. Needed at least {slow_period + signal_period} prices, got {len(prices)}")
    
    ema12 = calculate_ema(prices, fast_period)
    ema26 = calculate_ema(prices, slow_period)
    
    macd_line = []
    for i in range(len(prices)):
        if ema12[i] is None or ema26[i] is None:
            macd_line.append(None)
        else:
            macd_line.append(ema12[i] - ema26[i])
            
    valid_macd = [x for x in macd_line if x is not None]
    if len(valid_macd) < signal_period:
        raise ValueError(f"Not enough valid MACD values to calculate Signal line. Needed {signal_period}, got {len(valid_macd)}")
        
    signal_ema = calculate_ema(valid_macd, signal_period)
    
    offset = (slow_period - 1) + (signal_period - 1)
    signal_line = [None] * offset + signal_ema[signal_period - 1:]
    
    return macd_line, signal_line

def merge_to_30min(bars_5m):
    merged_bars = []
    # Merge every 6 consecutive 5-minute bars into one 30-minute bar
    for i in range(0, len(bars_5m), 6):
        chunk = bars_5m[i:i+6]
        if not chunk:
            continue
        merged_bar = {
            "begins_at": chunk[0]["begins_at"],
            "open_price": chunk[0]["open_price"],
            "close_price": chunk[-1]["close_price"],
            "high_price": str(max(float(b["high_price"]) for b in chunk)),
            "low_price": str(min(float(b["low_price"]) for b in chunk)),
            "volume": sum(int(b["volume"]) for b in chunk),
            "session": chunk[0]["session"],
            "interpolated": chunk[0]["interpolated"],
            "symbol": chunk[0]["symbol"]
        }
        merged_bars.append(merged_bar)
    return merged_bars

def load_state(state_file, active_positions):
    if os.path.exists(state_file):
        try:
            with open(state_file, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"Warning: Failed to load state file, initializing fresh: {e}", file=sys.stderr)
            
    state = {"portfolio": {}}
    for symbol, weight in ALLOCATION_WEIGHTS.items():
        shares = active_positions.get(symbol, 0.0)
        cash_allocated = 0.0 if shares > 0.0 else TOTAL_BUDGET * weight
        state["portfolio"][symbol] = {
            "allocated_cash": cash_allocated,
            "shares": shares,
            "highest_price_since_buy": 0.0
        }
    return state

def save_state(state_file, state):
    try:
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        with open(state_file, "w") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        print(f"Error saving state: {e}", file=sys.stderr)

def send_discord_webhook(webhook_url, payload):
    try:
        req = urllib.request.Request(
            webhook_url,
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json', 'User-Agent': 'TrendTrader/2.0'}
        )
        with urllib.request.urlopen(req) as response:
            response.read()
    except Exception as e:
        print(f"Error sending Discord Webhook: {e}", file=sys.stderr)

def post_to_discord(webhook_url, symbol, action, price, reason, shares_held, allocated_cash):
    color = 3066993 if action == "buy" else 15158332
    
    embed = {
        "title": f"📊 Multi-Timeframe Alert: {symbol}",
        "description": reason,
        "color": color,
        "fields": [
            {"name": "Symbol", "value": symbol, "inline": True},
            {"name": "Action", "value": action.upper(), "inline": True},
            {"name": "Market Price (5m)", "value": f"${price:.2f}", "inline": True}
        ],
        "footer": {
            "text": "Trend Trader Bot"
        },
        "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    }
    
    if action == "buy":
        embed["fields"].append({"name": "Order Amount", "value": f"${allocated_cash:.2f}", "inline": True})
    elif action == "sell":
        embed["fields"].append({"name": "Shares to Sell", "value": f"{shares_held}", "inline": True})
        
    payload = {
        "embeds": [embed]
    }
    send_discord_webhook(webhook_url, payload)

def main():
    parser = argparse.ArgumentParser(description="Multi-Timeframe Strategy Checker (30m MACD + 5m ATR Stop)")
    parser.add_argument("--historicals", default=DEFAULT_HISTORICALS, help="Path to historicals JSON file")
    parser.add_argument("--positions", default=DEFAULT_POSITIONS, help="Path to positions JSON file")
    parser.add_argument("--symbols", default=DEFAULT_SYMBOLS, help="Comma-separated list of symbols")
    parser.add_argument("--state-file", default=DEFAULT_STATE_FILE, help="Path to state file")
    parser.add_argument("--discord-webhook", help="Discord Webhook URL for trade alerts")
    parser.add_argument("--bypass-hours", action="store_true", help="Bypass market hours check")
    
    # State update arguments
    parser.add_argument("--update", action="store_true", help="Update state file based on executed trade")
    parser.add_argument("--symbol", help="Symbol traded")
    parser.add_argument("--action", choices=["buy", "sell"], help="Action executed")
    parser.add_argument("--price", type=float, help="Execution price per share")
    parser.add_argument("--quantity", type=float, help="Executed quantity of shares")
    parser.add_argument("--cash-spent", type=float, help="For buy: actual USD spent")

    parser.add_argument("--fast", type=int, default=12, help="Fast EMA period")
    parser.add_argument("--slow", type=int, default=26, help="Slow EMA period")
    parser.add_argument("--signal", type=int, default=9, help="Signal line period")
    
    args = parser.parse_args()

    # Verify trading hours if not bypassed
    if not args.bypass_hours and not args.update:
        now = datetime.now()
        if now.weekday() >= 5:
            print(json.dumps({"error": "Market closed (weekend)", "status": "inactive"}))
            sys.exit(0)
            
        start_trade = time(6, 30)
        end_trade = time(13, 5)
        current_time = now.time()
        
        if current_time < start_trade or current_time > end_trade:
            print(json.dumps({
                "error": f"Market closed. Local time {now.strftime('%H:%M:%S')} is outside regular hours (6:30 AM to 1:00 PM PT)", 
                "status": "inactive"
            }))
            sys.exit(0)

    # Handle direct state updates
    if args.update:
        if not args.symbol or not args.action or not args.price or not args.quantity:
            print(json.dumps({"error": "Missing arguments for --update. Need --symbol, --action, --price, --quantity"}))
            sys.exit(1)
        
        symbol = args.symbol.upper()
        state = load_state(args.state_file, {})
        if symbol not in state["portfolio"]:
            state["portfolio"][symbol] = {"allocated_cash": 0.0, "shares": 0.0}
            
        if args.action == "buy":
            spent = args.cash_spent if args.cash_spent is not None else args.quantity * args.price
            current_cash = state["portfolio"][symbol]["allocated_cash"]
            state["portfolio"][symbol]["allocated_cash"] = max(0.0, current_cash - spent)
            state["portfolio"][symbol]["shares"] += args.quantity
            print(f"Updated {symbol} in state: BOUGHT {args.quantity} shares @ {args.price}, remaining allocated cash: {state['portfolio'][symbol]['allocated_cash']:.2f}")
        elif args.action == "sell":
            proceeds = args.quantity * args.price
            state["portfolio"][symbol]["allocated_cash"] += proceeds
            state["portfolio"][symbol]["shares"] = max(0.0, state["portfolio"][symbol]["shares"] - args.quantity)
            print(f"Updated {symbol} in state: SOLD {args.quantity} shares @ {args.price}, new allocated cash: {state['portfolio'][symbol]['allocated_cash']:.2f}")
            
        save_state(args.state_file, state)
        sys.exit(0)

    # Standard strategy check flow
    if not os.path.exists(args.historicals) or not os.path.exists(args.positions):
        print(json.dumps({"error": f"Historicals or positions file not found. Historicals: {args.historicals}, Positions: {args.positions}"}))
        sys.exit(1)

    symbols = [s.strip().upper() for s in args.symbols.split(",")]

    try:
        with open(args.positions, "r") as f:
            positions_data = json.load(f)
    except Exception as e:
        print(json.dumps({"error": f"Failed to read positions file: {str(e)}"}))
        sys.exit(1)

    active_positions = {}
    positions_list = positions_data.get("data", {}).get("positions", [])
    for pos in positions_list:
        symbol = pos.get("symbol", "").upper()
        available_shares = float(pos.get("shares_available_for_sells", 0.0))
        if available_shares > 0:
            active_positions[symbol] = available_shares

    state = load_state(args.state_file, active_positions)
    
    # Sync portfolio state with current Robinhood holdings
    for symbol in symbols:
        if symbol not in state["portfolio"]:
            state["portfolio"][symbol] = {"allocated_cash": 0.0, "shares": 0.0, "highest_price_since_buy": 0.0}
            
        rh_shares = active_positions.get(symbol, 0.0)
        
        # If we hold shares, sync shares and set allocated cash to 0
        if rh_shares > 0.0:
            state["portfolio"][symbol]["shares"] = rh_shares
            state["portfolio"][symbol]["allocated_cash"] = 0.0
            if state["portfolio"][symbol].get("highest_price_since_buy", 0.0) == 0.0:
                state["portfolio"][symbol]["highest_price_since_buy"] = 0.0
        else:
            state["portfolio"][symbol]["shares"] = 0.0
            state["portfolio"][symbol]["highest_price_since_buy"] = 0.0
            # Reset to target percentage budget
            weight = ALLOCATION_WEIGHTS.get(symbol, 0.0)
            state["portfolio"][symbol]["allocated_cash"] = TOTAL_BUDGET * weight
            
    save_state(args.state_file, state)

    try:
        with open(args.historicals, "r") as f:
            historicals_data = json.load(f)
    except Exception as e:
        print(json.dumps({"error": f"Failed to read historicals file: {str(e)}"}))
        sys.exit(1)

    results_list = historicals_data.get("data", {}).get("results", [])
    historicals_by_symbol = {r.get("symbol").upper(): r for r in results_list if r.get("symbol")}

    output = {}

    for symbol in symbols:
        hist = historicals_by_symbol.get(symbol)
        if not hist:
            output[symbol] = {"action": "error", "reason": f"No historical data found for {symbol}"}
            continue

        bars_5m = hist.get("bars", [])
        if len(bars_5m) < (args.slow + args.signal + 5) * 6:
            output[symbol] = {
                "action": "error", 
                "reason": f"Not enough 5m bars for {symbol}. Got {len(bars_5m)}, need at least {(args.slow + args.signal + 5) * 6}"
            }
            continue

        # Sync state tracking details
        last_timestamp = state["portfolio"][symbol].get("last_timestamp", "")
        shares_held = state["portfolio"][symbol]["shares"]
        allocated_cash = state["portfolio"][symbol]["allocated_cash"]
        highest_price_since_buy = state["portfolio"][symbol].get("highest_price_since_buy", 0.0)

        # Get times and prices
        prices_5m = [float(b["close_price"]) for b in bars_5m]
        times_5m = [b["begins_at"] for b in bars_5m]

        # Find starting index on 5-minute bars
        start_idx_5m = 1
        if last_timestamp:
            for idx in range(1, len(bars_5m) - 1):
                if bars_5m[idx]["begins_at"] > last_timestamp:
                    start_idx_5m = idx
                    break
            else:
                start_idx_5m = len(bars_5m) - 1
        else:
            start_idx_5m = len(bars_5m) - 1

        # Loop through all closed 5-minute bars
        for idx_5m in range(start_idx_5m, len(bars_5m) - 1):
            time_curr_5m = times_5m[idx_5m]
            price_curr_5m = prices_5m[idx_5m]

            # 1. 5-Minute ATR Calculation at this index
            tr_list_5m = []
            for j in range(1, idx_5m + 1):
                h = float(bars_5m[j]["high_price"])
                l = float(bars_5m[j]["low_price"])
                c_prev = float(bars_5m[j-1]["close_price"])
                tr = max(h - l, abs(h - c_prev), abs(l - c_prev))
                tr_list_5m.append(tr)
            atr_5m_14 = sum(tr_list_5m[-14:]) / 14.0 if len(tr_list_5m) >= 14 else 1.0

            # 2. 30-Minute MACD Crossover evaluation at this index
            bars_5m_subset = bars_5m[:idx_5m+1]
            bars_30m_subset = merge_to_30min(bars_5m_subset)
            prices_30m = [float(b["close_price"]) for b in bars_30m_subset]

            # Verify if there is enough data for 30m MACD
            if len(prices_30m) < args.slow + args.signal + 5:
                # Skip MACD checks until we have enough aggregated bars
                macd_curr_30m = 0.0
                sig_curr_30m = 0.0
                crossed_below = False
                crossed_above = False
                is_above = False
                time_curr_30m = time_curr_5m
            else:
                try:
                    macd_line_30m, signal_line_30m = calculate_macd(prices_30m, args.fast, args.slow, args.signal)
                    macd_prev_30m = macd_line_30m[-3]
                    sig_prev_30m = signal_line_30m[-3]
                    macd_curr_30m = macd_line_30m[-2]
                    sig_curr_30m = signal_line_30m[-2]
                    time_curr_30m = bars_30m_subset[-2]["begins_at"]
                    
                    if macd_prev_30m is not None and sig_prev_30m is not None and macd_curr_30m is not None and sig_curr_30m is not None:
                        crossed_below = (macd_prev_30m >= sig_prev_30m) and (macd_curr_30m < sig_curr_30m)
                        crossed_above = (macd_prev_30m <= sig_prev_30m) and (macd_curr_30m > sig_curr_30m)
                        is_above = macd_curr_30m > sig_curr_30m
                    else:
                        crossed_below = False
                        crossed_above = False
                        is_above = False
                except Exception:
                    crossed_below = False
                    crossed_above = False
                    is_above = False
                    macd_curr_30m = 0.0
                    sig_curr_30m = 0.0
                    time_curr_30m = time_curr_5m

            # Prevent alerts on stale data from previous trading days
            try:
                bar_date_str = time_curr_5m.split("T")[0]
                current_date_str = datetime.utcnow().strftime("%Y-%m-%d")
                is_stale_bar = (bar_date_str != current_date_str)
            except Exception:
                is_stale_bar = False

            has_position = shares_held > 0.0

            # Update highest price reached on the 5-minute interval during holding period
            if has_position:
                if highest_price_since_buy == 0.0:
                    highest_price_since_buy = price_curr_5m
                else:
                    highest_price_since_buy = max(highest_price_since_buy, price_curr_5m)
                state["portfolio"][symbol]["highest_price_since_buy"] = highest_price_since_buy

            # Chandelier Exit Trailing Stop target (evaluated on 5-minute ATR and price)
            trailing_stop = highest_price_since_buy - (3.0 * atr_5m_14)
            hit_trailing_stop = has_position and (price_curr_5m < trailing_stop)

            action = "hold"
            reason = "No crossover or stop-loss trigger detected."
            trade_amount = 0.0

            if hit_trailing_stop:
                if is_stale_bar:
                    action = "hold"
                    reason = f"5m trailing stop-loss triggered on a previous trading day ({time_curr_5m}). Skipping notification."
                else:
                    action = "sell"
                    reason = f"🚨 5m TRAILING STOP-LOSS TRIGGERED: Price ${price_curr_5m:.2f} fell below stop level ${trailing_stop:.2f} (5m ATR={atr_5m_14:.2f}, Peak since buy=${highest_price_since_buy:.2f}). SELL all {shares_held} shares."
                    trade_amount = shares_held
                    shares_held = 0.0
                    highest_price_since_buy = 0.0
            elif crossed_below:
                if has_position:
                    if is_stale_bar:
                        action = "hold"
                        reason = f"30m MACD crossed below signal on a previous trading day ({time_curr_30m}). Skipping notification."
                    else:
                        action = "sell"
                        reason = f"30m MACD crossed below signal at {time_curr_30m} (MACD={macd_curr_30m:.4f}, Signal={sig_curr_30m:.4f}, Price=${price_curr_5m:.2f}). SELL all {shares_held} shares."
                        trade_amount = shares_held
                        shares_held = 0.0
                        highest_price_since_buy = 0.0
                else:
                    action = "hold"
                    reason = f"30m MACD crossed below signal, but no position exists to sell."
            elif crossed_above:
                if not has_position and allocated_cash > 0.0:
                    if is_stale_bar:
                        action = "hold"
                        reason = f"30m MACD crossed above signal on a previous trading day ({time_curr_30m}). Skipping notification."
                    else:
                        action = "buy"
                        reason = f"30m MACD crossed above signal at {time_curr_30m} (MACD={macd_curr_30m:.4f}, Signal={sig_curr_30m:.4f}, Price=${price_curr_5m:.2f}). BUY with allocated cash of ${allocated_cash:.2f}."
                        trade_amount = allocated_cash
                        shares_held = allocated_cash / price_curr_5m
                        allocated_cash = 0.0
                        highest_price_since_buy = price_curr_5m
                elif has_position:
                    action = "hold"
                    reason = f"30m MACD crossed above signal, but position already exists ({shares_held} shares)."
                else:
                    action = "hold"
                    reason = f"30m MACD crossed above signal, but no allocated cash is available to buy."
            else:
                state_str = "above" if is_above else "below"
                reason = f"No crossover. 30m MACD is {state_str} signal (MACD={macd_curr_30m:.4f}, Signal={sig_curr_30m:.4f}, Price=${price_curr_5m:.2f}). Stop level: ${trailing_stop:.2f} (Peak: ${highest_price_since_buy:.2f})"

            # Send alert if necessary
            webhook_url = args.discord_webhook or state.get("discord_webhook")
            if action in ["buy", "sell"] and webhook_url:
                post_to_discord(
                    webhook_url, 
                    symbol, 
                    action, 
                    price_curr_5m, 
                    reason, 
                    trade_amount if action == "sell" else shares_held, 
                    trade_amount if action == "buy" else allocated_cash
                )

            last_timestamp = time_curr_5m

            # Save state changes locally in loop
            state["portfolio"][symbol]["shares"] = shares_held
            state["portfolio"][symbol]["allocated_cash"] = allocated_cash
            state["portfolio"][symbol]["highest_price_since_buy"] = highest_price_since_buy
            state["portfolio"][symbol]["last_timestamp"] = last_timestamp

            # Record latest loop result for output
            output[symbol] = {
                "action": action,
                "reason": reason,
                "symbol": symbol,
                "price": price_curr_5m,
                "time": time_curr_5m,
                "macd_curr_30m": macd_curr_30m,
                "sig_curr_30m": sig_curr_30m,
                "atr_5m": atr_5m_14,
                "stop_level": trailing_stop,
                "shares_held": shares_held,
                "allocated_cash": allocated_cash,
                "trade_amount": trade_amount
            }

        # Fallback to save last_timestamp if loop did not run
        if not state["portfolio"][symbol].get("last_timestamp"):
            state["portfolio"][symbol]["last_timestamp"] = times_5m[-2]

    save_state(args.state_file, state)
    print(json.dumps(output, indent=2))

if __name__ == "__main__":
    main()
