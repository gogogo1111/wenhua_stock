"""
wenhua.client - 文华财经行情客户端

支持功能:
  - K线数据 (日/周/月/分钟)
  - 分时线 (日内走势)
  - 成交明细 (逐笔成交)
  - 合约列表 (码表)
  - 市场状态 (开闭盘)
  - 行情订阅 (实时推送)
  - 长连接复用 + 自动重连
  - A股代码直接查询 (如 "000001", "600000")

Usage:
    from wenhua import WenhuaClient

    with WenhuaClient() as c:
        c.connect()
        c.login()

        # 直接传 A 股代码
        bars = c.get_kline("000001", cycle=6, num=500)
        tline = c.get_tline("600000")
        ticks = c.get_detailed_transactions("300750", num=50)

        # 或传 market_id/name_id
        bars = c.get_kline(0, 16, cycle=6, num=500)
"""

import os
import random
import socket
import struct
import time
from typing import List, Optional, Dict, Callable, Any, Tuple, Union

from .protocol import (
    # Frame types
    FRAM_HEAD_SIZE, FRAM_HEAD_FLAG,
    SUB_FRAM_HEAD_SIZE, EXTRA_SUB_FRAM_HEAD_SIZE,
    LOGIN_FRAME_TYPE_REQ, LOGIN_FRAME_TYPE_RES,
    KLING_FRAME_TYPE_REQ, KLING_FRAME_TYPE_RES,
    TLINE_FRAME_TYPE_REQ, TLINE_FRAME_TYPE_RES,
    DETAILED_TRANSACTION_FRAME_TYPE_REQ, DETAILED_TRANSACTION_FRAME_TYPE_RES,
    CONTRACT_FRAME_TYPE_REQ, CONTRACT_FRAME_TYPE_RES,
    MARKET_STATUS_FRAME_TYPE_REQ, MARKET_STATUS_FRAME_TYPE_RES,
    DYNAMIC_PUSH_FRAME_TYPE,
    PUSH_FRAME_TYPES, CYCLE_DAY, CYCLE_NAMES,
    # Builders
    build_login_frame, build_kline_request,
    build_tline_request, build_detailed_transaction_request,
    build_contract_request, build_market_status_request,
    # Parsers
    parse_kline_response, parse_tline_response,
    parse_detailed_transaction_response, parse_contract_response,
    parse_market_status_response, parse_dynamic_push, parse_frame_head,
    # Data classes
    FrameHead, KLineBar, TLineBar, TickBar, ContractInfo,
    MarketStatus, DynamicQuote, is_push_frame, is_response_for,
)
import xml.etree.ElementTree as ET


def _load_ips(xml_path: str = None) -> Dict[int, List[Dict]]:
    if xml_path is None:
        xml_path = os.path.join(os.path.dirname(__file__), 'ips.xml')

    tree = ET.parse(xml_path)
    root = tree.getroot()

    servers: Dict[int, List[Dict]] = {}
    for ip_elem in root.findall('ip'):
        st = int(ip_elem.get('serviceType', '1'))
        servers.setdefault(st, []).append({
            'name': ip_elem.get('name', ''),
            'name_v6': ip_elem.get('name_v6', ''),
            'port': int(ip_elem.get('port', '8206')),
            'netType': int(ip_elem.get('netType', '2')),
            'desc': ip_elem.get('description', ''),
        })
    return servers


