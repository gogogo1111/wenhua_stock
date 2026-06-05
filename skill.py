"""
wenhua skill - OpenCode 技能定义

将文华财经行情数据封装为可复用的 Python 模块。
纯 Python 标准库，零外部依赖，通过 TCP 直连文华财经行情服务器。

Supports:
  - K-line (日/周/月/季/年/分钟线)
  - TLine (分时线/日内走势)
  - Detailed Transactions (逐笔成交明细/Tick)
  - Long connection reuse (长连接复用)
  - Real-time quote push (实时行情推送)
  - Auto-reconnect (自动重连)

Experimental:
  - Contract list (合约码表) - may require authenticated login
  - Market status (市场状态) - may require authenticated login
"""

SKILL_META = {
    "name": "wenhua-market-data",
    "description": "文华财经行情数据源 - TCP协议获取期货/股票K线、分时线、逐笔成交、实时行情",
    "version": "0.2.0",
    "author": "wenhua",
    "requires": [],
    "entry": "wenhua.client:WenhuaClient",
}

SKILL_CONFIG = {
    "ips_xml": "ips.xml",
    "default_username": "whmobile",
    "default_password": "wh",
    "default_net_type": 2,
    "default_cycle": 6,
    "default_num": 500,
}
