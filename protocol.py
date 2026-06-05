"""
wenhua.protocol - 文华财经二进制协议编解码

Wire format: all multi-byte integers are LITTLE-ENDIAN.
Strings are GBK-encoded, null-padded to fixed length.
"""
import struct
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

# ═══════════════════════════════════════════════════════════════
# Frame Constants
# ═══════════════════════════════════════════════════════════════
FRAM_HEAD_FLAG = 0x6C3A
FRAM_HEAD_SIZE = 8
SUB_FRAM_HEAD_SIZE = 8
EXTRA_SUB_FRAM_HEAD_SIZE = 32

FRAM_HEAD_CRY_NONE = 0
FRAM_HEAD_CRY_LZO = 1

# ═══════════════════════════════════════════════════════════════
# Frame Types (request → response mapping rule: +0x4000)
# ═══════════════════════════════════════════════════════════════
LOGIN_FRAME_TYPE_REQ = 0x3018
LOGIN_FRAME_TYPE_RES = 0x7018

KLING_FRAME_TYPE_REQ = 0x029D
KLING_FRAME_TYPE_RES = 0x429D

TLINE_FRAME_TYPE_REQ = 0x3003
TLINE_FRAME_TYPE_RES = 0x7003

TLINE_TICK_FRAME_TYPE_REQ = 0x3017
TLINE_TICK_FRAME_TYPE_RES = 0x7017

DETAILED_TRANSACTION_FRAME_TYPE_REQ = 0x301B
DETAILED_TRANSACTION_FRAME_TYPE_RES = 0x701B

CONTRACT_FRAME_TYPE_REQ = 0x3005
CONTRACT_FRAME_TYPE_RES = 0x7005

MARKET_FRAME_TYPE_REQ = 0x3005
MARKET_FRAME_TYPE_RES = 0x7005

MARKET_STATUS_FRAME_TYPE_REQ = 0x0245
MARKET_STATUS_FRAME_TYPE_RES = 0x4245

MARKET_STATUS_PUSH_FRAME_TYPE = 0x8221

DYNAMIC_PUSH_FRAME_TYPE = 0x8000

QUOTE_SUBSCRIBE_COMM_FRAME_TYPE_REQ = 0x3002
QUOTE_SUBSCRIBE_COMM_FRAME_TYPE_RES = 0x7002

STOCK_RANKING_FRAME_TYPE_REQ = 0x0203
STOCK_RANKING_FRAME_TYPE_RES = 0x4203

STOCK_XR_FRAME_TYPE_REQ = 0x02BB
STOCK_XR_FRAME_TYPE_RES = 0x42BB

# ═══════════════════════════════════════════════════════════════
# Known push/data frame types (to skip or handle)
# ═══════════════════════════════════════════════════════════════
PUSH_FRAME_TYPES = {
    0x8000: "动态推送",
    0x8221: "市场状态推送",
    0x8005: "通知推送",
    0x8007: "期权踢出",
    0x8258: "期权到期",
    0x9002: "服务器地址",
    0x9003: "备用服务器",
    0x8289: "导读推送",
    0x828C: "期权链推送",
    0x828F: "智能投顾推送",
}

# ═══════════════════════════════════════════════════════════════
# Sizes
# ═══════════════════════════════════════════════════════════════
KLING_BEAN_SIZE = 36
KLING_DAY_BEAN_SIZE = 37
KLING_BEAN_LENGTEH = 32
KLING_BAK_LENGTEH = 10
KLING_SIZE = 72
LOGIN_SIZE = 318

TLINE_BEAN_BINARY_SIZE = 21  # time(4)+price(4)+avPrice(4)+opi(4)+volume(4)+activity(1)

DETAILED_TRANSACTION_BEAN_SIZE = 17  # time(4)+price(4)+volume(4)+opi(4)+act(1)
DETAILED_TRANSACTION_ONLY_FRAME_SIZE = 32  # echoed request body to skip in response

CONTRACT_BEAN_BINARY_SIZE = 100  # approximate, actual depends on string fields
MARKET_STATUS_RESP_HEADER_SIZE = 8  # serialNumber(4)+num(4)

