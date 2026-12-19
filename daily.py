"""Daily-candle strategies (added 14 Dec): donchian_trend and rsi2_pullback. Long-only, small risk, FORWARD TEST of the two V14 backtest candidates.
Honest note: V14 judged these as 'not proven' (alpha t-stat 1.3). Live they use real stops, so they differ a little from the backtest (which only used closing prices)."""
import time, numpy as np, pandas as pd
import engine as E

EXTRA = ("tsmom_daily", "ema_cross_daily")
STRATS = ("donchian_trend", "rsi2_pullback") + EXTRA
_cache = {}

def d1(sym, ttl=3 * 3600):
    """CLOSED daily candles of a coin (the still-running day is dropped). Cached for 3 h: daily bars only change once a day."""
    c = _cache.get(sym)
    if c and time.time() - c[0] < (ttl if len(c[1]) else 600): return c[1]
    try: df = E.candles_sym(sym, "1D", 300)
    except Exception as ex:
        print("daily candles error", sym, type(ex).__name__); _cache[sym] = (time.time(), pd.DataFrame(columns=["ts", "o", "h", "l", "c", "v"])); return _cache[sym][1]
    if len(df) and time.time() * 1000 < float(df.ts.iloc[-1]) + 86400000: df = df.iloc[:-1]       # last bar is today's unfinished candle
    df = df.reset_index(drop=True); _cache[sym] = (time.time(), df); return df

def rsi(c, n=2):
    d = c.diff(); g = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); l = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + g / l.replace(0, 1e-12))

def atr(df, n=14):
    pc = df.c.shift(1); tr = pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1); return tr.rolling(n).mean()

def _ok(env, sc):
    sym = env.get("sym", "BTC"); coins = sc.get("coins") or []
    return (not coins) or sym in coins

def donchian_trend(env, sc):
    if not _ok(env, sc): return None
    sym = env.get("sym", "BTC"); N = int(sc.get("entry_days", 20)); M = int(sc.get("exit_days", 10)); d = d1(sym)
    if len(d) < N + 5: return None
    px = float(env["h1"].c.iloc[env["i"]]); c = d.c; last = float(c.iloc[-1]); hi = float(c.iloc[-N - 1:-1].max())
    if not last > hi: return None                                                         # latest closed day closed above the previous N-day closing high (same rule as the backtest)
    lo = float(d.l.iloc[-M:].min()); risk = px - lo
    if risk <= 0 or risk / px > sc.get("max_stop_pct", 25) / 100: return None
    a = float(atr(d).iloc[-1]); k = 1
    ctx = dict(side_n=1, side="LONG", daily_high_N=round(hi, 6), stop_low_M=round(lo, 6), stop_pct=round(risk / px * 100, 2), atr_pct=round(a / px * 100, 2) if a == a else None, ret20=round((last / float(c.iloc[-N - 1]) - 1) * 100, 1), sym=sym)
    why = (f"{sym} ne kal daily chart par {N} din ka sabse ooncha CLOSE banaya (naya {N}-din ka breakout). Trend-following ka seedha niyam: naya ooncha = trend shuru/jaari, isliye BUY. "
           f"Stop pichhle {M} din ke sabse neeche (${lo:,.4g}) par, aur har naye din ke saath ye stop upar khisakta hai (trailing). Target nahi: jab tak trend chale tab tak rakho. "
           f"Backtest me ye 'pakka' nahi nikla (sirf shuruaati sanket), isliye chhota risk. Aksar kai chhote loss aur kuch bade jeet milte hain.")
    return dict(side=1, entry=px, sl=lo, tp=px + 30 * risk, confirm=px + 0.5 * (a if a == a else risk), risk=risk, mode="fixed", ctx=ctx, why=why)

def rsi2_pullback(env, sc):
    if not _ok(env, sc): return None
    sym = env.get("sym", "BTC"); d = d1(sym); smaN = int(sc.get("sma_days", 200))
    if len(d) < smaN + 5: return None
    c = d.c; r = float(rsi(c, 2).iloc[-1]); sma = float(c.rolling(smaN).mean().iloc[-1]); last = float(c.iloc[-1]); px = float(env["h1"].c.iloc[env["i"]])
    if not (r < sc.get("rsi_max", 5) and last > sma): return None
    a = float(atr(d).iloc[-1])
    if not (a == a) or a <= 0: return None
    risk = sc.get("stop_atr", 3.0) * a
    if risk / px > sc.get("max_stop_pct", 25) / 100: risk = sc.get("max_stop_pct", 25) / 100 * px
    ctx = dict(side_n=1, side="LONG", rsi2=round(r, 1), above_sma200_pct=round((last / sma - 1) * 100, 1), atr_pct=round(a / px * 100, 2), stop_pct=round(risk / px * 100, 2), sym=sym)
    why = (f"{sym} ka bada trend upar hai (bhaav {smaN}-din ki average ke {ctx['above_sma200_pct']:.0f}% upar) lekin kal daily RSI(2) sirf {r:.1f} tha, yaani 2-3 din me tez giravat. "
           f"Upar ke trend me aisi tez giravat aksar jaldi wapas uthti hai (pullback), isliye BUY. Exit: jab RSI(2) 60 se upar jaye (bounce poora), ya {sc.get('expiry_hours', 240) // 24} din baad, ya {sc.get('stop_atr', 3.0)}x ATR stop. "
           f"Backtest me kam drawdown tha par pakka nahi nikla; chhota risk.")
    return dict(side=1, entry=px, sl=px - risk, tp=px + 30 * risk, confirm=px + 0.5 * a, risk=risk, mode="fixed", ctx=ctx, why=why)

