"""
run_rebalance.py
Monthly execution script called by GitHub Actions.
Connects momentum signals → Alpaca broker.
"""
import logging, sys, time
import pandas as pd
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
log = logging.getLogger(__name__)

from momentum_strategy import (
    get_universe, download_data, compute_signals,
    filter_universe, compute_regime, compute_weights, CONFIG
)
from broker import (
    is_market_open, get_portfolio_value, get_current_positions,
    liquidate_position, place_order
)

def main():
    log.info(f"=== MONTHLY REBALANCE: {datetime.now().date()} ===")

    # Exit immediately if market is closed (handles weekend 1st)
    if not is_market_open():
        log.info("Market closed — no action taken.")
        sys.exit(0)

    cfg = CONFIG.copy()
    cfg["backtest_end"] = str(datetime.now().date())

    # Load universe + data
    universe   = get_universe()
    tickers    = list(universe.index) + [cfg["benchmark"]]
    data       = download_data(tickers, cfg["warmup_start"], cfg["backtest_end"])
    close      = data["close"]

    # Generate signals
    composite, _, _, realized_vol = compute_signals(
        close, cfg["benchmark"], cfg)
    valid_mask = filter_universe(data, cfg["benchmark"], cfg)
    regime     = compute_regime(close[cfg["benchmark"]], cfg["regime_sma"])

    # Get latest signal (prior close)
    today    = pd.Timestamp("today").normalize()
    sig_date = composite.index[composite.index < today][-1]
    regime_v = int(regime.get(sig_date, 1))
    log.info(f"Regime: {'BULL' if regime_v else 'BEAR'} | Signal date: {sig_date.date()}")

    # Select targets
    if regime_v == 1:
        sig_row   = composite.loc[sig_date]
        vm_row    = valid_mask.loc[valid_mask.index <= sig_date].iloc[-1]
        valid_sig = sig_row[vm_row].dropna().drop(labels=[cfg["benchmark"]], errors="ignore")
        top       = list(valid_sig.sort_values(ascending=False).index[:cfg["top_n"]])
        weights   = compute_weights(top, realized_vol, sig_date, cfg)
    else:
        top, weights = [], {}
    log.info(f"Target ({len(top)} positions): {top}")

    # Execute
    portfolio_val = get_portfolio_value()
    current       = get_current_positions()
    target_set    = set(top)
    current_set   = set(current.keys())

    # Sell exits first
    for ticker in current_set - target_set:
        log.info(f"Exit: {ticker}")
        liquidate_position(ticker)
    time.sleep(5)

    # Buy / resize
    portfolio_val = get_portfolio_value()
    for ticker in top:
        target_usd  = portfolio_val * weights.get(ticker, 0)
        current_usd = current.get(ticker, 0)
        diff        = target_usd - current_usd
        if abs(diff) / portfolio_val > 0.005:
            if diff > 0:
                place_order(ticker, diff)
            else:
                # Reduce: close and re-enter at target size
                liquidate_position(ticker)
                time.sleep(2)
                place_order(ticker, target_usd)

    log.info("=== REBALANCE COMPLETE ===")

if __name__ == "__main__":
    main()