# ═══════════════════════════════════════════════════════════════
# Login field lengths
# ═══════════════════════════════════════════════════════════════
LOGIN_USER_NAME_LEN = 32
LOGIN_PASSWORD_LEN = 32
LOGIN_VERSION_LEN = 20
LOGIN_UUID_LEN = 37
LOGIN_MAC_LEN = 16
LOGIN_IMEI_LEN = 20
LOGIN_BAK_REQ_LEN = 3
LOGINEX_SZSDK_LEN = 64
LOGINEX_ANDROIDID_LEN = 20
LOGINEX_BAK_LEN = 42

# ═══════════════════════════════════════════════════════════════
# Apply Types
# ═══════════════════════════════════════════════════════════════
APPLY_BY_COUNT = 3

# ═══════════════════════════════════════════════════════════════
# Cycle Types
# ═══════════════════════════════════════════════════════════════
CYCLE_1MIN = 1
CYCLE_3MIN = 14
CYCLE_5MIN = 2
CYCLE_10MIN = 15
CYCLE_15MIN = 3
CYCLE_30MIN = 4
CYCLE_1HOUR = 5
CYCLE_2HOUR = 17
CYCLE_3HOUR = 13
CYCLE_4HOUR = 18
CYCLE_4HOUR_NEW = 56
CYCLE_8HOUR = 16
CYCLE_DAY = 6
CYCLE_WEEK = 7
CYCLE_MONTH = 8
CYCLE_QUARTER = 9
CYCLE_YEAR = 10

CYCLE_NAMES = {
    1: "1min", 14: "3min", 2: "5min", 15: "10min", 3: "15min", 4: "30min",
    5: "1hour", 17: "2hour", 13: "3hour", 18: "4hour", 56: "4hour_new", 16: "8hour",
    6: "day", 7: "week", 8: "month", 9: "quarter", 10: "year",
}

# ═══════════════════════════════════════════════════════════════
# Market IDs (from Android Constants)
# ═══════════════════════════════════════════════════════════════
MARKET_IDS = {
    0: "上海期货",
    1: "大连期货",
    2: "郑州期货",
    3: "中金所",
    4: "上海能源",
    5: "广州期货",
    20: "上海股票",
    21: "深圳股票",
    22: "北京股票",
    23: "香港股票",
    24: "美股",
    47: "上海期货(备用)",
    48: "大连期货(备用)",
}

# ═══════════════════════════════════════════════════════════════
# Helper functions
# ═══════════════════════════════════════════════════════════════

def _pad_bytes(data: bytes, length: int) -> bytes:
    if len(data) >= length:
        return data[:length]
    return data + b'\x00' * (length - len(data))


def _encode_gbk(s: str, length: int) -> bytes:
    try:
        b = s.encode('gbk')
    except (UnicodeEncodeError, UnicodeDecodeError):
        b = s.encode('utf-8', errors='replace')
    return _pad_bytes(b, length)


def _decode_gbk(data: bytes) -> str:
    try:
        return data.split(b'\x00')[0].decode('gbk')
    except (UnicodeDecodeError, UnicodeEncodeError):
        return data.split(b'\x00')[0].decode('utf-8', errors='replace')


def _read_le_byte(data: bytes, offset: int) -> int:
    return data[offset]


def _read_le_short(data: bytes, offset: int) -> int:
    return struct.unpack_from('<H', data, offset)[0]


def _read_le_int(data: bytes, offset: int) -> int:
    return struct.unpack_from('<i', data, offset)[0]


def _read_le_uint(data: bytes, offset: int) -> int:
    return struct.unpack_from('<I', data, offset)[0]


def _read_le_float(data: bytes, offset: int) -> float:
    v = struct.unpack_from('<f', data, offset)[0]
    return 0.0 if abs(v) < 1e-15 else v


def _read_le_string(data: bytes, offset: int, length: int) -> str:
    return _decode_gbk(data[offset:offset + length])


# ═══════════════════════════════════════════════════════════════
# Frame headers
# ═══════════════════════════════════════════════════════════════

class FrameHead:
    """8-byte frame header."""
    __slots__ = ('flag', 'type', 'cry', 'importance', 'length')

    def __init__(self, type: int = 0, length: int = 0, importance: int = 0xBF, cry: int = 0):
        self.flag = FRAM_HEAD_FLAG
        self.type = type
        self.cry = cry
        self.importance = importance
        self.length = length

    def pack(self) -> bytes:
        return struct.pack('<HHBBH', self.flag, self.type, self.cry, self.importance, self.length)

    @classmethod
    def unpack(cls, data: bytes) -> 'FrameHead':
        flag, ftype, cry, importance, length = struct.unpack('<HHBBH', data[:8])
        fh = cls()
        fh.flag = flag
        fh.type = ftype
        fh.cry = cry
        fh.importance = importance
        fh.length = length
        return fh


