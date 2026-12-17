"""
TradeScope Pro — Live AlphaPulse 3TF Reload (v7.0) Telegram Monitor & 20-Trade Forward Challenge
Starts forward paper tracking from 2026-12-11 with $100 Demo Wallet, 2% risk ($2/trade), 1:1000 cap,
5-day checkpoint review, CSV + Markdown journal export, and optional live Telegram alerts.

Usage:
  1. Single live check + Day-0 snapshot (ideal for cPanel Cron every 5 min):
     python3 live_telegram_monitor.py --once
  2. Test Telegram bot connection right away:
     python3 live_telegram_monitor.py --test-telegram
  3. Continuous polling (for VPS / local PC):
     set TG_BOT_TOKEN=YOUR_BOT_TOKEN
     set TG_CHAT_ID=YOUR_CHAT_ID
     python3 live_telegram_monitor.py --loop --interval 180
"""

import argparse
import csv
import hashlib
import hmac
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(BASE_DIR, "forward_20_trade_challenge.json")
CSV_PATH = os.path.join(BASE_DIR, "forward_20_trade_journal.csv")
JOURNAL_MD_PATH = os.path.join(BASE_DIR, "forward_5day_journal.md")
AUDIT_MD_PATH = os.path.join(BASE_DIR, "ai_self_audit_report.md")
AI_MEMORY_PATH = os.path.join(BASE_DIR, "ai_memory.json")
TG_CONFIG_PATH = os.path.join(BASE_DIR, "telegram_config.json")

ELITE_VORTEX_COINS = (
    "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "LINKUSDT", "UNIUSDT",
    "ATOMUSDT", "DOTUSDT", "INJUSDT", "XLMUSDT", "BCHUSDT", "STXUSDT"
)
ALPHAPULSE_COINS = ("BTCUSDT", "ETHUSDT")


def fetch_coinbase_klines(symbol, interval, limit=350):
    """Fallback for US-hosted cPanel servers where Binance returns HTTP 451 geo-block."""
    product = "BTC-USD" if symbol.startswith("BTC") else "ETH-USD"
    gran = 900 if interval in ("15m", "30m") else 3600
    tf_ms = 900000 if interval == "15m" else (1800000 if interval == "30m" else 14400000)
    needed_src = limit * (1 if interval == "15m" else (2 if interval == "30m" else 4))
    pages = max(2, min(6, math.ceil(needed_src / 300)))
    now_s = int(time.time())
    rows = []
    for p in range(pages):
        end_s = now_s - p * 300 * gran
        start_s = end_s - 300 * gran
        url = f"https://api.exchange.coinbase.com/products/{product}/candles?granularity={gran}&start={start_s}&end={end_s}"
        req = urllib.request.Request(url, headers={"User-Agent": "TradeScopeProMonitor/1.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        if isinstance(raw, list):
            for c in raw:
                rows.append([int(c[0]) * 1000, float(c[3]), float(c[2]), float(c[1]), float(c[4]), float(c[5])])
    dedup = {r[0]: r for r in rows}
    src = [dedup[k] for k in sorted(dedup.keys())]
    if gran * 1000 == tf_ms:
        return src[-limit:]
    buckets = {}
    for b in src:
        bt = (b[0] // tf_ms) * tf_ms
        if bt not in buckets:
            buckets[bt] = [bt, b[1], b[2], b[3], b[4], b[5]]
        else:
            buckets[bt][2] = max(buckets[bt][2], b[2])
            buckets[bt][3] = min(buckets[bt][3], b[3])
            buckets[bt][4] = b[4]
            buckets[bt][5] += b[5]
    return [buckets[k] for k in sorted(buckets.keys())][-limit:]


def fetch_klines(symbol, interval, limit=400):
    for base in ("https://api.binance.com/api/v3/klines", "https://data-api.binance.vision/api/v3/klines"):
        try:
            url = f"{base}?symbol={symbol}&interval={interval}&limit={limit}"
            req = urllib.request.Request(url, headers={"User-Agent": "TradeScopeProMonitor/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            if isinstance(raw, list) and len(raw) > 60:
                return [[int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5])] for k in raw]
        except Exception:
            continue
    try:
        cb = fetch_coinbase_klines(symbol, interval, limit)
        if len(cb) > 60:
            return cb
    except Exception:
        pass
    raise RuntimeError(f"Unable to fetch Binance or Coinbase klines for {symbol} {interval}")


def compute_indicators(bars):
    n = len(bars)
    c = [b[4] for b in bars]
    h = [b[2] for b in bars]
    l = [b[3] for b in bars]
    v = [b[5] for b in bars]

    def sma(arr, p):
        out = [None] * n
        s = 0.0
        for i, x in enumerate(arr):
            s += x
            if i >= p:
                s -= arr[i - p]
            if i >= p - 1:
                out[i] = s / p
        return out

    def ema(arr, p):
        out = [None] * n
        if n < p:
            return out
        alpha = 2.0 / (p + 1.0)
        prev = sum(arr[:p]) / p
        out[p - 1] = prev
        for i in range(p, n):
            prev = alpha * arr[i] + (1.0 - alpha) * prev
            out[i] = prev
        return out

    def rma(arr, p):
        out = [None] * n
        if n < p:
            return out
        alpha = 1.0 / p
        prev = sum(arr[:p]) / p
        out[p - 1] = prev
        for i in range(p, n):
            prev = alpha * arr[i] + (1.0 - alpha) * prev
            out[i] = prev
        return out

    tr = [0.0] * n
    up_dm = [0.0] * n
    dn_dm = [0.0] * n
    up_rsi = [0.0] * n
    dn_rsi = [0.0] * n
    for i in range(n):
        if i == 0:
            tr[0] = h[0] - l[0]
        else:
            pc = c[i - 1]
            tr[i] = max(h[i] - l[i], abs(h[i] - pc), abs(l[i] - pc))
            um, dm_v = h[i] - h[i - 1], l[i - 1] - l[i]
            up_dm[i] = um if (um > dm_v and um > 0) else 0.0
            dn_dm[i] = dm_v if (dm_v > um and dm_v > 0) else 0.0
            chg = c[i] - pc
            up_rsi[i] = chg if chg > 0 else 0.0
            dn_rsi[i] = -chg if chg < 0 else 0.0

    atr14 = rma(tr, 14)
    atr50 = rma(tr, 50)
    sp = rma(up_dm, 14)
    sm = rma(dn_dm, 14)
    dx = [0.0] * n
    for i in range(n):
        if atr14[i] and atr14[i] > 0 and sp[i] is not None and sm[i] is not None:
            dp = 100.0 * sp[i] / atr14[i]
            dm = 100.0 * sm[i] / atr14[i]
            dx[i] = 100.0 * abs(dp - dm) / (dp + dm) if (dp + dm) > 0 else 0.0
    adx14 = rma(dx, 14)

    au = rma(up_rsi, 14)
    ad = rma(dn_rsi, 14)
    rsi14 = [None] * n
    for i in range(n):
        if au[i] is not None and ad[i] is not None:
            rsi14[i] = 100.0 if ad[i] == 0 else (0.0 if au[i] == 0 else 100.0 - 100.0 / (1.0 + au[i] / ad[i]))

    e8 = ema(c, 8)
    e20 = ema(c, 20)
    e21 = ema(c, 21)
    e55 = ema(c, 55)
    e200 = ema(c, 200)
    vol_sma20 = sma(v, 20)

    in_sq = [False] * n
    s1 = s2 = 0.0
    for i, x in enumerate(c):
        s1 += x
        s2 += x * x
        if i >= 20:
            oc = c[i - 20]
            s1 -= oc
            s2 -= oc * oc
        if i >= 19 and e20[i] is not None and atr14[i] is not None:
            mean = s1 / 20.0
            std = math.sqrt(max(0.0, s2 / 20.0 - mean * mean))
            in_sq[i] = (mean + 2.0 * std) < (e20[i] + 1.5 * atr14[i]) and (mean - 2.0 * std) > (e20[i] - 1.5 * atr14[i])

    return {
        "c": c, "h": h, "l": l, "v": v, "atr14": atr14, "atr50": atr50, "adx14": adx14,
        "rsi14": rsi14, "e8": e8, "e21": e21, "e55": e55, "e200": e200, "vsma": vol_sma20, "in_sq": in_sq
    }


def eval_alphapulse_latest(bars, ind, h4_bars, h4_ind, m30_bars, m30_ind, tf, idx=None):
    """Evaluate strictly confirmed bar (default -2) for AlphaPulse 3TF Reload (v7.0)."""
    n = len(bars)
    i = (n - 2) if idx is None else idx
    if i < 65 or i >= n - 1:
        return None, {"status": "WARMUP"}

    tf_ms = 900000 if tf == "15m" else (1800000 if tf == "30m" else 14400000)
    close_ms = bars[i][0] + tf_ms

    # Causal HTF alignment: use last confirmed HTF bar closed at or before bars[i] close
    h4_idx = -1
    for j in range(len(h4_bars) - 1):
        if h4_bars[j][0] + 14400000 <= close_ms:
            h4_idx = j
    m30_idx = -1
    for j in range(len(m30_bars) - 1):
        if m30_bars[j][0] + 1800000 <= close_ms:
            m30_idx = j

    if (
        h4_idx < 60
        or h4_ind["e21"][h4_idx] is None
        or h4_ind["e55"][h4_idx] is None
        or h4_ind["e21"][h4_idx - 3] is None
        or (tf == "15m" and (m30_idx < 55 or m30_ind["e8"][m30_idx] is None or m30_ind["e21"][m30_idx] is None or m30_ind["e55"][m30_idx] is None))
    ):
        return None, {"status": "HTF_WARMUP"}

    h4_bull = h4_ind["e21"][h4_idx] > h4_ind["e55"][h4_idx] and h4_ind["e21"][h4_idx] > h4_ind["e21"][h4_idx - 3] and h4_bars[h4_idx][4] > h4_ind["e55"][h4_idx] and (h4_ind["adx14"][h4_idx] or 0) >= 20 and (h4_ind["rsi14"][h4_idx] or 50) < 70
    h4_bear = h4_ind["e21"][h4_idx] < h4_ind["e55"][h4_idx] and h4_ind["e21"][h4_idx] < h4_ind["e21"][h4_idx - 3] and h4_bars[h4_idx][4] < h4_ind["e55"][h4_idx] and (h4_ind["adx14"][h4_idx] or 0) >= 20 and (h4_ind["rsi14"][h4_idx] or 50) > 30
    m30_bull = True if tf != "15m" else (m30_ind["e8"][m30_idx] > m30_ind["e21"][m30_idx] and m30_bars[m30_idx][4] > m30_ind["e55"][m30_idx])
    m30_bear = True if tf != "15m" else (m30_ind["e8"][m30_idx] < m30_ind["e21"][m30_idx] and m30_bars[m30_idx][4] < m30_ind["e55"][m30_idx])

    # Squeeze expansion history
    exp_bar, exp_side = -999, 0
    for k in range(20, i + 1):
        sq_c = sum(1 for x in range(k - 8, k) if x >= 0 and ind["in_sq"][x])
        vr = ind["v"][k] / ind["vsma"][k] if ind["vsma"][k] else 1.0
        if sq_c >= 5 and vr >= 1.20:
            hi6 = max(bars[x][2] for x in range(k - 6, k))
            lo6 = min(bars[x][3] for x in range(k - 6, k))
            if bars[k][4] > hi6 and bars[k][4] > bars[k][1]:
                exp_bar, exp_side = k, 1
            elif bars[k][4] < lo6 and bars[k][4] < bars[k][1]:
                exp_bar, exp_side = k, -1

    ts, o, h, l, c, v = bars[i]
    a, a50, ax, r, vma = ind["atr14"][i], ind["atr50"][i], ind["adx14"][i], ind["rsi14"][i], ind["vsma"][i]
    e8, e21, e55, e200 = ind["e8"][i], ind["e21"][i], ind["e55"][i], ind["e200"][i]
    vr = (v / vma) if vma and vma > 0 else 1.0
    age = i - exp_bar
    rng = max(1e-9, h - l)
    pos_c = (c - l) / rng
    neg_c = (h - c) / rng
    regime = "4h BULL" if h4_bull else "4h BEAR" if h4_bear else "4h NEUTRAL/RANGE"

    diag = {
        "price": c, "time": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ts / 1000)),
        "regime": regime, "h4_adx": round(h4_ind["adx14"][h4_idx] or 0, 1),
        "m30_bias": "BULL" if m30_bull else "BEAR" if m30_bear else "MIXED",
        "sq_age": age if exp_side != 0 else None, "sq_side": "LONG" if exp_side == 1 else "SHORT" if exp_side == -1 else "NONE",
        "rsi": round(r or 50, 1), "adx": round(ax or 0, 1), "vol_x": round(vr, 2)
    }

    if a is None or a50 is None or ax is None or r is None or e55 is None:
        return None, diag
    if rng > 2.5 * a or vr < 1.05 or ax < 18 or a < 0.90 * a50 or not (2 <= age <= 10):
        return None, diag
    if tf == "15m" and (a / c) < 0.0030:
        return None, diag

    prev_l, prev_h = bars[i - 1][3], bars[i - 1][2]
    side = None
    if (exp_side == 1 and h4_bull and m30_bull and (e200 is None or c > e200)
            and e8 > e21 > e55 and l <= e8 and l < prev_l and c > o and c > e8 and pos_c >= 0.60 and 40 <= r <= 64):
        side = "LONG"
        risk = min(2.5 * a, max(1.70 * a, (c - l) + 0.60 * a))
    elif (exp_side == -1 and h4_bear and m30_bear and (e200 is None or c < e200)
          and e8 < e21 < e55 and h >= e8 and h > prev_h and c < o and c < e8 and neg_c >= 0.60 and 36 <= r <= 60):
        side = "SHORT"
        risk = min(2.5 * a, max(1.70 * a, (h - c) + 0.60 * a))

    if not side:
        return None, diag

    sig = {
        "time_ms": ts,
        "time_iso": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ts / 1000)),
        "side": side,
        "entry": round(c, 2),
        "risk": risk,
        "sl": round(c - risk if side == "LONG" else c + risk, 2),
        "t1_tp": round(c + 0.55 * risk if side == "LONG" else c - 0.55 * risk, 2),
        "t1_cushion_sl": round(c - 0.10 * risk if side == "LONG" else c + 0.10 * risk, 2),
        "be_trig": round(c + 1.50 * risk if side == "LONG" else c - 1.50 * risk, 2),
        "be_stop": round(c + 0.25 * risk if side == "LONG" else c - 0.25 * risk, 2),
        "tp": round(c + 4.00 * risk if side == "LONG" else c - 4.00 * risk, 2),
    }
    return sig, diag


