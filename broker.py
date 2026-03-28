"""
broker.py — Alpaca execution adapter for the momentum strategy.
Handles both paper and live trading via environment variables.
"""
import os, time, logging
import alpaca_trade_api as tradeapi

log = logging.getLogger(__name__)

PAPER    = True   # ← set False for live money
BASE_URL = ("https://paper-api.alpaca.markets" if PAPER
            else "https://api.alpaca.markets")

api = tradeapi.REST(
    key_id     = os.environ["ALPACA_KEY"],
    secret_key = os.environ["ALPACA_SECRET"],
    base_url   = BASE_URL,
    api_version= "v2",
)

def is_market_open():
    return api.get_clock().is_open

def get_portfolio_value():
    return float(api.get_account().portfolio_value)

def get_current_positions():
    return {p.symbol: float(p.market_value) for p in api.list_positions()}

def liquidate_position(ticker):
    try:
        api.close_position(ticker)
        log.info(f"  Closed {ticker}")
    except Exception as e:
        log.warning(f"  Close failed {ticker}: {e}")

def place_order(ticker, notional_usd):
    notional = round(notional_usd, 2)
    if notional < 1:
        return
    try:
        api.submit_order(symbol=ticker, notional=notional,
                         side="buy", type="market", time_in_force="day")
        log.info(f"  Buy {ticker} ${notional:,.0f}")
    except Exception as e:
        log.warning(f"  Order failed {ticker}: {e}")