class SubFrameHead:
    """8-byte sub-frame header."""
    def __init__(self, applywater: int = 0, subtype: int = 0,
                 totalframenum: int = 1, indexframenum: int = 1):
        self.applywater = applywater
        self.subtype = subtype
        self.totalframenum = totalframenum
        self.indexframenum = indexframenum

    def pack(self) -> bytes:
        return struct.pack('<HHHH', self.applywater, self.subtype,
                           self.totalframenum, self.indexframenum)

    @classmethod
    def unpack(cls, data: bytes) -> 'SubFrameHead':
        applywater, subtype, totalframenum, indexframenum = struct.unpack('<HHHH', data[:8])
        return cls(applywater, subtype, totalframenum, indexframenum)


class ExtraSubFrameHead:
    """32-byte extended sub-frame header for K-line requests."""
    def __init__(self, applywater: int = 0, subtype: int = 0, cry: int = 0,
                 totalframenum: int = 1, indexframenum: int = 1,
                 body_len: int = 0):
        self.applywater = applywater
        self.subtype = subtype
        self.cry = cry
        self.totalframenum = totalframenum
        self.indexframenum = indexframenum
        self.islonglen = 0
        self.body_len = body_len
        self.bak = b'\x00' * 17

    def pack(self) -> bytes:
        return struct.pack('<HHHHHB', self.applywater, self.subtype, self.cry,
                           self.totalframenum, self.indexframenum, self.islonglen) \
               + struct.pack('<I', self.body_len) + self.bak


# ═══════════════════════════════════════════════════════════════
# Data classes
# ═══════════════════════════════════════════════════════════════

@dataclass
class KLineBar:
    time: int
    open: float
    close: float
    high: float
    low: float
    volume: float
    opi: float
    av_price: float
    scale: float
    by_have_news: int = 0

    def to_dict(self) -> dict:
        return {
            'time': self.time, 'open': self.open, 'high': self.high,
            'low': self.low, 'close': self.close, 'volume': self.volume,
            'opi': self.opi, 'av_price': self.av_price,
            'scale': self.scale, 'by_have_news': self.by_have_news,
        }


@dataclass
class TLineBar:
    time: int
    price: float
    av_price: float
    opi: float
    volume: float
    activity: int  # 0=buy, 1=sell, 2=both
    spec_av_price: float = 0.0
    time_real: int = 0
    high: float = 0.0
    low: float = 0.0

    def to_dict(self) -> dict:
        return {
            'time': self.time, 'price': self.price, 'av_price': self.av_price,
            'opi': self.opi, 'volume': self.volume, 'activity': self.activity,
        }


@dataclass
class TickBar:
    time: int
    price: float
    volume: float
    opi: float
    act: int  # 0=buy, 1=sell, 2=both

    def to_dict(self) -> dict:
        return {
            'time': self.time, 'price': self.price, 'volume': self.volume,
            'opi': self.opi, 'act': self.act,
        }


@dataclass
class ContractInfo:
    market_id: int
    name_id: int
    e_name: str      # English code
    c_name: str      # Chinese name
    ex_name: str     # Extended name
    decimal: int     # decimal places
    i_type: int      # contract type
    f_code: float = 0.0
    cp_flag: int = 0
    spreads_type: int = 0

    def to_dict(self) -> dict:
        return {
            'market_id': self.market_id, 'name_id': self.name_id,
            'code': self.e_name, 'name': self.c_name.removesuffix('&#x00;'),
            'decimal': self.decimal, 'type': self.i_type,
        }


@dataclass
class MarketStatus:
    market_id: int
    name_id: int
    status: int  # 0=closed, 1=open
    enter_time: int
    bak: bytes = field(default_factory=lambda: b'\x00' * 10)

    def to_dict(self) -> dict:
        return {
            'market_id': self.market_id, 'name_id': self.name_id,
            'status': 'open' if self.status else 'closed',
            'enter_time': self.enter_time,
        }