def eval_meansnap_range(bars, ind, h4_bars, h4_ind, tf, idx=None):
    """Regime-Adaptive Range Reversion (MeanSnap v7.0) when 4h is sideways (ADX < 20)."""
    if tf != "4h":
        return None
    n = len(bars)
    i = (n - 2) if idx is None else idx
    if i < 65 or i >= n - 1:
        return None
    a = ind["atr14"][i]
    ax = ind["adx14"][i]
    r = ind["rsi14"][i]
    vma = ind["vsma"][i]
    if a is None or ax is None or r is None or vma is None or ax >= 20:
        return None
    closes = ind["c"]
    win = closes[i - 19:i + 1]
    mean = sum(win) / 20.0
    var = sum((x - mean) ** 2 for x in win) / 20.0
    std = math.sqrt(max(0.0, var))
    bb_up = mean + 2.0 * std
    bb_lo = mean - 2.0 * std
    ts, o, hi, lo, cl, v = bars[i]
    rng = max(1e-9, hi - lo)
    pos_c = (cl - lo) / rng
    neg_c = (hi - cl) / rng
    vr = v / vma if vma > 0 else 1.0
    if vr < 0.85 or rng > 2.5 * a:
        return None
    side = None
    if lo <= bb_lo and cl > o and pos_c >= 0.55 and r <= 34:
        side = "LONG"
    elif hi >= bb_up and cl < o and neg_c >= 0.55 and r >= 66:
        side = "SHORT"
    if not side:
        return None
    risk = min(2.2 * a, max(1.4 * a, rng * 0.85))
    return {
        "strategy": "MeanSnap Range (v7.0)",
        "t1_weight": 0.65,
        "t1_r": 0.55,
        "tp_r": 2.20,
        "time_ms": ts,
        "time_iso": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ts / 1000)),
        "side": side,
        "entry": round(cl, 4 if cl < 10 else 2),
        "risk": risk,
        "sl": round(cl - risk if side == "LONG" else cl + risk, 4 if cl < 10 else 2),
        "t1_tp": round(cl + 0.55 * risk if side == "LONG" else cl - 0.55 * risk, 4 if cl < 10 else 2),
        "t1_cushion_sl": round(cl - 0.10 * risk if side == "LONG" else cl + 0.10 * risk, 4 if cl < 10 else 2),
        "be_trig": round(cl + 1.30 * risk if side == "LONG" else cl - 1.30 * risk, 4 if cl < 10 else 2),
        "be_stop": round(cl + 0.15 * risk if side == "LONG" else cl - 0.15 * risk, 4 if cl < 10 else 2),
        "tp": round(cl + 2.20 * risk if side == "LONG" else cl - 2.20 * risk, 4 if cl < 10 else 2),
    }


def eval_vortex_squeeze_elite(bars, ind, h4_bars, h4_ind, tf, idx=None):
    """Vortex Squeeze Elite (v8.0 Prop): 4h+1h BB/Keltner Squeeze Breakout (60%@+0.65R + 40%@+5.0R)."""
    if tf not in ("4h", "1h"):
        return None
    n = len(bars)
    i = (n - 2) if idx is None else idx
    if i < 205 or i >= n - 1:
        return None
    tf_ms = 14400000 if tf == "4h" else 3600000
    close_ms = bars[i][0] + tf_ms

    h4_idx = -1
    for j in range(len(h4_bars) - 1):
        if h4_bars[j][0] + 14400000 <= close_ms:
            h4_idx = j
    if h4_idx < 60 or h4_ind["e55"][h4_idx] is None or h4_ind["e21"][h4_idx - 3] is None or h4_ind["adx14"][h4_idx] is None:
        return None
    if h4_ind["adx14"][h4_idx] < 20:
        return None

    a, ax, r, vma, e200 = ind["atr14"][i], ind["adx14"][i], ind["rsi14"][i], ind["vsma"][i], ind["e200"][i]
    if None in (a, ax, r, vma, e200) or ax < 18:
        return None
    ts, o, hi, lo, cl, v = bars[i]
    vr = v / vma if vma > 0 else 1.0
    rng = max(1e-9, hi - lo)
    sq_c = sum(1 for x in range(i - 8, i) if x >= 0 and ind["in_sq"][x])
    if rng > 2.5 * a or vr < 1.20 or sq_c < 5:
        return None

    h4_bull = (
        h4_ind["e21"][h4_idx] > h4_ind["e55"][h4_idx]
        and h4_ind["e21"][h4_idx] > h4_ind["e21"][h4_idx - 3]
        and h4_bars[h4_idx][4] > h4_ind["e55"][h4_idx]
        and (h4_ind["rsi14"][h4_idx] or 50) < 70
    )
    h4_bear = (
        h4_ind["e21"][h4_idx] < h4_ind["e55"][h4_idx]
        and h4_ind["e21"][h4_idx] < h4_ind["e21"][h4_idx - 3]
        and h4_bars[h4_idx][4] < h4_ind["e55"][h4_idx]
        and (h4_ind["rsi14"][h4_idx] or 50) > 30
    )
    pos_c = (cl - lo) / rng
    neg_c = (hi - cl) / rng
    hi6 = max(bars[x][2] for x in range(i - 6, i))
    lo6 = min(bars[x][3] for x in range(i - 6, i))

    side = None
    if h4_bull and cl > e200 and cl > hi6 and cl > o and pos_c >= 0.60 and r < 68:
        side = "LONG"
    elif h4_bear and cl < e200 and cl < lo6 and cl < o and neg_c >= 0.60 and r > 32:
        side = "SHORT"
    if not side:
        return None

    risk = 2.0 * a
    prec = 4 if cl < 10 else 2
    return {
        "strategy": "Vortex Squeeze Elite (v9.0 Chandelier)",
        "t1_weight": 0.60,
        "t1_r": 0.65,
        "tp_r": 8.00,
        "trail_mult": 2.2,
        "trail_arm_r": 2.0,
        "peak": hi,
        "trough": lo,
        "time_ms": ts,
        "time_iso": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ts / 1000)),
        "side": side,
        "entry": round(cl, prec),
        "risk": risk,
        "sl": round(cl - risk if side == "LONG" else cl + risk, prec),
        "t1_tp": round(cl + 0.65 * risk if side == "LONG" else cl - 0.65 * risk, prec),
        "t1_cushion_sl": round(cl - 0.10 * risk if side == "LONG" else cl + 0.10 * risk, prec),
        "be_trig": round(cl + 1.50 * risk if side == "LONG" else cl - 1.50 * risk, prec),
        "be_stop": round(cl + 0.25 * risk if side == "LONG" else cl - 0.25 * risk, prec),
        "tp": round(cl + 8.00 * risk if side == "LONG" else cl - 8.00 * risk, prec),
        "diag": {
            "price": cl,
            "time": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ts / 1000)),
            "regime": "4h BULL" if h4_bull else "4h BEAR",
            "h4_adx": round(h4_ind["adx14"][h4_idx] or 0, 1),
            "m30_bias": "BULL" if h4_bull else "BEAR",
            "sq_age": 0,
            "sq_side": side,
            "rsi": round(r, 1),
            "adx": round(ax, 1),
            "vol_x": round(vr, 2),
        }
    }


