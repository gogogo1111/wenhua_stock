#!/usr/bin/env python3
"""
wenhua demo - 演示如何获取文华财经行情数据

使用前确保已安装依赖: 无需额外依赖（仅使用标准库）

用法:
    python -m wenhua.demo

或作为库使用:
    from wenhua import WenhuaClient
    from wenhua.client import fetch_kline
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wenhua import WenhuaClient
from wenhua.protocol import CYCLE_NAMES


def demo_list_servers():
    """列出可用服务器."""
    client = WenhuaClient()
    servers = client.list_servers(service_type=WenhuaClient.SERVICE_QUOTE)
    print(f"=== 行情服务器 ({len(servers)} 个) ===")
    for s in servers:
        net = {1: "联通", 2: "电信", 3: "移动"}.get(s['netType'], '?')
        print(f"  {s['name']}:{s['port']}  {net}  {s['desc']}")


def demo_fetch_kline():
    """获取K线数据示例.

    注意: 需要替换为你的实际 market_id 和 contract_id.
    可以从 Android 应用日志中找到这些值。
    """
    # 示例: 上海期货交易所(47), 合约号需要根据实际合约填写
    # market_id 可以从 Constants.java 或日志中找到
    MARKET_ID = 47       # 示例: 上海期货
    CONTRACT_ID = 0      # 需要替换为实际合约号
    CYCLE = 6            # 日线

    print(f"\n=== 获取K线: market={MARKET_ID}, contract={CONTRACT_ID}, cycle={CYCLE_NAMES[CYCLE]} ===")

    client = WenhuaClient()
    client.set_network_type(WenhuaClient.NET_TELECOM)

    try:
        host, port = client.connect()
        print(f"已连接: {host}:{port}")

        ok = client.login()
        print(f"登录: {'成功' if ok else '失败'}")

        if ok:
            bars = client.get_kline(MARKET_ID, CONTRACT_ID, cycle=CYCLE, num=500)
            print(f"获取到 {len(bars)} 根K线")

            if bars:
                # 打印最近5根
                print("\n最近5根K线:")
                print(f"{'时间':<20} {'开盘':>10} {'最高':>10} {'最低':>10} {'收盘':>10} {'成交量':>12}")
                for bar in bars[-5:]:
                    from datetime import datetime
                    dt = datetime.fromtimestamp(bar.time)
                    print(f"{str(dt):<20} {bar.open:>10.2f} {bar.high:>10.2f} "
                          f"{bar.low:>10.2f} {bar.close:>10.2f} {bar.volume:>12.0f}")
    finally:
        client.close()


if __name__ == "__main__":
    demo_list_servers()
    print()
    print("提示: demo_fetch_kline 需要提供有效的 market_id 和 contract_id")
    print("这些值可以从 Android 应用的日志中找到，格式如: marketId:47, nameId:12345")
    print()
    print("示例代码:")
    print("  from wenhua import WenhuaClient")
    print("  client = WenhuaClient()")
    print("  client.connect()")
    print("  client.login()")
    print("  bars = client.get_kline(47, 12345, cycle=6, num=500)")