@dataclass
class DynamicQuote:
    market_id: int
    name_id: int
    time: int
    fields: List[Tuple[int, float]] = field(default_factory=list)
    # Common field IDs: 1=lastPrice, 2=open, 3=high, 4=low, 5=close,
    #   6=volume, 7=opi, 8=bid, 9=ask, 10=settlement, ...

    def to_dict(self) -> dict:
        result = {'market_id': self.market_id, 'name_id': self.name_id, 'time': self.time}
        for fid, val in self.fields:
            result[f'f{fid}'] = val
        return result

    def get_field(self, field_id: int) -> Optional[float]:
        for fid, val in self.fields:
            if fid == field_id:
                return val
        return None


@dataclass
class StockRankItem:
    market_id: int
    name_id: int
    e_name: str
    c_name: str
    rank_fields: List[float] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            'market_id': self.market_id, 'name_id': self.name_id,
            'code': self.e_name, 'name': self.c_name.removesuffix('&#x00;'),
            'fields': self.rank_fields,
        }


# ═══════════════════════════════════════════════════════════════
# Login frame
# ═══════════════════════════════════════════════════════════════

def _make_applywater() -> int:
    return int(time.time() * 1000) & 0xFFFF


def build_login_frame(username: str, password: str) -> bytes:
    applywater = _make_applywater()
    total_length = LOGIN_SIZE - FRAM_HEAD_SIZE
    frame_head = FrameHead(type=LOGIN_FRAME_TYPE_REQ, length=total_length)
    sub_frame = SubFrameHead(applywater=applywater, subtype=1)

    buf = bytearray()
    buf.extend(frame_head.pack())
    buf.extend(sub_frame.pack())
    buf.extend(_encode_gbk(username, LOGIN_USER_NAME_LEN))
    buf.extend(_encode_gbk(password, LOGIN_PASSWORD_LEN))
    buf.extend(_encode_gbk("9.9.9", LOGIN_VERSION_LEN))
    buf.extend(struct.pack('<I', 1))  # osType (1=android)
    buf.extend(struct.pack('<I', 101))  # userType
    buf.extend(_encode_gbk("python-client", LOGIN_UUID_LEN))
    buf.extend(struct.pack('<H', 0))  # customType
    buf.extend(b'\x00')  # byReLogin
    buf.extend(_encode_gbk("", LOGIN_MAC_LEN))
    buf.extend(_encode_gbk("", LOGIN_IMEI_LEN))
    buf.extend(b'\x01')  # newServerList
    buf.extend(b'\x02')  # bBestServer
    buf.extend(b'\x00')  # channelNo
    buf.extend(b'\x00' * LOGIN_BAK_REQ_LEN)
    buf.extend(_encode_gbk("", LOGINEX_SZSDK_LEN))
    buf.extend(_encode_gbk("", LOGINEX_ANDROIDID_LEN))
    buf.extend(struct.pack('<H', 0))  # apiLevel
    buf.extend(b'\x00' * LOGINEX_BAK_LEN)
    return bytes(buf)


# ═══════════════════════════════════════════════════════════════
# K-line
# ═══════════════════════════════════════════════════════════════

def build_kline_request(market_id: int, contract_id: int, cycle: int,
                        num: int = 500, to_time: int = 0,
                        from_time: int = 0, b_nature: int = 0) -> bytes:
    applywater = _make_applywater()
    dw_identifier = int(time.time() * 1000) & 0xFFFFFFFF

    body_len = KLING_BEAN_LENGTEH
    total_length = EXTRA_SUB_FRAM_HEAD_SIZE + body_len

    frame_head = FrameHead(type=KLING_FRAME_TYPE_REQ, length=total_length)
    extra_sub = ExtraSubFrameHead(applywater=applywater, subtype=0, cry=0, body_len=body_len)

    buf = bytearray()
    buf.extend(frame_head.pack())
    buf.extend(extra_sub.pack())
    buf.extend(struct.pack('<I', dw_identifier))
    buf.extend(struct.pack('<B', market_id))
    buf.extend(struct.pack('<H', contract_id))
    buf.extend(struct.pack('<B', cycle))
    buf.extend(struct.pack('<i', from_time))
    buf.extend(struct.pack('<i', to_time))
    buf.extend(struct.pack('<i', num))
    buf.extend(struct.pack('<B', b_nature))
    buf.extend(struct.pack('<B', APPLY_BY_COUNT))
    buf.extend(b'\x00' * KLING_BAK_LENGTEH)
    return bytes(buf)