def _stop_atr(env, sc, d, px):
    a = float(atr(d).iloc[-1])
    if not (a == a) or a <= 0: return None, None
    risk = min(sc.get("stop_atr", 3.0) * a, sc.get("max_stop_pct", 25) / 100 * px); return a, risk

def tsmom_daily(env, sc):
    """Time-series momentum (V14 family B, test Sharpe 0.62 - NOT proven): long while the 20-day return is positive. Entry only on a fresh flip (<=3 days old)."""
    if not _ok(env, sc): return None
    sym = env.get("sym", "BTC"); N = int(sc.get("lookback_days", 20)); d = d1(sym)
    if len(d) < N + 30: return None
    c = d.c; r = [float(c.iloc[-1 - m] / c.iloc[-1 - m - N] - 1) for m in range(4)]
    if not (r[0] > 0 and min(r[1:]) <= 0): return None
    px = float(env["h1"].c.iloc[env["i"]]); a, risk = _stop_atr(env, sc, d, px)
    if not risk: return None
    ctx = dict(side_n=1, side="LONG", ret20=round(r[0] * 100, 1), atr_pct=round(a / px * 100, 2), stop_pct=round(risk / px * 100, 2), sym=sym)
    why = (f"{sym} ka pichhle {N} din ka return ab positive ({r[0] * 100:+.1f}%) ho gaya (pichhle 3 din me negative ya zero tha): trend upar mud gaya. Time-series momentum ka niyam: jab tak {N}-din ka return positive, hold; negative hone par exit. "
           f"{sc.get('stop_atr', 3.0)}x ATR stop. V14 backtest me ye 'shuruaati sanket' tha, pakka nahi.")
    return dict(side=1, entry=px, sl=px - risk, tp=px + 30 * risk, risk=risk, mode="fixed", ctx=ctx, why=why)

def ema_cross_daily(env, sc):
    """EMA 10/30 daily crossover, long-only (V14 family G, test Sharpe 0.51 - NOT proven)."""
    if not _ok(env, sc): return None
    sym = env.get("sym", "BTC"); d = d1(sym); f, sl_ = int(sc.get("fast", 10)), int(sc.get("slow", 30))
    if len(d) < sl_ + 30: return None
    ef, es = d.c.ewm(span=f, adjust=False).mean(), d.c.ewm(span=sl_, adjust=False).mean(); up = (ef > es).values
    if not (up[-1] and not all(up[-4:-1])): return None
    px = float(env["h1"].c.iloc[env["i"]]); a, risk = _stop_atr(env, sc, d, px)
    if not risk: return None
    ctx = dict(side_n=1, side="LONG", atr_pct=round(a / px * 100, 2), stop_pct=round(risk / px * 100, 2), sym=sym)
    why = (f"{sym} ki daily {f}-din EMA ne {sl_}-din EMA ko upar se kaata (pichhle 3 din me upar nahi thi): trend badalne ka sanket. Exit tab jab {f}-EMA wapas {sl_}-EMA ke neeche aaye. "
           f"{sc.get('stop_atr', 3.0)}x ATR stop. Aksar kai chhote loss aur kuch bade jeet. V14 me pakka nahi nikla.")
    return dict(side=1, entry=px, sl=px - risk, tp=px + 30 * risk, risk=risk, mode="fixed", ctx=ctx, why=why)

def step(P, C, t, px, now, send, apply_exit, finalize):
    """Called every scan for an open daily-strategy trade. donchian: trail the stop to the latest N-day low. rsi2: exit when the daily RSI(2) is back above 60. Returns True if the trade was closed."""
    try:
        d = d1(t.get("sym", "BTC"))
        if len(d) < 30 or t["remaining"] <= 1e-9: return False
        sc = C["strategies"].get(t["strategy"], {})
        if t["strategy"] == "donchian_trend":
            lo = float(d.l.iloc[-int(sc.get("exit_days", 10)):].min())
            if lo > t["sl"] and lo < px: t["sl"] = lo; t["trail"] = round(lo, 8)
            return False
        if t["strategy"] in EXTRA:
            c = d.c
            if t["strategy"] == "tsmom_daily": bad = float(c.iloc[-1] / c.iloc[-1 - int(sc.get("lookback_days", 20))] - 1) <= 0; why_ = "20-din ka return negative ho gaya: momentum khatam"
            else: bad = float(c.ewm(span=int(sc.get("fast", 10)), adjust=False).mean().iloc[-1]) < float(c.ewm(span=int(sc.get("slow", 30)), adjust=False).mean().iloc[-1]); why_ = "fast EMA slow EMA ke neeche gayi: trend khatam"
            if bad:
                frac = t["remaining"]; t["remaining"] = 0; t["smart_reason"] = why_; apply_exit(P, C, t, "SIGNAL EXIT", px, frac, now, send); finalize(P, C, t, now, send); return True
            return False
        r = float(rsi(d.c, 2).iloc[-1])
        if r > sc.get("exit_rsi", 60):
            frac = t["remaining"]; t["remaining"] = 0; t["smart_reason"] = f"daily RSI(2) wapas {r:.0f} (>{sc.get('exit_rsi', 60)}): bounce poora"
            apply_exit(P, C, t, "SIGNAL EXIT", px, frac, now, send); finalize(P, C, t, now, send); return True
    except Exception as ex: print("daily step error", t.get("id"), ex)
    return False
