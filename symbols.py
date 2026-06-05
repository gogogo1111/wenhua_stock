"""
wenhua.symbols - 证券代码到 market_id/name_id 的查表转换

数据来源：文华 Android APK 内置的 MobileCode.db 码表
"""

import json
import os
from typing import Optional, Dict, Tuple, List

_symbols_loaded = False
_stock_map: Dict[str, Dict] = {}
_index_map: Dict[str, Dict] = {}
_name_index: Dict[str, Tuple[int, int]] = {}  # name -> (market_id, name_id)

# ── Market ID definitions ─────────────────────────────────────

MARKET_SHANGHAI = 0   # 上海证券交易所
MARKET_SHENZHEN = 1   # 深圳证券交易所
MARKET_BEIJING = 24   # 北京证券交易所
MARKET_HK = 23        # 香港
MARKET_US = 58        # 美股

# ── Loading ───────────────────────────────────────────────────

def _ensure_loaded():
    global _symbols_loaded, _stock_map, _index_map, _name_index
    if _symbols_loaded:
        return

    base = os.path.dirname(os.path.abspath(__file__))

    stock_path = os.path.join(base, 'stock_codes.json')
    if os.path.exists(stock_path):
        with open(stock_path, 'r', encoding='utf-8') as f:
            _stock_map = json.load(f)

    index_path = os.path.join(base, 'stock_indices.json')
    if os.path.exists(index_path):
        with open(index_path, 'r', encoding='utf-8') as f:
            _index_map = json.load(f)

    for code, info in _stock_map.items():
        _name_index[info['name']] = (info['market_id'], info['name_id'])
    for _, info in _index_map.items():
        _name_index[info['name']] = (info['market_id'], info['name_id'])

    _symbols_loaded = True


# ── Lookup functions ──────────────────────────────────────────

def lookup_stock(code: str) -> Optional[Tuple[int, int, str]]:
    """Look up a 6-digit A-share stock code. Returns (market_id, name_id, name) or None."""
    _ensure_loaded()
    code = code.strip().zfill(6)
    s = _stock_map.get(code)
    if s:
        return s['market_id'], s['name_id'], s['name']
    return None


def lookup_index(name: str) -> Optional[Tuple[int, int, str]]:
    """Look up an index by name (e.g. '上证指数', '上证50')."""
    _ensure_loaded()
    s = _index_map.get(name)
    if s:
        return s['market_id'], s['name_id'], s['name']
    return None


def lookup_by_name(name: str) -> Optional[Tuple[int, int, str]]:
    """Fuzzy lookup by stock or index name."""
    _ensure_loaded()
    key = _name_index.get(name)
    if key:
        return key[0], key[1], name
    return None


def resolve(code_or_name: str) -> Optional[Tuple[int, int, str]]:
    """Auto-detect and resolve a stock code or index name.

    Accepts:
      - "000001"  (6-digit A-share code)
      - "600000"  (6-digit A-share code)
      - "上证指数"  (index name)
      - "上证50"    (index name)
    Returns (market_id, name_id, display_name) or None.
    """
    _ensure_loaded()

    # Try as stock code
    code = code_or_name.strip()
    if code.isdigit():
        result = lookup_stock(code)
        if result:
            return result

    # Try as index name
    result = lookup_index(code)
    if result:
        return result

    # Try by name
    result = lookup_by_name(code)
    if result:
        return result

    return None


def list_all_stocks() -> List[Dict]:
    """Return all known A-share stocks."""
    _ensure_loaded()
    return list(_stock_map.values())


def list_all_indices() -> List[Dict]:
    """Return all known indices."""
    _ensure_loaded()
    return list(_index_map.values())


def search(name_part: str, limit: int = 20) -> List[Dict]:
    """Search stocks/indices by name fragment."""
    _ensure_loaded()
    results = []
    q = name_part.lower()
    for code, info in _stock_map.items():
        if q in info['name'].lower() or q in code:
            results.append(info)
            if len(results) >= limit:
                return results

    for _, info in _index_map.items():
        if q in info.get('name', '').lower():
            results.append(info)
            if len(results) >= limit:
                return results

    return results


search_symbols = search  # alias for backward compatibility


# ── Auto-load on import ───────────────────────────────────────

_ensure_loaded()