def parse_kline_response(frame_head: FrameHead, data: bytes) -> List[KLineBar]:
    offset = EXTRA_SUB_FRAM_HEAD_SIZE
    _dw_identifier = _read_le_int(data, offset); offset += 4
    _market_id = _read_le_byte(data, offset); offset += 1
    _name_id = _read_le_short(data, offset); offset += 2
    resp_type = _read_le_byte(data, offset); offset += 1
    offset += 4; offset += 4; offset += 4  # skip from, to, num
    offset += 1; offset += 1  # skip b_nature, apply_type
    offset += KLING_BAK_LENGTEH

    bar_size = KLING_DAY_BEAN_SIZE if resp_type >= CYCLE_DAY else KLING_BEAN_SIZE
    body_length = frame_head.length - EXTRA_SUB_FRAM_HEAD_SIZE - KLING_BEAN_LENGTEH
    bar_count = body_length // bar_size

    bars = []
    for _ in range(bar_count):
        t = _read_le_int(data, offset); offset += 4
        o = _read_le_float(data, offset); offset += 4
        c = _read_le_float(data, offset); offset += 4
        h = _read_le_float(data, offset); offset += 4
        l = _read_le_float(data, offset); offset += 4
        v = _read_le_float(data, offset); offset += 4
        oi = _read_le_float(data, offset); offset += 4
        av = _read_le_float(data, offset); offset += 4
        sc = _read_le_float(data, offset); offset += 4
        news = 0
        if bar_size == KLING_DAY_BEAN_SIZE:
            news = _read_le_byte(data, offset); offset += 1
        bars.append(KLineBar(time=t, open=o, close=c, high=h, low=l,
                             volume=v, opi=oi, av_price=av, scale=sc,
                             by_have_news=news))
    return bars


# ═══════════════════════════════════════════════════════════════
# TLine (Time-sharing / intraday)
# ═══════════════════════════════════════════════════════════════

def build_tline_request(market_id: int, contract_id: int) -> bytes:
    applywater = _make_applywater()
    total_length = 13  # 8(subFrameHead) + 1(marketId) + 4(nameId)
    frame_head = FrameHead(type=TLINE_FRAME_TYPE_REQ, length=total_length)
    sub_frame = SubFrameHead(applywater=applywater, subtype=0)

    buf = bytearray()
    buf.extend(frame_head.pack())
    buf.extend(sub_frame.pack())
    buf.extend(struct.pack('<B', market_id))
    buf.extend(struct.pack('<i', contract_id))
    return bytes(buf)


def parse_tline_response(frame_head: FrameHead, data: bytes) -> List[TLineBar]:
    """Parse TLine response. Body = SubFrameHead(8) + [TLineBean*N].
    Each TLineBean: time(4)+price(4)+avPrice(4)+opi(4)+volume(4)+activity(1) = 21 bytes.
    """
    offset = SUB_FRAM_HEAD_SIZE
    remaining = frame_head.length - SUB_FRAM_HEAD_SIZE
    count = remaining // TLINE_BEAN_BINARY_SIZE

    bars = []
    for _ in range(count):
        t = _read_le_int(data, offset); offset += 4
        price = _read_le_float(data, offset); offset += 4
        av = _read_le_float(data, offset); offset += 4
        opi = _read_le_float(data, offset); offset += 4
        vol = _read_le_float(data, offset); offset += 4
        act = _read_le_byte(data, offset); offset += 1
        bars.append(TLineBar(time=t, price=price, av_price=av, opi=opi,
                             volume=vol, activity=act))
    return bars


# ═══════════════════════════════════════════════════════════════
# Detailed Transactions (Tick data)
# ═══════════════════════════════════════════════════════════════

