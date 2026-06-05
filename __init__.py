"""
wenhua - 文华财经行情数据源

Supports:
  - K-line data (daily/weekly/monthly/minute)
  - Time-sharing / intraday (TLine)
  - Detailed transactions (tick data)
  - A-share stock code lookup (e.g. "000001", "600000")
  - Long connection reuse + auto-reconnect

Usage:
    from wenhua import WenhuaClient

    # Short-lived
    from wenhua.client import fetch_kline
    bars = fetch_kline("000001", cycle=6, num=500)

    # Long connection with stock codes
    client = WenhuaClient()
    client.connect()
    client.login()
    kline = client.get_kline("000001", cycle=6, num=500)
    tline = client.get_tline("600000")
    ticks = client.get_detailed_transactions("300750", num=50)

    # Search symbols
    from wenhua import search_symbols
    results = search_symbols("茅台")
"""

from .client import WenhuaClient
from .protocol import (
    KLineBar, TLineBar, TickBar, ContractInfo, MarketStatus, DynamicQuote,
    CYCLE_1MIN, CYCLE_5MIN, CYCLE_15MIN, CYCLE_30MIN,
    CYCLE_1HOUR, CYCLE_4HOUR, CYCLE_DAY, CYCLE_WEEK, CYCLE_MONTH,
    CYCLE_NAMES, MARKET_IDS,
)
from .symbols import resolve, search_symbols, lookup_stock, lookup_index

__version__ = "0.2.0"
__all__ = [
    "WenhuaClient",
    "KLineBar", "TLineBar", "TickBar", "ContractInfo", "MarketStatus", "DynamicQuote",
    "CYCLE_1MIN", "CYCLE_5MIN", "CYCLE_15MIN", "CYCLE_30MIN",
    "CYCLE_1HOUR", "CYCLE_4HOUR", "CYCLE_DAY", "CYCLE_WEEK", "CYCLE_MONTH",
    "CYCLE_NAMES", "MARKET_IDS",
    "resolve", "search_symbols", "lookup_stock", "lookup_index",
]
