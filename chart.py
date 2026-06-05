"""Request 1hour K-line and draw candlestick chart (PNG + text)."""
import sys, os
from datetime import datetime
sys.path.insert(0, r'F:\android\AndroidStudio\wenhua_release')
from wenhua import WenhuaClient
from wenhua.protocol import CYCLE_1HOUR

c = WenhuaClient()
c.set_network_type(2)
c.connect()
c.login(timeout=15)

bars = c.get_kline(0, 16, CYCLE_1HOUR, 50, timeout=15)
c.close()
print(f"1hour bars total: {len(bars)}")

latest_ts = bars[-1].time
cutoff = latest_ts - 3 * 86400
recent = [b for b in bars if b.time >= cutoff]
print(f"Last 3 days: {len(recent)} bars\n")

if not recent:
    print("No data in range")
    sys.exit(1)

# ===== Text chart =====
p_min = min(b.low for b in recent)
p_max = max(b.high for b in recent)
p_range = p_max - p_min or 1
W = 60
print(f"  SSE50 (000016) 1-hour  {datetime.fromtimestamp(recent[0].time).strftime('%Y-%m-%d')} ~ {datetime.fromtimestamp(recent[-1].time).strftime('%Y-%m-%d')}")
print(f"  Range: {p_min:.1f} ~ {p_max:.1f}   {len(recent)} bars")
print(f"  {'Time':>6s}  {'Open':>8s} {'High':>8s} {'Low':>8s} {'Close':>8s}  {'Vol':>7s}  Chart")
print(f"  {'-'*6}  {'-'*8} {'-'*8} {'-'*8} {'-'*8}  {'-'*7}  {'-'*W}")

prev_date = None
for b in recent:
    dt = datetime.fromtimestamp(b.time)
    d = dt.strftime('%m/%d')
    t = dt.strftime('%H:%M')
    if d != prev_date:
        print(f"  --{d}--{' ' * (6+8+8+8+8+10)} {'-'*W}")
        prev_date = d
    
    bh = max(b.open, b.close)
    bl = min(b.open, b.close)
    ch = '#' if b.close >= b.open else '@'
    line = [' '] * W
    wh = int((b.high - p_min) / p_range * (W - 1))
    wl = int((b.low - p_min) / p_range * (W - 1))
    bhp = int((bh - p_min) / p_range * (W - 1))
    blp = int((bl - p_min) / p_range * (W - 1))
    for i in range(wl, wh+1): line[i] = '|'
    for i in range(blp, bhp+1): line[i] = ch
    vol = f"{b.volume/1e8:.1f}E"
    print(f"  {t:>6s}  {b.open:>8.2f} {b.high:>8.2f} {b.low:>8.2f} {b.close:>8.2f}  {vol:>7s}  {''.join(line)}")
print(f"  {'='*6}  {'='*8} {'='*8} {'='*8} {'='*8}  {'='*7}  {'='*W}")

# ===== PNG chart =====
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle

fig, ax = plt.subplots(figsize=(12, 5))
dates = [datetime.fromtimestamp(b.time) for b in recent]
dnums = mdates.date2num(dates)
bar_w = (dates[-1] - dates[-2]).total_seconds() / 86400 * 0.7 if len(dates) >= 2 else 0.03

for i, b in enumerate(recent):
    color = '#ef5350' if b.close >= b.open else '#26a69a'
    edge = '#c62828' if b.close >= b.open else '#00695c'
    ax.plot([dnums[i], dnums[i]], [b.low, b.high], color=edge, linewidth=0.8)
    body_h = max(abs(b.close - b.open), p_range * 0.002)
    ax.add_patch(Rectangle(
        (dnums[i] - bar_w/2, min(b.open, b.close)), bar_w, body_h,
        facecolor=color, edgecolor=edge, linewidth=0.5, alpha=0.9))

ax.xaxis.set_major_formatter(mdates.DateFormatter('%m/%d %H:%M'))
ax.xaxis.set_major_locator(mdates.HourLocator(interval=8))
fig.autofmt_xdate(rotation=45)
ax.set_title("SSE50 Index (000016)  1-Hour Candles   Last 3 Days", fontsize=13)
ax.set_ylabel("Price")
ax.grid(True, alpha=0.3, linestyle='--')
plt.tight_layout()

png_path = os.path.join(os.path.dirname(__file__), 'sse50_1hour_kline.png')
plt.savefig(png_path, dpi=150)
plt.close()
print(f"\nPNG saved: {png_path}")