def build_detailed_transaction_request(market_id: int, contract_id: int,
                                       num: int = 200) -> bytes:
    applywater = _make_applywater()
    body_len = 32  # Constants.DETAILED_TRANSACTION.ONLY_FRAME_SIZE
    total_length = SUB_FRAM_HEAD_SIZE + body_len  # 40
    frame_head = FrameHead(type=DETAILED_TRANSACTION_FRAME_TYPE_REQ, length=total_length)
    sub_frame = SubFrameHead(applywater=applywater, subtype=0)

    buf = bytearray()
    buf.extend(frame_head.pack())
    buf.extend(sub_frame.pack())
    buf.extend(struct.pack('<B', market_id))
    buf.extend(struct.pack('<i', contract_id))
    buf.extend(struct.pack('<i', num))
    buf.extend(b'\x00')  # bak
    buf.extend(b'\x00' * 22)  # padding to reach 32 bytes total body
    return bytes(buf)


def parse_detailed_transaction_response(frame_head: FrameHead, data: bytes) -> List[TickBar]:
    """Parse detailed transaction response.
    Body = SubFrameHead(8) + echoed_request(ONLY_FRAME_SIZE=32) + [TickBar*N].
    """
    offset = SUB_FRAM_HEAD_SIZE
    offset += DETAILED_TRANSACTION_ONLY_FRAME_SIZE  # skip echoed request body

    remaining = frame_head.length - SUB_FRAM_HEAD_SIZE - DETAILED_TRANSACTION_ONLY_FRAME_SIZE
    count = remaining // DETAILED_TRANSACTION_BEAN_SIZE

    bars = []
    for _ in range(count):
        t = _read_le_int(data, offset); offset += 4
        price = _read_le_float(data, offset); offset += 4
        vol = _read_le_float(data, offset); offset += 4
        opi = _read_le_float(data, offset); offset += 4
        act = _read_le_byte(data, offset); offset += 1
        bars.append(TickBar(time=t, price=price, volume=vol, opi=opi, act=act))
    return bars


# ═══════════════════════════════════════════════════════════════
# Contract List (码表)
# ═══════════════════════════════════════════════════════════════

def build_contract_request(page_id: int = 0) -> bytes:
    applywater = _make_applywater()
    total_length = 9  # SubFrameHead(8) + pageId(1)
    frame_head = FrameHead(type=CONTRACT_FRAME_TYPE_REQ, length=total_length, cry=FRAM_HEAD_CRY_LZO)
    sub_frame = SubFrameHead(applywater=applywater, subtype=6)  # CONTRACT_SUB_FRAME_EX_TYPE = 6

    buf = bytearray()
    buf.extend(frame_head.pack())
    buf.extend(sub_frame.pack())
    buf.extend(struct.pack('<B', page_id))
    return bytes(buf)


def parse_contract_response(frame_head: FrameHead, data: bytes) -> List[ContractInfo]:
    offset = SUB_FRAM_HEAD_SIZE
    _page_id = _read_le_byte(data, offset); offset += 1

    remaining = frame_head.length - SUB_FRAM_HEAD_SIZE - 1
    contracts = []
    pos = offset
    while pos < offset + remaining:
        if pos + 8 > len(data):
            break
        market_id = _read_le_int(data, pos); pos += 4
        name_id = _read_le_int(data, pos); pos += 4

        e_name = _read_le_string(data, pos, 16); pos += 16
        c_name = _read_le_string(data, pos, 32); pos += 32
        ex_name = _read_le_string(data, pos, 32); pos += 32

        decimal = _read_le_int(data, pos); pos += 4
        i_type = _read_le_int(data, pos); pos += 4
        f_code = _read_le_float(data, pos); pos += 4
        cp_flag = _read_le_int(data, pos); pos += 4
        spreads_type = _read_le_int(data, pos); pos += 4

        contracts.append(ContractInfo(
            market_id=market_id, name_id=name_id,
            e_name=e_name, c_name=c_name, ex_name=ex_name,
            decimal=decimal, i_type=i_type,
            f_code=f_code, cp_flag=cp_flag, spreads_type=spreads_type,
        ))
    return contracts


# ═══════════════════════════════════════════════════════════════
# Market Status
# ═══════════════════════════════════════════════════════════════

def build_market_status_request() -> bytes:
    applywater = _make_applywater()
    total_length = 8  # just subFrameHead
    frame_head = FrameHead(type=MARKET_STATUS_FRAME_TYPE_REQ, length=total_length)
    sub_frame = SubFrameHead(applywater=applywater, subtype=0)

    buf = bytearray()
    buf.extend(frame_head.pack())
    buf.extend(sub_frame.pack())
    return bytes(buf)