class WenhuaClient:
    """文华财经行情TCP客户端 - 支持长连接复用."""

    SERVICE_QUOTE = 1
    SERVICE_TRADE = 2
    SERVICE_OPTION = 3
    SERVICE_CONFIG = 4
    SERVICE_ICS = 5
    SERVICE_NEWS = 6

    NET_TELECOM = 2
    NET_UNICOM = 1
    NET_MOBILE = 3

    def __init__(self, ips_xml: str = None):
        self._all_servers = _load_ips(ips_xml)
        self._sock: Optional[socket.socket] = None
        self._logged_in = False
        self._net_type = self.NET_TELECOM
        self._host: Optional[str] = None
        self._port: Optional[int] = None

        # Push frame callbacks
        self._on_quote_push: Optional[Callable[[DynamicQuote], None]] = None
        self._push_handlers: Dict[int, Callable] = {}

        # Connection state
        self._last_activity = 0.0
        self._heartbeat_interval = 30.0
        self._auto_reconnect = False

    # ── Configuration ──────────────────────────────────────────

    def set_network_type(self, net_type: int):
        self._net_type = net_type

    def set_heartbeat_interval(self, seconds: float):
        self._heartbeat_interval = seconds

    def set_auto_reconnect(self, enabled: bool):
        self._auto_reconnect = enabled

    def on_quote_push(self, callback: Callable[[DynamicQuote], None]):
        """Register callback for real-time quote pushes (frame 0x8000)."""
        self._on_quote_push = callback

    def on_push(self, frame_type: int, callback: Callable[[FrameHead, bytes], None]):
        """Register callback for a specific push frame type."""
        self._push_handlers[frame_type] = callback

    # ── Server info ────────────────────────────────────────────

    def list_servers(self, service_type: int = None) -> List[Dict]:
        servers = self._all_servers
        if service_type is not None:
            servers = {service_type: self._all_servers.get(service_type, [])}
        result = []
        for st, svrs in servers.items():
            for s in svrs:
                result.append({**s, 'serviceType': st})
        return result

    # ── Connection ─────────────────────────────────────────────

    def connect(self, host: str = None, port: int = None, timeout: float = 10.0) -> Tuple[str, int]:
        """Connect to a quote server. Auto-pick from ips.xml if host not specified."""
        if host is None:
            quote_servers = self._all_servers.get(self.SERVICE_QUOTE, [])
            if not quote_servers:
                raise RuntimeError("No quote servers found in ips.xml")

            matching = [s for s in quote_servers if s['netType'] == self._net_type]
            if not matching:
                matching = quote_servers

            picked = random.choice(matching)
            host = picked['name']
            port = picked['port']

        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.settimeout(timeout)
        self._sock.connect((host, port))
        self._host = host
        self._port = port
        self._logged_in = False
        self._last_activity = time.time()
        return host, port

    def login(self, username: str = "whmobile", password: str = "wh",
              timeout: float = 10.0) -> bool:
        if self._sock is None:
            raise RuntimeError("Not connected. Call connect() first.")

        login_bytes = build_login_frame(username, password)
        self._sock.sendall(login_bytes)
        self._sock.settimeout(timeout)

        header_buf = self._recv_exact(FRAM_HEAD_SIZE)
        frame_head = parse_frame_head(header_buf)
        body_len = frame_head.length
        body = self._recv_exact(body_len) if body_len > 0 else b''

        if frame_head.type == LOGIN_FRAME_TYPE_RES:
            self._logged_in = True
            self._last_activity = time.time()
            return True
        return False

    def disconnect(self):
        """Gracefully close connection."""
        if self._sock:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        self._logged_in = False

    close = disconnect

    @property
    def is_connected(self) -> bool:
        return self._sock is not None and self._logged_in

    @property
    def host(self) -> Optional[str]:
        return self._host

    @property
    def port(self) -> Optional[int]:
        return self._port

    # ── Symbol resolution ──────────────────────────────────────

    @staticmethod
    def resolve(code: str) -> Optional[Tuple[int, int, str]]:
        """Resolve a stock code or index name to (market_id, name_id, display_name).

        Accepts:
          - "000001"  (6-digit A-share code)
          - "600000"  (6-digit A-share code)
          - "300750"  (ChiNext)
          - "上证指数" (index name)
          - "上证50"   (index name)
        """
        from . import symbols
        return symbols.resolve(code)

    @staticmethod
    def search_symbols(name: str, limit: int = 20) -> List[Dict]:
        """Search stocks/indices by name fragment."""
        from . import symbols
        return symbols.search(name, limit)

    def _resolve_target(self, market_or_code, contract_or_name=None) -> Tuple[int, int, str]:
        """Resolve either (market_id, name_id) or (code_str, None) to (market_id, name_id, display_name)."""
        if isinstance(market_or_code, str):
            result = self.resolve(market_or_code)
            if not result:
                raise ValueError(f"Unknown symbol: {market_or_code}")
            return result
        if contract_or_name is not None:
            return int(market_or_code), int(contract_or_name), ""
        raise ValueError("Must provide either (code_str) or (market_id, name_id)")

    # ── K-line ─────────────────────────────────────────────────

    def get_kline(self, market_or_code, contract_or_name=None,
                  cycle: int = CYCLE_DAY, num: int = 500,
                  to_time: int = 0, from_time: int = 0,
                  timeout: float = 15.0) -> List[KLineBar]:
        """获取K线数据.

        Args:
            market_or_code: market_id (int) 或 "000001" 格式的A股代码
            contract_or_name: name_id (当 market_id 为 int 时), 或省略 (当传入代码字符串时)
            cycle: 周期, CYCLE_DAY=6, CYCLE_1HOUR=5 等
            num: K线根数
        """
        market_id, name_id, display_name = self._resolve_target(market_or_code, contract_or_name)
        self._check_connected()
        req_bytes = build_kline_request(
            market_id=market_id, contract_id=name_id,
            cycle=cycle, num=num, to_time=to_time, from_time=from_time,
            b_nature=0,
        )
        self._sock.sendall(req_bytes)
        self._last_activity = time.time()

        frame_head, body = self._recv_frame(
            KLING_FRAME_TYPE_REQ, KLING_FRAME_TYPE_RES, timeout)
        return parse_kline_response(frame_head, body)

    # ── TLine (分时线) ────────────────────────────────────────

    def get_tline(self, market_or_code, contract_or_name=None,
                  timeout: float = 15.0) -> List[TLineBar]:
        """获取今日分时线数据.

        Args:
            market_or_code: market_id (int) 或 "000001" 格式的A股代码
            contract_or_name: name_id (当 market_id 为 int 时), 或省略
        """
        market_id, name_id, display_name = self._resolve_target(market_or_code, contract_or_name)
        self._check_connected()
        req_bytes = build_tline_request(market_id, name_id)
        self._sock.sendall(req_bytes)
        self._last_activity = time.time()

        frame_head, body = self._recv_frame(
            TLINE_FRAME_TYPE_REQ, TLINE_FRAME_TYPE_RES, timeout)
        return parse_tline_response(frame_head, body)

    # ── Detailed Transactions (成交明细) ─────────────────────

    def get_detailed_transactions(self, market_or_code, contract_or_name=None,
                                  num: int = 200,
                                  timeout: float = 15.0) -> List[TickBar]:
        """获取逐笔成交明细.

        Args:
            market_or_code: market_id (int) 或 "000001" 格式的A股代码
            contract_or_name: name_id (当 market_id 为 int 时), 或省略
            num: 请求条数
        """
        market_id, name_id, display_name = self._resolve_target(market_or_code, contract_or_name)
        self._check_connected()
        req_bytes = build_detailed_transaction_request(market_id, name_id, num)
        self._sock.sendall(req_bytes)
        self._last_activity = time.time()

        frame_head, body = self._recv_frame(
            DETAILED_TRANSACTION_FRAME_TYPE_REQ,
            DETAILED_TRANSACTION_FRAME_TYPE_RES, timeout)
        return parse_detailed_transaction_response(frame_head, body)

    # ── Contract List (合约列表) ─────────────────────────────

    def get_contracts(self, page_id: int = 0,
                      timeout: float = 15.0) -> List[ContractInfo]:
        """获取合约列表(码表). page_id: 0=自选页面."""
        self._check_connected()
        req_bytes = build_contract_request(page_id)
        self._sock.sendall(req_bytes)
        self._last_activity = time.time()

        frame_head, body = self._recv_frame(
            CONTRACT_FRAME_TYPE_REQ, CONTRACT_FRAME_TYPE_RES, timeout)
        return parse_contract_response(frame_head, body)

    # ── Market Status (市场状态) ─────────────────────────────

    def get_market_status(self, timeout: float = 10.0) -> List[MarketStatus]:
        """获取市场开闭盘状态."""
        self._check_connected()
        req_bytes = build_market_status_request()
        self._sock.sendall(req_bytes)
        self._last_activity = time.time()

        frame_head, body = self._recv_frame(
            MARKET_STATUS_FRAME_TYPE_REQ, MARKET_STATUS_FRAME_TYPE_RES, timeout)
        return parse_market_status_response(frame_head, body)

    # ── Push / Long connection ─────────────────────────────────

    def start_push_listener(self, timeout: float = 1.0):
        """开始监听推送帧。需循环调用或在独立线程中运行。

        Example:
            client.on_quote_push(lambda q: print(q.to_dict()))
            while True:
                client.start_push_listener(timeout=5.0)
        """
        self._check_connected()
        self._sock.settimeout(timeout)
        try:
            while True:
                frame_head, body = self._recv_raw_frame(timeout)
                self._last_activity = time.time()
                self._handle_push(frame_head, body)
        except (socket.timeout, TimeoutError):
            pass

    def recv_any_frame(self, timeout: float = 5.0) -> Tuple[FrameHead, bytes]:
        """接收任意帧(阻塞), 自动处理推送帧回调。返回第一个非推送帧."""
        self._check_connected()
        while True:
            frame_head, body = self._recv_raw_frame(timeout)
            self._last_activity = time.time()

            if is_push_frame(frame_head.type):
                self._handle_push(frame_head, body)
                continue
            return frame_head, body

    # ── Keep-alive ─────────────────────────────────────────────

    def heartbeat(self, timeout: float = 5.0) -> bool:
        """Send a light keep-alive by requesting market status. Returns True if alive."""
        try:
            self.get_market_status(timeout=timeout)
            return True
        except Exception:
            return False

    def maintain(self, max_idle: float = 60.0):
        """Check if connection is alive, re-send heartbeat if idle too long."""
        if time.time() - self._last_activity > self._heartbeat_interval:
            try:
                self.heartbeat(timeout=3.0)
            except Exception:
                if self._auto_reconnect:
                    self._reconnect()
                else:
                    raise

    # ── Internal ───────────────────────────────────────────────

    def _check_connected(self):
        if self._sock is None:
            raise RuntimeError("Not connected. Call connect() first.")
        if not self._logged_in:
            raise RuntimeError("Not logged in. Call login() first.")

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Connection closed by server")
            buf.extend(chunk)
        return bytes(buf)

    def _recv_raw_frame(self, timeout: float = 5.0) -> Tuple[FrameHead, bytes]:
        """Read frame header + body from socket."""
        self._sock.settimeout(timeout)
        header_buf = self._recv_exact(FRAM_HEAD_SIZE)
        frame_head = parse_frame_head(header_buf)
        body_len = frame_head.length
        body = self._recv_exact(body_len) if body_len > 0 else b''
        return frame_head, body

    def _recv_frame(self, req_type: int, res_type: int,
                    timeout: float = 15.0) -> Tuple[FrameHead, bytes]:
        """Send request and wait for matching response, skipping push frames."""
        max_skip = 20
        for _ in range(max_skip):
            frame_head, body = self._recv_raw_frame(timeout)
            if frame_head.type == res_type:
                return frame_head, body

            # Handle push frames via callback
            if is_push_frame(frame_head.type):
                self._handle_push(frame_head, body)
                continue

            # Unknown frame, skip
            continue

        raise RuntimeError(
            f"Response not received after {max_skip} frames. "
            f"Expected 0x{res_type:04X}, last type: 0x{frame_head.type:04X}"
        )

    def _handle_push(self, frame_head: FrameHead, body: bytes):
        """Dispatch push frame to registered callbacks."""
        if frame_head.type == DYNAMIC_PUSH_FRAME_TYPE and self._on_quote_push:
            try:
                quote = parse_dynamic_push(frame_head, body)
                self._on_quote_push(quote)
            except Exception:
                pass

        handler = self._push_handlers.get(frame_head.type)
        if handler:
            try:
                handler(frame_head, body)
            except Exception:
                pass

    def _reconnect(self):
        """Attempt auto-reconnect."""
        if self._host is None or self._port is None:
            raise RuntimeError("No previous host info for reconnection")
        try:
            self.disconnect()
        except Exception:
            pass
        self.connect(host=self._host, port=self._port)
        self.login()

    # ── Context manager ────────────────────────────────────────

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.disconnect()

    def __del__(self):
        self.disconnect()


# ═══════════════════════════════════════════════════════════════
# Convenience functions
# ═══════════════════════════════════════════════════════════════

def fetch_kline(market_id: int, contract_id: int,
                cycle: int = CYCLE_DAY, num: int = 500,
                net_type: int = WenhuaClient.NET_TELECOM,
                username: str = "whmobile", password: str = "wh",
                ips_xml: str = None) -> List[KLineBar]:
    """One-shot: connect, login, fetch K-line, disconnect."""
    client = WenhuaClient(ips_xml=ips_xml)
    client.set_network_type(net_type)
    try:
        client.connect()
        if not client.login(username=username, password=password):
            raise RuntimeError("Login failed")
        return client.get_kline(market_id, contract_id, cycle=cycle, num=num)
    finally:
        client.disconnect()