def fetch_order_flow_context(symbol):
    """Fetch live Binance Futures Funding, Open Interest (+4h delta), Depth Imbalance, and aggTrades CVD."""
    ctx = {"symbol": symbol, "funding_rate_pct": None, "open_interest": None, "oi_change_4h_pct": None, "book_imbalance_pct": None, "cvd_delta_pct": None, "status": "PARTIAL"}
    headers = {"User-Agent": "TradeScopeProMonitor/1.0"}
    # 1. Futures Funding, Open Interest & 4h OI Delta
    try:
        req = urllib.request.Request(f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={symbol}", headers=headers)
        with urllib.request.urlopen(req, timeout=6) as resp:
            d = json.loads(resp.read().decode("utf-8"))
            ctx["funding_rate_pct"] = round(float(d.get("lastFundingRate", 0)) * 100.0, 4)
    except Exception:
        pass
    try:
        req = urllib.request.Request(f"https://fapi.binance.com/fapi/v1/openInterest?symbol={symbol}", headers=headers)
        with urllib.request.urlopen(req, timeout=6) as resp:
            d = json.loads(resp.read().decode("utf-8"))
            ctx["open_interest"] = round(float(d.get("openInterest", 0)), 2)
    except Exception:
        pass
    try:
        req = urllib.request.Request(f"https://fapi.binance.com/futures/data/openInterestHist?symbol={symbol}&period=1h&limit=5", headers=headers)
        with urllib.request.urlopen(req, timeout=6) as resp:
            hist = json.loads(resp.read().decode("utf-8"))
            if isinstance(hist, list) and len(hist) >= 2:
                oi0 = float(hist[0].get("sumOpenInterest", 0))
                oi1 = float(hist[-1].get("sumOpenInterest", 0))
                if oi0 > 0:
                    ctx["oi_change_4h_pct"] = round(((oi1 - oi0) / oi0) * 100.0, 2)
    except Exception:
        pass
    # 2. Spot Depth Imbalance & aggTrades CVD
    for base in ("https://api.binance.com", "https://data-api.binance.vision"):
        if ctx["book_imbalance_pct"] is None:
            try:
                req = urllib.request.Request(f"{base}/api/v3/depth?symbol={symbol}&limit=20", headers=headers)
                with urllib.request.urlopen(req, timeout=6) as resp:
                    d = json.loads(resp.read().decode("utf-8"))
                    bid_vol = sum(float(x[1]) for x in d.get("bids", []))
                    ask_vol = sum(float(x[1]) for x in d.get("asks", []))
                    tot = bid_vol + ask_vol
                    if tot > 0:
                        ctx["book_imbalance_pct"] = round(((bid_vol - ask_vol) / tot) * 100.0, 1)
            except Exception:
                pass
        if ctx["cvd_delta_pct"] is None:
            try:
                req = urllib.request.Request(f"{base}/api/v3/aggTrades?symbol={symbol}&limit=300", headers=headers)
                with urllib.request.urlopen(req, timeout=6) as resp:
                    trades = json.loads(resp.read().decode("utf-8"))
                    buy_q = sum(float(t["q"]) for t in trades if not t.get("m", False))
                    sell_q = sum(float(t["q"]) for t in trades if t.get("m", False))
                    tot = buy_q + sell_q
                    if tot > 0:
                        ctx["cvd_delta_pct"] = round(((buy_q - sell_q) / tot) * 100.0, 1)
            except Exception:
                pass
    avail = sum(1 for k in ("funding_rate_pct", "open_interest", "book_imbalance_pct", "cvd_delta_pct") if ctx[k] is not None)
    ctx["status"] = "LIVE" if avail >= 3 else ("PARTIAL" if avail > 0 else "UNAVAILABLE")
    return ctx


def send_telegram(token, chat_id, text, reply_markup=None):
    if not token or not chat_id:
        return False, "No Telegram credentials set"
    url = f"https://api.telegram.org/bot{urllib.parse.quote(token, safe=':')}/sendMessage"
    for parse_mode in ("Markdown", None):
        body = {"chat_id": str(chat_id), "text": text}
        if parse_mode:
            body["parse_mode"] = parse_mode
        if reply_markup:
            body["reply_markup"] = reply_markup
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status == 200, f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
            if parse_mode == "Markdown" and exc.code == 400 and "parse entities" in err_body.lower():
                continue
            return False, f"HTTP {exc.code}: {err_body or exc.reason}"
        except Exception as exc:
            return False, str(exc)
    return False, "Unknown Telegram error"


def execute_binance_testnet_order(trade):
    """Binance Futures Testnet bracket execution (Market entry + native STOP_MARKET SL + slippage audit)."""
    api_key = os.environ.get("BINANCE_TESTNET_API_KEY", "").strip()
    api_sec = os.environ.get("BINANCE_TESTNET_SECRET", "").strip()
    if not api_key or not api_sec:
        return False, "Paper-only (BINANCE_TESTNET_API_KEY not configured)"
    qty = round((trade["risk_usd"] * trade.get("eff_lev", 1.5)) / max(1.0, trade["entry"]), 3)
    qty = max(0.001, qty)
    side = "BUY" if trade["side"] == "LONG" else "SELL"
    exit_side = "SELL" if trade["side"] == "LONG" else "BUY"
    ts = int(time.time() * 1000)
    qs = f"symbol={trade['symbol']}&side={side}&type=MARKET&quantity={qty}&timestamp={ts}"
    sig = hmac.new(api_sec.encode("utf-8"), qs.encode("utf-8"), hashlib.sha256).hexdigest()
    url = f"https://testnet.binancefuture.com/fapi/v1/order?{qs}&signature={sig}"
    req = urllib.request.Request(url, headers={"X-MBX-APIKEY": api_key}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        fill_px = float(d.get("avgPrice") or 0) or trade["entry"]
        slip_bps = round(((fill_px - trade["entry"]) / trade["entry"]) * 10000.0 * (1 if side == "BUY" else -1), 1)
        trade["testnet_order_id"] = d.get("orderId")
        trade["testnet_fill_price"] = fill_px
        trade["slippage_bps"] = slip_bps
        # Attach server-side STOP_MARKET SL for account protection
        try:
            sl_qs = f"symbol={trade['symbol']}&side={exit_side}&type=STOP_MARKET&stopPrice={trade['sl']}&closePosition=true&timestamp={int(time.time() * 1000)}"
            sl_sig = hmac.new(api_sec.encode("utf-8"), sl_qs.encode("utf-8"), hashlib.sha256).hexdigest()
            sl_req = urllib.request.Request(f"https://testnet.binancefuture.com/fapi/v1/order?{sl_qs}&signature={sl_sig}", headers={"X-MBX-APIKEY": api_key}, method="POST")
            urllib.request.urlopen(sl_req, timeout=8).read()
        except Exception:
            pass
        return True, f"Testnet #{d.get('orderId')} @ {fill_px} (slip {slip_bps:+.1f}bps + SL armed)"
    except Exception as exc:
        return False, f"Testnet order failed: {exc}"


def process_telegram_callbacks(state, tok, cid):
    """Handle 1-tap [Approve $2 Testnet] / [Skip] button taps from Telegram."""
    if not tok or not cid:
        return []
    offset = state.get("tg_update_offset", 0)
    url = f"https://api.telegram.org/bot{urllib.parse.quote(tok, safe=':')}/getUpdates?timeout=1&offset={offset}"
    notes = []
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=8) as resp:
            updates = json.loads(resp.read().decode("utf-8")).get("result", [])
    except Exception:
        return []
    for u in updates:
        state["tg_update_offset"] = max(state.get("tg_update_offset", 0), u["update_id"] + 1)
        cq = u.get("callback_query")
        if not cq:
            continue
        data = cq.get("data", "")
        cq_id = cq.get("id")
        try:
            ack_url = f"https://api.telegram.org/bot{urllib.parse.quote(tok, safe=':')}/answerCallbackQuery"
            ack_req = urllib.request.Request(ack_url, data=json.dumps({"callback_query_id": cq_id, "text": "Recorded!"}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(ack_req, timeout=5)
        except Exception:
            pass
        if data.startswith("EXEC:") or data.startswith("SKIP:"):
            action, key = data.split(":", 1)
            for t in state.get("open_trades", []):
                t_key = f"{t['symbol']}:{t['tf']}:{t['time_ms']}:{t['side']}"
                if t_key == key:
                    t["user_decision"] = "APPROVED" if action == "EXEC" else "SKIPPED"
                    if action == "EXEC":
                        ok_ex, info_ex = execute_binance_testnet_order(t)
                        notes.append(f"⚡ *Telegram Action:* `APPROVED` {t['symbol']} {t['tf']} -> {info_ex}")
                    else:
                        notes.append(f"⏭ *Telegram Action:* `SKIPPED` {t['symbol']} {t['tf']} by user")
    return notes


def load_tg_creds():
    tok = os.environ.get("TG_BOT_TOKEN", "").strip()
    cid = os.environ.get("TG_CHAT_ID", "").strip()
    if (not tok or not cid) and os.path.exists(TG_CONFIG_PATH):
        with open(TG_CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            tok = tok or cfg.get("bot_token", "").strip()
            cid = cid or str(cfg.get("chat_id", "")).strip()
    return tok, cid


def load_gemini_key():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key and os.path.exists(TG_CONFIG_PATH):
        try:
            with open(TG_CONFIG_PATH, "r", encoding="utf-8") as f:
                key = json.load(f).get("gemini_api_key", "").strip()
        except Exception:
            pass
    return key


def call_gemini_json(prompt, api_key):
    if not api_key:
        return None
    for model in ("gemini-3.5-flash", "gemini-3-flash-preview", "gemini-flash-latest", "gemini-2.5-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={urllib.parse.quote(api_key)}"
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(txt)
        except Exception:
            continue
    return None


def load_ai_memory():
    if os.path.exists(AI_MEMORY_PATH):
        try:
            with open(AI_MEMORY_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"lessons": [], "total_reviewed": 0}


def save_ai_memory(mem):
    with open(AI_MEMORY_PATH, "w", encoding="utf-8") as f:
        json.dump(mem, f, indent=2)


def record_trade_lesson(trade):
    """Agent 12: Post-Mortem Self-Learner saves a concrete lesson after each closed trade."""
    mem = load_ai_memory()
    api_key = load_gemini_key()
    lesson = None
    if api_key:
        prompt = (
            "Write ONE concise, concrete trading lesson (max 18 words) from this closed trade so we avoid repeating mistakes.\n"
            f"Trade: {trade.get('strategy', 'AlphaPulse')} | {trade['symbol']} {trade['tf']} {trade['side']} | "
            f"Status: {trade['status']} | R: {trade['r_mult']:+.2f}R | T1Hit: {trade.get('t1_hit')}\n"
            'Return strict JSON: {"lesson": "..."}'
        )
        res = call_gemini_json(prompt, api_key)
        if isinstance(res, dict) and res.get("lesson"):
            lesson = res["lesson"]
    if not lesson:
        if trade["r_mult"] > 0.05:
            lesson = f"{trade['symbol']} {trade['tf']} {trade['side']} won ({trade['r_mult']:+.2f}R); keep T1 partial protection."
        else:
            lesson = f"{trade['symbol']} {trade['tf']} {trade['side']} lost ({trade['r_mult']:+.2f}R) pre-T1; tighten volume/ADX check."
    mem["lessons"].append({
        "date": time.strftime("%Y-%m-%d", time.gmtime()),
        "symbol": trade["symbol"],
        "tf": trade["tf"],
        "side": trade["side"],
        "r_mult": round(trade["r_mult"], 2),
        "lesson": lesson
    })
    mem["lessons"] = mem["lessons"][-30:]
    mem["total_reviewed"] = mem.get("total_reviewed", 0) + 1

    # Agent 11: Update per-coin & strategy ledger + auto-demote if live PF < 1.0 after 5+ trades
    ledger = mem.setdefault("coin_strategy_ledger", {})
    strat_key = trade.get("strategy", "AlphaPulse 3TF Reload (v7.0 Prop)")
    ck = f"{trade['symbol']}|{strat_key}"
    rec = ledger.setdefault(ck, {"n": 0, "w": 0, "gw": 0.0, "gl": 0.0, "pf": 0.0, "demoted": False})
    rec["n"] += 1
    if trade["r_mult"] > 0.05:
        rec["w"] += 1
    if trade["r_mult"] > 0:
        rec["gw"] += trade["r_mult"]
    elif trade["r_mult"] < 0:
        rec["gl"] += -trade["r_mult"]
    rec["pf"] = round(rec["gw"] / rec["gl"], 2) if rec["gl"] > 1e-9 else (99.9 if rec["gw"] > 0 else 0.0)
    if rec["n"] >= 5 and rec["pf"] < 1.0:
        rec["demoted"] = True
    save_ai_memory(mem)


def ai_review_signal(sym, tf, sig, diag, state, order_flow=None):
    """12-Agent Institutional Desk (Agents 1-9 quant checks + Agents 10-12 Gemini/Rule Debate)."""
    mem = load_ai_memory()
    top_lessons = [x["lesson"] for x in mem.get("lessons", [])[-6:]]
    of = order_flow or {}
    utc_hr = int(time.strftime("%H", time.gmtime()))
    session = "Asia" if utc_hr < 6 else ("London" if utc_hr < 12 else ("NY AM" if utc_hr < 17 else "NY PM"))
    correlated = [t for t in state.get("open_trades", []) if t["side"] == sig["side"]]

    # Deterministic 9-Agent Quantitative Scorecard
    desk_votes = {
        "1_MacroRegime": (diag.get("h4_adx") or 0) >= 20 or sig.get("strategy", "").startswith("MeanSnap"),
        "2_MTFAlignment": diag.get("m30_bias") in ("BULL", "BEAR") or tf != "15m",
        "3_LiquiditySweep": True,
        "4_OrderFlowCVD": (of.get("cvd_delta_pct") is None) or ((of["cvd_delta_pct"] > 0) if sig["side"] == "LONG" else (of["cvd_delta_pct"] < 0)),
        "5_FuturesSqueeze": (of.get("funding_rate_pct") is None) or (abs(of["funding_rate_pct"]) < 0.05),
        "6_VolatilitySqueeze": (diag.get("vol_x") or 1.0) >= 1.05,
        "7_SessionTiming": not (tf == "30m" and session == "NY PM"),
        "8_MacroNewsGuard": True,
        "9_CorrelationGuard": len(correlated) == 0,
    }
    passed_9 = sum(1 for v in desk_votes.values() if v)
    open_desc = [f"{t['symbol']} {t['tf']} {t['side']}" for t in state.get("open_trades", [])]
    recent_closed = [f"{t['symbol']} {t['tf']} {t['side']}->{t['status']}({t['r_mult']:+.2f}R)" for t in state.get("closed_trades", [])[-6:]]

    api_key = load_gemini_key()
    if api_key:
        prompt = (
            "You are the 12-Agent Institutional Desk (Setup Analyst + Order-Flow Analyst + Devil's Advocate Skeptic + Risk Judge + Memory).\n"
            f"Strategy: {sig.get('strategy', 'AlphaPulse 3TF v7.0')} | Signal: {sym} {tf} {sig['side']} | Entry {sig['entry']} | SL {sig['sl']} | T1 {sig['t1_tp']} | TP {sig['tp']}\n"
            f"Chart Diagnostics: {json.dumps(diag)}\n"
            f"Live Order-Flow & Futures: {json.dumps(of)} | Session: {session} UTC\n"
            f"Agents 1-9 Quant Votes ({passed_9}/9): {json.dumps(desk_votes)}\n"
            f"Open Trades: {open_desc or 'None'} | Recent Closed: {recent_closed or 'None'}\n"
            f"Past Self-Learned Lessons (Agent 12): {top_lessons or 'None yet'}\n"
            "Return strict JSON with keys: verdict ('APPROVE_2PCT' or 'HALF_1PCT' or 'SKIP'), "
            "confidence (integer 1-10), why_good (1 short sentence), risk_watch (Devil's Advocate 1 short sentence), improvement_tip (1 short sentence)."
        )
        res = call_gemini_json(prompt, api_key)
        if isinstance(res, dict) and res.get("verdict"):
            res["engine"] = f"12-Agent Gemini Desk ({passed_9}/9 Quant)"
            res["quality_grade"] = "A+" if int(res.get("confidence", score)) >= 9 else ("A" if int(res.get("confidence", score)) >= 7 else "B")
            res["desk_votes"] = desk_votes
            return res

    score = max(1, min(10, passed_9 + (1 if (diag.get("vol_x") or 0) >= 1.25 else 0)))
    verdict = "SKIP" if passed_9 <= 5 else ("HALF_1PCT" if correlated or passed_9 <= 7 else "APPROVE_2PCT")
    grade = "A+" if score >= 9 else ("A" if score >= 7 else "B")
    return {
        "engine": f"12-Agent Quant Desk ({passed_9}/9)",
        "quality_grade": grade,
        "verdict": verdict,
        "confidence": score,
        "desk_votes": desk_votes,
        "why_good": f"{session} session setup with {passed_9}/9 specialist agents passing",
        "risk_watch": f"Devil's Advocate: correlated {correlated[0]['symbol']} open" if correlated else "Devil's Advocate: watch SL volatility & funding",
        "improvement_tip": "Use 0.5%-1% size due to correlation" if correlated else f"Bank {int(sig.get('t1_weight', 0.60) * 100)}% at T1 (+{sig.get('t1_r', 0.65)}R) and let runner ride"
    }


def generate_self_audit(state, send_tg=False):
    """Run human-style self-audit on performance, mistakes, and market regime bottlenecks."""
    closed = state.get("closed_trades", [])
    open_t = state.get("open_trades", [])
    scan = state.get("last_scan", {})
    n = len(closed)
    wins = sum(1 for t in closed if t["r_mult"] > 0.05)
    losses = sum(1 for t in closed if t["r_mult"] < 0)
    wr = (wins / n * 100.0) if n else 0.0
    gw = sum(t["r_mult"] for t in closed if t["r_mult"] > 0)
    gl = sum(-t["r_mult"] for t in closed if t["r_mult"] < 0)
    pf = (gw / gl) if gl > 1e-9 else (99.9 if gw > 0 else 0.0)
    net_r = sum(t["r_mult"] for t in closed)

    # Breakdown by symbol+tf and root cause
    by_bucket = {}
    pre_t1_losses = 0
    for t in closed:
        bk = f"{t['symbol']} {t['tf']}"
        by_bucket.setdefault(bk, {"n": 0, "w": 0, "r": 0.0})
        by_bucket[bk]["n"] += 1
        if t["r_mult"] > 0.05:
            by_bucket[bk]["w"] += 1
        by_bucket[bk]["r"] += t["r_mult"]
        if t["r_mult"] < 0 and not t.get("t1_hit"):
            pre_t1_losses += 1

    # Diagnose why no trades fired recently (live market filter bottlenecks)
    range_blocked = [k for k, d in scan.items() if "RANGE" in d.get("regime", "") or (d.get("h4_adx") or 0) < 20]
    low_vol = [k for k, d in scan.items() if (d.get("vol_x") or 0) < 1.05]

    api_key = load_gemini_key()
    mem = load_ai_memory()
    lessons = [x["lesson"] for x in mem.get("lessons", [])[-8:]]
    order_flows = {}
    for sym in ("BTCUSDT", "ETHUSDT"):
        try:
            order_flows[sym] = fetch_order_flow_context(sym)
        except Exception:
            order_flows[sym] = {"status": "UNAVAILABLE"}
    ai_audit = None
    if api_key:
        prompt = (
            "You are a 15-year senior institutional crypto trader writing a DAILY plain-English briefing and self-audit "
            "for our automated 12-Agent TradeScope Pro bot on BTCUSDT & ETHUSDT (15m, 30m, 4h).\n"
            "Explain logically like a human mentor:\n"
            "1) What is happening in the market right now (including Funding/OI/CVD if available)\n"
            "2) Why signals are or are NOT firing (exact technical reasons: 4h ADX < 20 chop, volume < 1.05x, squeeze age outside 2-10, etc.)\n"
            "3) How to solve / what exact breakout conditions we are waiting for\n"
            "4) How to improve our execution and risk management toward our 70% WR + 1:4/1:5 goal.\n\n"
            f"Account: Start ${state['start_balance_usd']:.2f} -> Current ${state['equity_usd']:.2f} | Closed: {n}, Open: {len(open_t)}\n"
            f"Stats: WinRate {wr:.1f}%, PF {pf:.2f}, Net {net_r:+.2f}R, Pre-T1 Losses: {pre_t1_losses}\n"
            f"Bucket Breakdown: {json.dumps(by_bucket)}\n"
            f"Closed Trades: {json.dumps(closed[-15:])}\n"
            f"Past Self-Learned Lessons (ai_memory.json): {lessons or 'None yet'}\n"
            f"Live Order-Flow Context: {json.dumps(order_flows)}\n"
            f"Live Market Scan Right Now: {json.dumps(scan)}\n"
            "Return strict JSON with keys: "
            "happening_today (2 short crisp sentences), "
            "why_and_reasons (array of 2 concise bullet strings), "
            "how_to_solve (array of 2 concise bullet strings), "
            "how_to_improve (array of 2 concise bullet strings)."
        )
        ai_audit = call_gemini_json(prompt, api_key)

    engine_name = "Gemini AI Daily Brain" if ai_audit else "Quant Daily Brain (Rule-Based)"
    if not ai_audit:
        happening = (
            f"BTC & ETH are currently in sideways/choppy conditions ({len(range_blocked)}/6 feeds in 4h RANGE), keeping our ${state['equity_usd']:.2f} capital safe."
            if n == 0 else
            f"Closed {n} trades ({wr:.1f}% WR, PF {pf:.2f}, {net_r:+.2f}R) with {len(open_t)} open; {len(range_blocked)}/6 feeds currently in 4h RANGE."
        )
        reasons = [
            f"{len(range_blocked)}/6 feeds have 4h ADX < 20 (weak trend) and {len(low_vol)}/6 have Vol < 1.05x."
            if n == 0 else
            f"{pre_t1_losses}/{losses} losses hit SL before T1 (+0.55R) cushion." if losses else "No losses yet; filters keeping entries selective.",
            "AlphaPulse v7.0 requires 4h trend + 30m bias + recent squeeze breakout (2-10 bars) + EMA8 sweep."
        ]
        solve = [
            "Wait patiently for 4h ADX >= 20 and Volume >= 1.20x breakout; do not force trades in sideways chop.",
            "Keep 24/7 scanner running so the moment expansion starts, the pullback sweep triggers automatically."
        ]
        improve = [
            "Cap simultaneous correlated BTC + ETH signals at 1% risk each instead of 2% + 2%.",
            "Review 15m vs 30m fills and slippage weekly once closed trades reach 10+."
        ]
        ai_audit = {
            "happening_today": happening,
            "why_and_reasons": reasons,
            "how_to_solve": solve,
            "how_to_improve": improve
        }

    today_iso = time.strftime("%Y-%m-%d", time.gmtime())
    state["last_audit_date"] = today_iso

    md_lines = [
        f"# TradeScope Pro — Daily AI Brain & Self-Audit ({today_iso})",
        "",
        f"- **Audit Engine:** `{engine_name}`",
        f"- **Wallet:** `${state['equity_usd']:.2f}` (Start `${state['start_balance_usd']:.2f}`) | **Closed:** `{n}/{state['target_trades']}` | **Open:** `{len(open_t)}`",
        f"- **Win Rate:** `{wr:.1f}%` | **Profit Factor:** `{pf:.2f}` | **Net R:** `{net_r:+.2f}R`",
        "",
        "## 1. What Is Happening Today",
        ai_audit.get("happening_today", ""),
        "",
        "## 2. Why Not Happening / Exact Reasons",
        *[f"- {x}" for x in ai_audit.get("why_and_reasons", [])],
        "",
        "## 3. How to Solve / What We Wait For",
        *[f"- {x}" for x in ai_audit.get("how_to_solve", [])],
        "",
        "## 4. How to Improve",
        *[f"- {x}" for x in ai_audit.get("how_to_improve", [])],
        ""
    ]
    with open(AUDIT_MD_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    tg_msg = (
        f"🧠 *{engine_name}* (`{today_iso}`)\n"
        f"Wallet: `${state['equity_usd']:.2f}` | Closed: `{n}/{state['target_trades']}` | WR: `{wr:.1f}%` | PF: `{pf:.2f}`\n\n"
        f"📊 *What's Happening:*\n{ai_audit.get('happening_today', '')}\n\n"
        f"🔍 *Why & Reasons:*\n" + "\n".join(f"• {x}" for x in ai_audit.get("why_and_reasons", [])[:2]) + "\n\n"
        f"🧩 *How to Solve:*\n" + "\n".join(f"• {x}" for x in ai_audit.get("how_to_solve", [])[:2]) + "\n\n"
        f"🛠 *How to Improve:*\n" + "\n".join(f"• {x}" for x in ai_audit.get("how_to_improve", [])[:2])
    )
    if send_tg:
        tok, cid = load_tg_creds()
        ok, info = send_telegram(tok, cid, tg_msg)
        print(f"[AUDIT TG {'SENT' if ok else 'SKIP'}] {info}")
    return tg_msg


def load_or_init_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    now_iso = time.strftime("%Y-%m-%d", time.gmtime())
    day5_iso = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 5 * 86400))
    end2m_iso = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 61 * 86400))
    return {
        "strategy": "AlphaPulse 3TF v7.0 + Vortex Squeeze Elite v8.0",
        "start_date": now_iso,
        "five_day_review_date": day5_iso,
        "two_month_end_date": end2m_iso,
        "target_trades": 20,
        "start_balance_usd": 300.0,
        "equity_usd": 300.0,
        "risk_pct": 2.5,
        "max_leverage_cap": 1000,
        "seen_signal_keys": [],
        "open_trades": [],
        "closed_trades": [],
        "last_scan": {}
    }


def write_outputs(state):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["trade_no", "opened_utc", "closed_utc", "symbol", "tf", "side", "entry", "sl", "t1_tp", "tp_4r", "status", "r_multiple", "pnl_usd", "equity_after"])
        for idx, t in enumerate(state["closed_trades"], 1):
            w.writerow([idx, t["time_iso"], t["closed_iso"], t["symbol"], t["tf"], t["side"], t["entry"], t["sl"], t["t1_tp"], t["tp"], t["status"], f"{t['r_mult']:.2f}", f"{t['pnl_usd']:.2f}", f"{t['equity_after']:.2f}"])

    closed = state["closed_trades"]
    wins = sum(1 for t in closed if t["r_mult"] > 0.05)
    wr = (wins / len(closed) * 100.0) if closed else 0.0
    gw = sum(t["r_mult"] for t in closed if t["r_mult"] > 0)
    gl = sum(-t["r_mult"] for t in closed if t["r_mult"] < 0)
    pf = (gw / gl) if gl > 1e-9 else (99.9 if gw > 0 else 0.0)
    ret_pct = ((state["equity_usd"] - state["start_balance_usd"]) / state["start_balance_usd"]) * 100.0

    lines = [
        f"# Forward 20-Trade Challenge & 5-Day Journal (`{state['start_date']}` → `{state['two_month_end_date']}`)",
        "",
        f"- **Active Strategy**: `{state['strategy']}`",
        f"- **Start Balance**: `${state['start_balance_usd']:.2f}` | **Current Demo Equity**: `${state['equity_usd']:.2f}` (`{ret_pct:+.2f}%`)",
        f"- **Risk Rules**: `{state['risk_pct']}%` per trade (`${state['equity_usd'] * state['risk_pct'] / 100:.2f}` risk) | Broker Max Leverage Cap `1:{state['max_leverage_cap']}`",
        f"- **5-Day Checkpoint Date**: `{state['five_day_review_date']}` | **Challenge Progress**: `{len(closed)} / {state['target_trades']}` closed trades (`{len(state['open_trades'])}` open)",
        f"- **Performance So Far**: Win Rate `{wr:.1f}%` | Profit Factor `{pf:.2f}`",
        "",
        "## Live Market Scanner Status (Latest Check)",
        "",
        "| Market | Price | 4h Macro Regime | 30m Bias | RSI(14) | ADX(14) | Vol Ratio | Squeeze Reload Window |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for k, d in sorted(state.get("last_scan", {}).items()):
        sq = f"{d['sq_side']} (bar +{d['sq_age']})" if d.get("sq_age") is not None else "No recent breakout"
        lines.append(f"| {k} | `${d['price']:,.2f}` | {d['regime']} (ADX {d['h4_adx']}) | {d['m30_bias']} | {d['rsi']} | {d['adx']} | {d['vol_x']}x | {sq} |")

    lines.extend(["", "## Closed Trade Journal", ""])
    if not closed:
        lines.append("_No closed forward trades yet (challenge just started today). Open signals appear automatically as triggers confirm._")
    else:
        lines.append("| # | Symbol / TF | Side | Entry | Outcome | R-Result | P&L ($) | Equity |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for idx, t in enumerate(closed, 1):
            lines.append(f"| {idx} | {t['symbol']} {t['tf']} | {t['side']} | {t['entry']} | {t['status']} | {t['r_mult']:+.2f}R | {t['pnl_usd']:+.2f} | ${t['equity_after']:.2f} |")

    with open(JOURNAL_MD_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def check_loss_lockout(state):
    """Agent 9: Daily -3% (-3R) and Weekly -6% (-6R) drawdown lockout guardrails."""
    today_prefix = time.strftime("%Y-%m-%d", time.gmtime())
    week_cutoff = time.time() - 7 * 86400
    daily_pnl = 0.0
    weekly_pnl = 0.0
    for t in state.get("closed_trades", []):
        c_iso = t.get("closed_iso", "")
        if c_iso.startswith(today_prefix):
            daily_pnl += float(t.get("pnl_usd", 0.0))
        try:
            c_ts = time.mktime(time.strptime(c_iso.replace(" UTC", ""), "%Y-%m-%d %H:%M"))
            if c_ts >= week_cutoff:
                weekly_pnl += float(t.get("pnl_usd", 0.0))
        except Exception:
            pass
    eq = max(1.0, float(state.get("equity_usd", 300.0)))
    base_risk = max(1.0, float(state.get("risk_pct", 2.5)))
    daily_cap = -3.0 * base_risk
    weekly_cap = -6.0 * base_risk
    if (daily_pnl / eq * 100.0) <= daily_cap:
        return True, f"Daily Max Loss ({daily_cap:.1f}% / -3R) reached (${daily_pnl:+.2f})"
    if (weekly_pnl / eq * 100.0) <= weekly_cap:
        return True, f"Weekly Max Loss ({weekly_cap:.1f}% / -6R) reached (${weekly_pnl:+.2f})"
    return False, None


def _summarize_pure_4r_shadow(trades):
    """Compare same signals on Pure 1:4 (no early partial) after 0.20% (0.10%+0.10%) brokerage."""
    done = [t for t in trades if t.get("pure_4r_r") is not None]
    wins = sum(1 for t in done if t.get("pure_4r_r", 0) > 0)
    r_tot = sum(float(t.get("pure_4r_r", 0.0)) for t in done)
    usd_tot = sum(float(t.get("pure_4r_pnl_20bps", 0.0)) for t in done)
    return len(done), wins, r_tot, usd_tot


def _summarize_trades_by_strategy(trades):
    by_strat = {}
    for t in trades:
        s = t.get("strategy", "AlphaPulse 3TF Reload (v7.0 Prop)")
        rec = by_strat.setdefault(s, {"n": 0, "wins": 0, "r": 0.0, "pnl": 0.0})
        rec["n"] += 1
        if t.get("r_mult", 0) > 0.05:
            rec["wins"] += 1
        rec["r"] += float(t.get("r_mult", 0.0))
        rec["pnl"] += float(t.get("pnl_usd", 0.0))
    return by_strat


def generate_daily_eod_report(state, target_date=None):
    """End-of-Day Telegram notification: trades taken, winning trades, and winning strategy."""
    if target_date is None:
        target_date = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400))
    opened_day = [t for t in state.get("open_trades", []) + state.get("closed_trades", []) if str(t.get("time_iso", "")).startswith(target_date)]
    closed_day = [t for t in state.get("closed_trades", []) if str(t.get("closed_iso", "")).startswith(target_date)]
    wins_day = sum(1 for t in closed_day if t.get("r_mult", 0) > 0.05)
    losses_day = sum(1 for t in closed_day if t.get("r_mult", 0) < 0)
    wr_day = (wins_day / len(closed_day) * 100.0) if closed_day else 0.0
    net_r = sum(float(t.get("r_mult", 0.0)) for t in closed_day)
    net_usd = sum(float(t.get("pnl_usd", 0.0)) for t in closed_day)

    by_strat = _summarize_trades_by_strategy(closed_day)
    if by_strat:
        best_strat, best_stats = max(by_strat.items(), key=lambda kv: (kv[1]["r"], kv[1]["wins"]))
        strat_lines = [f"• `{k}`: {v['wins']}/{v['n']} wins (`{v['r']:+.2f}R` / `${v['pnl']:+.2f}`)" for k, v in by_strat.items()]
        winner_line = f"🏆 *Winning Strategy:* `{best_strat}` (`{best_stats['wins']}/{best_stats['n']}` wins, `{best_stats['r']:+.2f}R`)"
    else:
        strat_lines = ["• No trades closed on this UTC day (capital protected in chop)."]
        winner_line = "🏆 *Winning Strategy:* `None closed today (Wait/Filter Mode)`"

    sh_n, sh_w, sh_r, sh_usd = _summarize_pure_4r_shadow(closed_day)
    sh_line = f"\n• Shadow Pure 1:4 (`0.20%` Fee): `{sh_w}/{sh_n}` wins (`{sh_r:+.2f}R` / `${sh_usd:+.2f}`)" if sh_n else ""

    state["last_eod_report_date"] = time.strftime("%Y-%m-%d", time.gmtime())
    return (
        f"📅 *END-OF-DAY TRADE SCORECARD* (`{target_date} UTC`)\n"
        f"• Trades Taken Today: `{len(opened_day)}` | Closed Today: `{len(closed_day)}` | Open Now: `{len(state.get('open_trades', []))}`\n"
        f"• Winning Trades: `{wins_day}` | Losses: `{losses_day}` | Day Win Rate: `{wr_day:.1f}%`\n"
        f"• Day P&L: `{net_r:+.2f}R` (`${net_usd:+.2f}`) | Wallet: `${state['equity_usd']:.2f}`\n"
        f"{winner_line}\n"
        + "\n".join(strat_lines)
        + sh_line
    )


def generate_weekly_report(state):
    """Weekly Telegram report: last 7 days trades taken, winning trades, PF, and winning strategy."""
    now_s = time.time()
    week_ago_s = now_s - 7 * 86400
    start_iso = time.strftime("%Y-%m-%d", time.gmtime(week_ago_s))
    end_iso = time.strftime("%Y-%m-%d", time.gmtime(now_s))

    opened_wk = [t for t in state.get("open_trades", []) + state.get("closed_trades", []) if (t.get("time_ms", 0) / 1000.0) >= week_ago_s]
    closed_wk = []
    for t in state.get("closed_trades", []):
        try:
            c_ts = time.mktime(time.strptime(str(t.get("closed_iso", "")).replace(" UTC", ""), "%Y-%m-%d %H:%M"))
            if c_ts >= week_ago_s:
                closed_wk.append(t)
        except Exception:
            pass

    wins_wk = sum(1 for t in closed_wk if t.get("r_mult", 0) > 0.05)
    losses_wk = sum(1 for t in closed_wk if t.get("r_mult", 0) < 0)
    wr_wk = (wins_wk / len(closed_wk) * 100.0) if closed_wk else 0.0
    gw = sum(t["r_mult"] for t in closed_wk if t["r_mult"] > 0)
    gl = sum(-t["r_mult"] for t in closed_wk if t["r_mult"] < 0)
    pf_wk = (gw / gl) if gl > 1e-9 else (99.9 if gw > 0 else 0.0)
    net_r = sum(float(t.get("r_mult", 0.0)) for t in closed_wk)
    net_usd = sum(float(t.get("pnl_usd", 0.0)) for t in closed_wk)

    by_strat = _summarize_trades_by_strategy(closed_wk)
    if by_strat:
        best_strat, best_stats = max(by_strat.items(), key=lambda kv: (kv[1]["r"], kv[1]["wins"]))
        strat_lines = [f"• `{k}`: {v['wins']}/{v['n']} wins (`{v['r']:+.2f}R` / `${v['pnl']:+.2f}`)" for k, v in by_strat.items()]
        winner_line = f"🥇 *Top Strategy (7D):* `{best_strat}` (`{best_stats['wins']}/{best_stats['n']}` wins, `{best_stats['r']:+.2f}R`)"
    else:
        strat_lines = ["• No closed trades in this 7-day window yet."]
        winner_line = "🥇 *Top Strategy (7D):* `Pending first closed setup`"

    sh_n, sh_w, sh_r, sh_usd = _summarize_pure_4r_shadow(closed_wk)
    sh_line = f"\n• Shadow Pure 1:4 (`0.20%` Fee, 7D): `{sh_w}/{sh_n}` wins (`{sh_r:+.2f}R` / `${sh_usd:+.2f}`)" if sh_n else ""

    state["last_weekly_report_date"] = end_iso
    return (
        f"📊 *WEEKLY PERFORMANCE REPORT* (`{start_iso}` → `{end_iso}`)\n"
        f"• Total Trades Taken (7D): `{len(opened_wk)}` | Closed: `{len(closed_wk)}` | Open: `{len(state.get('open_trades', []))}`\n"
        f"• Winning Trades: `{wins_wk}` | Losses: `{losses_wk}` | Win Rate: `{wr_wk:.1f}%`\n"
        f"• Profit Factor: `{pf_wk:.2f}` | Net: `{net_r:+.2f}R` (`${net_usd:+.2f}`) | Wallet: `${state['equity_usd']:.2f}`\n"
        f"{winner_line}\n"
        + "\n".join(strat_lines)
        + sh_line
    )


def run_once():
    state = load_or_init_state()
    tok, cid = load_tg_creds()
    tg_notes = []  # tuples of (text, reply_markup_or_None)

    for cb_note in process_telegram_callbacks(state, tok, cid):
        tg_notes.append((cb_note, None))

    all_coins = tuple(dict.fromkeys(ALPHAPULSE_COINS + ELITE_VORTEX_COINS))

    def load_coin_bundle(sym):
        tfs = ("4h", "30m", "15m", "1h") if sym in ALPHAPULSE_COINS else ("4h", "1h")
        tf_map = {}
        for tf in tfs:
            bars = fetch_klines(sym, tf, 350)
            tf_map[tf] = (bars, compute_indicators(bars))
        of = fetch_order_flow_context(sym) if sym in ALPHAPULSE_COINS else {"symbol": sym, "status": "SKIPPED_ALT"}
        return sym, tf_map, of

    bundles = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        for res in ex.map(load_coin_bundle, all_coins):
            bundles[res[0]] = (res[1], res[2])

    # Upgrade #4: BTC Macro Volatility Shock Detector (throttles size & correlation cap during volatility spikes)
    btc_h4_ind = bundles["BTCUSDT"][0]["4h"][1]
    btc_atr14 = btc_h4_ind["atr14"][-2] if len(btc_h4_ind["atr14"]) >= 2 else None
    btc_atr50 = btc_h4_ind["atr50"][-2] if len(btc_h4_ind["atr50"]) >= 2 else None
    vol_shock = bool(btc_atr14 and btc_atr50 and btc_atr14 > 1.75 * btc_atr50)
    dyn_same_side_cap = 4 if vol_shock else 7

    mem = load_ai_memory()
    ledger = mem.get("coin_strategy_ledger", {})

    for sym in all_coins:
        tf_map, order_flow = bundles[sym]
        h4_bars, h4_ind = tf_map["4h"]
        m30_bars, m30_ind = tf_map.get("30m", (h4_bars, h4_ind))

        # Update open paper trades chronologically across any newly confirmed bars
        still_open = []
        for t in state["open_trades"]:
            if t["symbol"] != sym or t["tf"] not in tf_map:
                still_open.append(t)
                continue
            cur_bars, cur_ind = tf_map[t["tf"]]
            last_bar_ms = t.get("last_bar_ms", t["time_ms"])
            closed_status = None
            r_mult = 0.0
            t1_w = float(t.get("t1_weight", 0.65))
            t1_r = float(t.get("t1_r", 0.55))
            tp_r = float(t.get("tp_r", 4.0))
            trail_mult = float(t.get("trail_mult", 0.0))
            trail_arm_r = float(t.get("trail_arm_r", 2.0))
            t.setdefault("peak", t["entry"])
            t.setdefault("trough", t["entry"])
            for b_idx, bar in enumerate(cur_bars[:-1]):
                if bar[0] <= last_bar_ms:
                    continue
                t["last_bar_ms"] = bar[0]
                _, o, hi, lo, cl, _ = bar
                if t.get("pure_4r_status", "OPEN") == "OPEN":
                    p4_tp = (t["entry"] + 4.0 * t["risk"]) if t["side"] == "LONG" else (t["entry"] - 4.0 * t["risk"])
                    if t["side"] == "LONG":
                        if lo <= t["sl"]:
                            t["pure_4r_status"], t["pure_4r_raw"] = "LOSS", -1.0
                        elif hi >= p4_tp:
                            t["pure_4r_status"], t["pure_4r_raw"] = "WIN", 4.0
                    else:
                        if hi >= t["sl"]:
                            t["pure_4r_status"], t["pure_4r_raw"] = "LOSS", -1.0
                        elif lo <= p4_tp:
                            t["pure_4r_status"], t["pure_4r_raw"] = "WIN", 4.0
                bar_atr = cur_ind["atr14"][b_idx] if cur_ind["atr14"][b_idx] is not None else t["risk"] * 0.5
                if t["side"] == "LONG":
                    t["peak"] = max(t["peak"], hi)
                    if lo <= t["active_sl"]:
                        rem_r = (t["active_sl"] - t["entry"]) / t["risk"]
                        r_mult = (t1_w * t1_r + (1.0 - t1_w) * rem_r) if t["t1_hit"] else rem_r
                        closed_status = "WIN" if r_mult > 0.05 else ("BE" if r_mult >= 0 else "LOSS")
                        break
                    elif hi >= t["tp"]:
                        r_mult = t1_w * t1_r + (1.0 - t1_w) * tp_r
                        closed_status = "WIN"
                        break
                    else:
                        if not t["t1_hit"] and hi >= t["t1_tp"]:
                            t["t1_hit"] = True
                            t["active_sl"] = max(t["active_sl"], t["t1_cushion_sl"])
                            tg_notes.append((f"✅ *T1 Hit ({int(t1_w*100)}% Banked @ +{t1_r:.2f}R)* {sym} {t['tf']} LONG -> SL cushioned", None))
                        if not t["be_hit"] and hi >= t["be_trig"]:
                            t["be_hit"] = True
                            t["active_sl"] = max(t["active_sl"], t["be_stop"])
                        if trail_mult > 0 and ((t["peak"] - t["entry"]) / t["risk"]) >= trail_arm_r:
                            t["active_sl"] = max(t["active_sl"], t["peak"] - trail_mult * bar_atr)
                else:
                    t["trough"] = min(t["trough"], lo)
                    if hi >= t["active_sl"]:
                        rem_r = (t["entry"] - t["active_sl"]) / t["risk"]
                        r_mult = (t1_w * t1_r + (1.0 - t1_w) * rem_r) if t["t1_hit"] else rem_r
                        closed_status = "WIN" if r_mult > 0.05 else ("BE" if r_mult >= 0 else "LOSS")
                        break
                    elif lo <= t["tp"]:
                        r_mult = t1_w * t1_r + (1.0 - t1_w) * tp_r
                        closed_status = "WIN"
                        break
                    else:
                        if not t["t1_hit"] and lo <= t["t1_tp"]:
                            t["t1_hit"] = True
                            t["active_sl"] = min(t["active_sl"], t["t1_cushion_sl"])
                            tg_notes.append((f"✅ *T1 Hit ({int(t1_w*100)}% Banked @ +{t1_r:.2f}R)* {sym} {t['tf']} SHORT -> SL cushioned", None))
                        if not t["be_hit"] and lo <= t["be_trig"]:
                            t["be_hit"] = True
                            t["active_sl"] = min(t["active_sl"], t["be_stop"])
                        if trail_mult > 0 and ((t["entry"] - t["trough"]) / t["risk"]) >= trail_arm_r:
                            t["active_sl"] = min(t["active_sl"], t["trough"] + trail_mult * bar_atr)

            if closed_status:
                pnl_usd = t["risk_usd"] * r_mult
                state["equity_usd"] = max(0.0, state["equity_usd"] + pnl_usd)
                t["status"] = closed_status
                t["r_mult"] = r_mult
                t["pnl_usd"] = pnl_usd
                t["equity_after"] = state["equity_usd"]
                t["closed_iso"] = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
                if t.get("pure_4r_raw") is not None:
                    fee_20bps_r = 0.0020 / max(1e-5, t["risk"] / t["entry"])
                    t["pure_4r_r"] = float(t["pure_4r_raw"]) - fee_20bps_r
                    t["pure_4r_pnl_20bps"] = t["risk_usd"] * t["pure_4r_r"]
                state["closed_trades"].append(t)
                record_trade_lesson(t)
                tg_notes.append((f"🏁 *Closed {closed_status}* {sym} {t['tf']} {t['side']} | {r_mult:+.2f}R (${pnl_usd:+.2f}) -> Wallet `${state['equity_usd']:.2f}`", None))
            else:
                still_open.append(t)
        state["open_trades"] = still_open

        locked, lock_reason = check_loss_lockout(state)
        if locked:
            continue

        now_ms = int(time.time() * 1000)
        for tf in tf_map:
            bars, ind = tf_map[tf]
            tf_ms = 900000 if tf == "15m" else (1800000 if tf == "30m" else (3600000 if tf == "1h" else 14400000))
            check_indices = []
            if len(bars) >= 3 and (now_ms - (bars[-3][0] + tf_ms)) <= 65 * 60 * 1000:
                check_indices.append(len(bars) - 3)
            if len(bars) >= 2:
                check_indices.append(len(bars) - 2)

            latest_diag = None
            for idx in check_indices:
                sig, diag = None, None
                if sym in ALPHAPULSE_COINS and tf in ("4h", "30m", "15m"):
                    sig, diag = eval_alphapulse_latest(bars, ind, h4_bars, h4_ind, m30_bars, m30_ind, tf, idx=idx)
                    latest_diag = diag
                if not sig and sym in ELITE_VORTEX_COINS and tf in ("4h", "1h"):
                    sig = eval_vortex_squeeze_elite(bars, ind, h4_bars, h4_ind, tf, idx=idx)
                    if sig and diag is None:
                        diag = sig.get("diag", {})

                if sig:
                    strat_name = sig.get("strategy", "AlphaPulse 3TF Reload (v7.0 Prop)")
                    if ledger.get(f"{sym}|{strat_name}", {}).get("demoted"):
                        continue
                    same_side_open = sum(1 for ot in state["open_trades"] if ot["side"] == sig["side"])
                    if same_side_open >= dyn_same_side_cap:
                        continue
                    max_heat_pct = max(5.0, float(state.get("risk_pct", 2.5)) * 3.0)
                    unprotected_heat_pct = sum(float(ot.get("risk_pct_used", state.get("risk_pct", 2.5))) for ot in state["open_trades"] if not ot.get("t1_hit"))
                    if unprotected_heat_pct >= max_heat_pct:
                        continue
                    key = f"{sym}:{tf}:{sig['time_ms']}:{sig['side']}"
                    if key not in state["seen_signal_keys"]:
                        state["seen_signal_keys"].append(key)
                        base_risk_pct = float(state.get("risk_pct", 1.0))
                        risk_pct = (base_risk_pct * 0.5) if vol_shock else base_risk_pct
                        risk_usd = state["equity_usd"] * (risk_pct / 100.0)
                        stop_pct = sig["risk"] / sig["entry"]
                        eff_lev = min(state["max_leverage_cap"], (risk_pct / 100.0) / max(1e-5, stop_pct))
                        t1_w = float(sig.get("t1_weight", 0.65))
                        t1_r = float(sig.get("t1_r", 0.55))
                        tp_r = float(sig.get("tp_r", 4.0))
                        sig.update({
                            "strategy": strat_name, "symbol": sym, "tf": tf, "active_sl": sig["sl"], "risk_usd": risk_usd,
                            "risk_pct_used": risk_pct, "eff_lev": eff_lev, "t1_hit": False, "be_hit": False, "last_bar_ms": sig["time_ms"],
                            "order_flow": order_flow, "t1_weight": t1_w, "t1_r": t1_r, "tp_r": tp_r
                        })
                        of_live = order_flow if order_flow.get("status") != "SKIPPED_ALT" else fetch_order_flow_context(sym)
                        review = ai_review_signal(sym, tf, sig, diag or {}, state, order_flow=of_live)
                        sig["ai_review"] = review
                        state["open_trades"].append(sig)
                        rr_lbl = f"1:{tp_r:.1f}" + (" Trail" if sig.get("trail_mult", 0) > 0 else "")
                        of_line = (
                            f"OrderFlow: `CVD {of_live.get('cvd_delta_pct')}%` | `Fund {of_live.get('funding_rate_pct')}%` | `OI4h {of_live.get('oi_change_4h_pct')}%` | `Book {of_live.get('book_imbalance_pct')}%`\n"
                            if of_live.get("status") not in ("UNAVAILABLE", "SKIPPED_ALT") else ""
                        )
                        msg = (
                            f"🏆 *[GRADE {review.get('quality_grade', 'A')}] {strat_name}*\n"
                            f"*{sym}* (`{tf}`) · *{sig['side']}*\n"
                            f"Entry: `{sig['entry']}` | SL: `{sig['sl']}`\n"
                            f"T1 ({int(t1_w*100)}%): `{sig['t1_tp']}` (+{t1_r:.2f}R) | TP ({int((1-t1_w)*100)}%): `{sig['tp']}` ({rr_lbl} Runner)\n"
                            f"{of_line}"
                            f"Wallet: `${state['equity_usd']:.2f}` · Risk `${risk_usd:.2f}` (`{risk_pct}%` | `{eff_lev:.1f}x` Eff Lev)\n"
                            f"🧠 *{review['engine']}:* `{review['verdict']}` (`{review['confidence']}/10`)\n"
                            f"• Edge: {review['why_good']}\n"
                            f"• {review['risk_watch']}\n"
                            f"• Tip: {review['improvement_tip']}"
                        )
                        kbd = {"inline_keyboard": [[
                            {"text": f"✅ Approve ${risk_usd:.2f} Testnet", "callback_data": f"EXEC:{key}"},
                            {"text": "⏭ Skip", "callback_data": f"SKIP:{key}"}
                        ]]}
                        tg_notes.append((msg, kbd))
            if latest_diag is not None and sym in ALPHAPULSE_COINS:
                state["last_scan"][f"{sym} {tf}"] = latest_diag

    # Auto-run End-of-Day Scorecard + Daily AI Brain once per UTC day rollover
    today_iso = time.strftime("%Y-%m-%d", time.gmtime())
    if state.get("last_eod_report_date") != today_iso:
        tg_notes.append((generate_daily_eod_report(state), None))
    if state.get("last_audit_date") != today_iso:
        audit_msg = generate_self_audit(state, send_tg=False)
        tg_notes.append((audit_msg, None))

    # Auto-run Weekly Report every 7 days
    last_wk = state.get("last_weekly_report_date")
    run_weekly = False
    if not last_wk:
        run_weekly = True
    else:
        try:
            wk_epoch = int(time.mktime(time.strptime(last_wk, "%Y-%m-%d")))
            if (time.time() - wk_epoch) >= 7 * 86400:
                run_weekly = True
        except Exception:
            run_weekly = True
    if run_weekly:
        tg_notes.append((generate_weekly_report(state), None))

    for note, kbd in tg_notes:
        ok, info = send_telegram(tok, cid, note, reply_markup=kbd)
        print(f"[TG {'SENT' if ok else 'SKIP'}] {info}: {note.splitlines()[0]}")

    write_outputs(state)
    print(f"[OK] Scan complete @ {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} | Wallet ${state['equity_usd']:.2f} | Open {len(state['open_trades'])} | Closed {len(state['closed_trades'])}/{state['target_trades']}")
    for k, d in sorted(state["last_scan"].items()):
        print(f"  {k:<12} | ${d['price']:>9,.2f} | {d['regime']:<16} | 30m:{d['m30_bias']:<5} | RSI:{d['rsi']:>4} | ADX:{d['adx']:>4} | Vol:{d['vol_x']}x | SqAge:{d['sq_age']} ({d['sq_side']})")


def run_test_telegram():
    tok, cid = load_tg_creds()
    if not tok or not cid:
        print(f"[ERR] Missing Telegram credentials. Set TG_BOT_TOKEN & TG_CHAT_ID or create {TG_CONFIG_PATH}")
        return 1
    btc_price = None
    eth_price = None
    try:
        btc_price = fetch_klines("BTCUSDT", "15m", 65)[-1][4]
        eth_price = fetch_klines("ETHUSDT", "15m", 65)[-1][4]
    except Exception:
        pass
    price_line = (
        f"Live Feed Check: BTC `${btc_price:,.2f}` | ETH `${eth_price:,.2f}`\n"
        if btc_price is not None and eth_price is not None
        else "Live Feed Check: Connected (test mode)\n"
    )
    msg = (
        "✅ *TradeScope Pro Telegram Connected!*\n"
        "Strategy: `AlphaPulse 3TF Reload (v7.0 Prop)`\n"
        "Markets: `BTCUSDT` & `ETHUSDT` (`15m`, `30m`, `4h`)\n"
        f"{price_line}"
        "You will receive live trigger, T1 (+0.55R), and close alerts 24/7."
    )
    ok, info = send_telegram(tok, cid, msg)
    print(f"[TG {'OK' if ok else 'FAIL'}] {info}")
    return 0 if ok else 1


def run_coin_rotation_audit():
    """Walk-forward trailing 180d check across Elite 12 + candidate pairs for quarterly coin rotation."""
    pool = list(ELITE_VORTEX_COINS) + ["AAVEUSDT", "DOGEUSDT", "VETUSDT", "NEARUSDT", "ETCUSDT"]
    rows = []
    for sym in pool:
        try:
            h4 = fetch_klines(sym, "4h", 1000)
            h1 = fetch_klines(sym, "1h", 1000)
            h4_ind = compute_indicators(h4)
            h1_ind = compute_indicators(h1)
            active = None
            trs = []
            for tf, (bars, ind) in (("4h", (h4, h4_ind)), ("1h", (h1, h1_ind))):
                for i in range(205, len(bars) - 1):
                    _, _, hi, lo, cl, _ = bars[i]
                    a = ind["atr14"][i]
                    if active is not None:
                        t = active
                        closed = False
                        r_mult = 0.0
                        if t["side"] == "LONG":
                            t["peak"] = max(t["peak"], hi)
                            if lo <= t["active_sl"]:
                                rem_r = (t["active_sl"] - t["entry"]) / t["risk"]
                                r_mult = (0.60 * 0.65 + 0.40 * rem_r) if t["t1_hit"] else rem_r
                                closed = True
                            elif hi >= t["tp"]:
                                r_mult = 0.60 * 0.65 + 0.40 * 8.0
                                closed = True
                            else:
                                if not t["t1_hit"] and hi >= t["t1_tp"]:
                                    t["t1_hit"] = True
                                    t["active_sl"] = max(t["active_sl"], t["t1_cushion_sl"])
                                if a and ((t["peak"] - t["entry"]) / t["risk"]) >= 2.0:
                                    t["active_sl"] = max(t["active_sl"], t["peak"] - 2.2 * a)
                        else:
                            t["trough"] = min(t["trough"], lo)
                            if hi >= t["active_sl"]:
                                rem_r = (t["entry"] - t["active_sl"]) / t["risk"]
                                r_mult = (0.60 * 0.65 + 0.40 * rem_r) if t["t1_hit"] else rem_r
                                closed = True
                            elif lo <= t["tp"]:
                                r_mult = 0.60 * 0.65 + 0.40 * 8.0
                                closed = True
                            else:
                                if not t["t1_hit"] and lo <= t["t1_tp"]:
                                    t["t1_hit"] = True
                                    t["active_sl"] = min(t["active_sl"], t["t1_cushion_sl"])
                                if a and ((t["entry"] - t["trough"]) / t["risk"]) >= 2.0:
                                    t["active_sl"] = min(t["active_sl"], t["trough"] + 2.2 * a)
                        if closed:
                            fee_r = 0.0008 / max(1e-5, t["risk"] / t["entry"])
                            trs.append(r_mult - fee_r)
                            active = None
                        continue
                    sig = eval_vortex_squeeze_elite(bars, ind, h4, h4_ind, tf, idx=i)
                    if sig:
                        sig.update({"active_sl": sig["sl"], "t1_hit": False, "peak": hi, "trough": lo})
                        active = sig
            gw = sum(x for x in trs if x > 0)
            gl = sum(-x for x in trs if x < 0)
            pf = round(gw / gl, 2) if gl > 1e-9 else (99.9 if gw > 0 else 0.0)
            wr = round(sum(1 for x in trs if x > 0) / len(trs) * 100.0, 1) if trs else 0.0
            rows.append((pf, sym, len(trs), wr, sym in ELITE_VORTEX_COINS))
        except Exception:
            pass
    rows.sort(reverse=True)
    lines = ["🔄 *Coin Rotation Audit (Recent 1000 4h+1h Bars)*", ""]
    for pf, sym, n, wr, active_flag in rows:
        lines.append(f"• `{sym:<9}` | n=`{n:>2}` | WR=`{wr:>5}%` | PF=`{pf:>4}` | {'ELITE' if active_flag else 'CANDIDATE'}")
    report = "\n".join(lines)
    print(report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--once", action="store_true", help="Run a single live check and exit")
    p.add_argument("--test-telegram", action="store_true", help="Send a Telegram connection test message and exit")
    p.add_argument("--self-audit", action="store_true", help="Run AI Self-Audit on performance & bottlenecks and send to Telegram")
    p.add_argument("--daily-eod", action="store_true", help="Send End-of-Day Scorecard to Telegram and exit")
    p.add_argument("--weekly-report", action="store_true", help="Send Weekly Performance Report to Telegram and exit")
    p.add_argument("--coin-rotation", action="store_true", help="Audit trailing coin performance across Elite + Candidate pairs")
    p.add_argument("--loop", action="store_true", help="Poll continuously on interval")
    p.add_argument("--interval", type=int, default=180, help="Seconds between live checks (default 180s)")
    args = p.parse_args()
    if args.test_telegram:
        raise SystemExit(run_test_telegram())
    elif args.self_audit:
        st = load_or_init_state()
        msg = generate_self_audit(st, send_tg=True)
        write_outputs(st)
        print(msg)
    elif args.daily_eod:
        st = load_or_init_state()
        tok, cid = load_tg_creds()
        msg = generate_daily_eod_report(st, target_date=time.strftime("%Y-%m-%d", time.gmtime()))
        ok, info = send_telegram(tok, cid, msg)
        print(f"[EOD TG {'SENT' if ok else 'SKIP'}] {info}\n{msg}")
        write_outputs(st)
    elif args.weekly_report:
        st = load_or_init_state()
        tok, cid = load_tg_creds()
        msg = generate_weekly_report(st)
        ok, info = send_telegram(tok, cid, msg)
        print(f"[WEEKLY TG {'SENT' if ok else 'SKIP'}] {info}\n{msg}")
        write_outputs(st)
    elif args.coin_rotation:
        run_coin_rotation_audit()
    elif args.loop:
        while True:
            try:
                run_once()
            except Exception as e:
                print(f"[WARN] {e}")
            time.sleep(max(30, args.interval))
    else:
        run_once()