def parse_market_status_response(frame_head: FrameHead, data: bytes) -> List[MarketStatus]:
    """Parse market status response. data includes SubFrameHead(8)."""
    offset = SUB_FRAM_HEAD_SIZE
    serial_number = _read_le_int(data, offset); offset += 4
    num = _read_le_int(data, offset); offset += 4

    statuses = []
    # Each status bean: marketId(1) + nameId(4) + status(1) + enterTime(9 bytes string) + bak(10)
    STATUS_BEAN_SIZE = 25
    for _ in range(num):
        if offset + STATUS_BEAN_SIZE > len(data):
            break
        market_id = _read_le_byte(data, offset); offset += 1
        name_id = _read_le_int(data, offset); offset += 4
        status = _read_le_byte(data, offset); offset += 1
        _enter_time_str = _read_le_string(data, offset, 9); offset += 9
        offset += 10  # bak
        statuses.append(MarketStatus(market_id=market_id, name_id=name_id, status=status, enter_time=0))
    return statuses


# ═══════════════════════════════════════════════════════════════
# Dynamic Push
# ═══════════════════════════════════════════════════════════════

def parse_dynamic_push(frame_head: FrameHead, data: bytes) -> DynamicQuote:
    """Parse dynamic push frame (0x8000)."""
    offset = 0
    sub_frame_type = _read_le_int(data, offset); offset += 4
    market_id = _read_le_int(data, offset); offset += 4
    name_id = _read_le_int(data, offset); offset += 4

    # Mini fields: each is fieldId(4) + value(4) = 8 bytes
    mini_field_size = 8
    remaining = frame_head.length - 12
    mini_count = remaining // mini_field_size

    fields = []
    for _ in range(mini_count):
        fid = _read_le_int(data, offset); offset += 4
        val = _read_le_float(data, offset); offset += 4
        fields.append((fid, val))

    timestamp = 0
    if offset + 4 <= len(data):
        timestamp = _read_le_int(data, offset)

    return DynamicQuote(market_id=market_id, name_id=name_id, time=timestamp, fields=fields)


# ═══════════════════════════════════════════════════════════════
# Quote Subscription
# ═══════════════════════════════════════════════════════════════

def build_quote_subscribe_request(market_ids: List[int], name_ids: List[int]) -> bytes:
    """Build quote subscription frame. Each contract: marketId(1) + nameId(4) = 5 bytes."""
    applywater = _make_applywater()
    body_len = len(market_ids) * 5
    total_length = SUB_FRAM_HEAD_SIZE + body_len
    frame_head = FrameHead(type=QUOTE_SUBSCRIBE_COMM_FRAME_TYPE_REQ, length=total_length)
    sub_frame = SubFrameHead(applywater=applywater, subtype=0)

    buf = bytearray()
    buf.extend(frame_head.pack())
    buf.extend(sub_frame.pack())
    for mid, nid in zip(market_ids, name_ids):
        buf.extend(struct.pack('<B', mid))
        buf.extend(struct.pack('<i', nid))
    return bytes(buf)


# ═══════════════════════════════════════════════════════════════
# Frame parser (header only)
# ═══════════════════════════════════════════════════════════════

def parse_frame_head(data: bytes) -> FrameHead:
    return FrameHead.unpack(data[:FRAM_HEAD_SIZE])


# ═══════════════════════════════════════════════════════════════
# Frame type classification
# ═══════════════════════════════════════════════════════════════

RESPONSE_PAIRS = {
    KLING_FRAME_TYPE_REQ: KLING_FRAME_TYPE_RES,
    TLINE_FRAME_TYPE_REQ: TLINE_FRAME_TYPE_RES,
    DETAILED_TRANSACTION_FRAME_TYPE_REQ: DETAILED_TRANSACTION_FRAME_TYPE_RES,
    CONTRACT_FRAME_TYPE_REQ: CONTRACT_FRAME_TYPE_RES,
    MARKET_STATUS_FRAME_TYPE_REQ: MARKET_STATUS_FRAME_TYPE_RES,
}

def is_push_frame(frame_type: int) -> bool:
    return frame_type in PUSH_FRAME_TYPES

def is_response_for(request_type: int, response_type: int) -> bool:
    expected = RESPONSE_PAIRS.get(request_type)
    return expected is not None and expected == response_type
