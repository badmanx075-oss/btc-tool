"""10 new paper strategies (added 19 Dec) from the user's list + 2 daily ones from the V14 backtest. ALL are UNPROVEN: they start with a small risk and their own wallet and
must earn their place on live paper results. Intraday ones use 1H candles of a short coin list (fees!). No real orders.
Honest note: Order-book, arbitrage, liquidation, CVD and absorption ideas need data a free feed cannot give (no history / no tick data), so they are NOT included."""
import time, datetime as dt, numpy as np, pandas as pd
import engine as E, daily

INTRADAY = ("liq_sweep_mss", "vwap_profile", "mtf_confluence", "breakout_retest", "zscore_reversion", "momentum_accel", "vol_squeeze", "btc_eth_rs")
NAMES = INTRADAY + daily.EXTRA                                   # daily.EXTRA = tsmom_daily, ema_cross_daily

def _ok(env, sc, need=130):
    coins = sc.get("coins") or []
    if coins and env.get("sym", "BTC") not in coins: return False
    h1, i, now = env["h1"], env["i"], env["now"]
    if i < need or env.get("tcls") == "LOW" and sc.get("skip_low", False): return False
    return not (now.timestamp() - (float(h1.ts.iloc[i]) / 1000 + 3600) > 1800)          # candle closed more than 30 min ago: too late

def _ctx(env, k, a, e, **kw):
    now = env["now"]; M = (env["S"].get("market") or {})
    return dict(side_n=k, side="LONG" if k == 1 else "SHORT", hour=now.hour, wd=now.weekday(), atr_pct=round(a / e * 100, 3), tcls=env.get("tcls"), regime=M.get("regime"), funding=float(M.get("funding", 0) or 0), sym=env.get("sym", "BTC"), **kw)

def _pack(env, sc, k, e, stop, a, why, ctx_extra=None, target_r=None, tp=None):
    risk = abs(e - stop); lo, hi = sc.get("stop_min_atr", 0.8) * a, sc.get("stop_max_atr", 3.0) * a; risk = min(max(risk, lo), hi); stop = e - k * risk
    tr = target_r or sc.get("target_r", 2.0); tp = tp if tp is not None else e + k * tr * risk
    if k * (tp - e) < 1.0 * risk: return None                                           # reward smaller than risk: skip
    return dict(side=k, entry=e, sl=stop, tp=tp, risk=risk, mode="fixed", ctx=_ctx(env, k, a, e, **(ctx_extra or {})), why=why)

def _rsi(c, n=14):
    d = pd.Series(c).diff(); g = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); l = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean(); return (100 - 100 / (1 + g / l.replace(0, 1e-12))).values

# ---------------------------------------------------------------- 1. Liquidity sweep + market-structure shift
def liq_sweep_mss(env, sc):
    if not _ok(env, sc): return None
    h1, i = env["h1"], env["i"]; c, o, hi, lo = h1.c.values, h1.o.values, h1.h.values, h1.l.values; a = float(h1.atr.iloc[i]); N = int(sc.get("lookback", 36))
    if not a == a: return None
    for k in (1, -1):
        for j in range(i - 3, i):                                                      # sweep candle within the last 3 candles
            if k == 1:
                lvl = float(lo[j - N:j - 1].min()); swept = lo[j] < lvl - 0.05 * a and c[j] > lvl
                mss_lvl = float(hi[j - 6:j + 1].max()); mss = c[i] > mss_lvl and c[i - 1] <= mss_lvl and j < i; ext = float(lo[j:i + 1].min())
            else:
                lvl = float(hi[j - N:j - 1].max()); swept = hi[j] > lvl + 0.05 * a and c[j] < lvl
                mss_lvl = float(lo[j - 6:j + 1].min()); mss = c[i] < mss_lvl and c[i - 1] >= mss_lvl and j < i; ext = float(hi[j:i + 1].max())
            if not (swept and mss): continue
            e = float(c[i]); stop = ext - k * 0.2 * a; s = "neeche ke" if k == 1 else "upar ke"
            why = (f"Bhaav ne pichhle {N} ghante ke {s} stop-loss wale level (liquidity) ko chhua aur turant wapas aa gaya (sweep), phir {'pichhli chhoti unchai' if k == 1 else 'pichhli chhoti neechai'} ke paar band hua: market structure palat gaya (MSS). "
                   f"Isliye {'BUY' if k == 1 else 'SELL'}. Stop sweep ke extreme ke paas, target 2R. Ye 'fake-move ke baad palat' wala setup hai; sirf concept hai, backtest me pakka nahi.")
            return _pack(env, sc, k, e, stop, a, why, dict(sweep_depth_atr=round(abs(lvl - (lo[j] if k == 1 else hi[j])) / a, 2)))
    return None

# ---------------------------------------------------------------- 2. Value area (volume profile) + VWAP
def _profile(h1, i, n=48, bins=24):
    sl = h1.iloc[i - n + 1:i + 1]; tp = ((sl.h + sl.l + sl.c) / 3).values; v = sl.v.values; lo, hi = float(sl.l.min()), float(sl.h.max())
    if hi <= lo: return None
    edges = np.linspace(lo, hi, bins + 1); idx = np.clip(np.digitize(tp, edges) - 1, 0, bins - 1); vol = np.bincount(idx, weights=v, minlength=bins); poc = int(vol.argmax()); tot = vol.sum(); acc = vol[poc]; L = R = poc
    while acc < 0.7 * tot and (L > 0 or R < bins - 1):
        up = vol[R + 1] if R < bins - 1 else -1; dn = vol[L - 1] if L > 0 else -1
        if up >= dn: R += 1; acc += vol[R]
        else: L -= 1; acc += vol[L]
    mid = lambda b: (edges[b] + edges[b + 1]) / 2
    return float(edges[L]), float(mid(poc)), float(edges[R + 1])

def vwap_profile(env, sc):
    if not _ok(env, sc, 60): return None
    h1, i = env["h1"], env["i"]; c, hi, lo = h1.c.values, h1.h.values, h1.l.values; a = float(h1.atr.iloc[i]); P_ = _profile(h1, i - 1)               # profile of the 48h BEFORE the signal candle
    if not P_ or not a == a: return None
    val, poc, vah = P_; e = float(c[i]); width = vah - val
    if width < 1.0 * a: return None
    for k in (1, -1):
        back_in = (c[i - 1] < val and c[i] > val and c[i] < poc) if k == 1 else (c[i - 1] > vah and c[i] < vah and c[i] > poc)      # was outside the value area, closed back inside = 'acceptance'
        if not back_in: continue
        ext = float(lo[i - 2:i + 1].min()) if k == 1 else float(hi[i - 2:i + 1].max())
        why = (f"Pichhle 48 ghante ka ~70% volume ${val:,.4g} - ${vah:,.4g} ke beech hua (value area, sabse maanya daam). Bhaav is area se {'neeche' if k == 1 else 'upar'} chala gaya tha par ab wapas andar band hua: "
               f"market ne bahar ke daam ko reject kiya. Isliye {'BUY' if k == 1 else 'SELL'}, target POC (${poc:,.4g}, sabse zyada volume ka daam), stop bahar ke extreme ke paas. Mean-reversion jaisa setup; pakka nahi.")
        return _pack(env, sc, k, e, ext - k * 0.2 * a, a, why, dict(val=round(val, 6), poc=round(poc, 6), vah=round(vah, 6)), tp=poc)
    return None

# ---------------------------------------------------------------- 5. Multi-timeframe alignment (daily + 4H + 1H)
def mtf_confluence(env, sc):
    if not _ok(env, sc): return None
    h1, i = env["h1"], env["i"]; sym = env.get("sym", "BTC"); d = daily.d1(sym)
    if len(d) < 60: return None
    c = h1.c.values; hi, lo = h1.h.values, h1.l.values; a = float(h1.atr.iloc[i]); e = float(c[i]); e4, d4 = float(h1.er4.iloc[i]), float(h1.dir4.iloc[i])
    ema50, ema200 = d.c.ewm(span=50, adjust=False).mean().iloc[-1], d.c.ewm(span=200, adjust=False).mean().iloc[-1]; dd = 1 if ema50 > ema200 and d.c.iloc[-1] > ema50 else -1 if ema50 < ema200 and d.c.iloc[-1] < ema50 else 0
    if not a == a or dd == 0 or e4 < sc.get("er_min", 0.25) or d4 != dd: return None
    k = dd; vw = (h1.c * h1.v).iloc[i - 23:i + 1].sum() / max(h1.v.iloc[i - 23:i + 1].sum(), 1e-9)
    lvl = float(hi[i - 12:i].max()) if k == 1 else float(lo[i - 12:i].min())
    if not ((c[i] > lvl and c[i - 1] <= lvl and e > vw) if k == 1 else (c[i] < lvl and c[i - 1] >= lvl and e < vw)): return None
    stop = float(lo[i - 6:i + 1].min()) if k == 1 else float(hi[i - 6:i + 1].max())
    why = (f"Teeno timeframe ek hi taraf: daily chart {'upar' if k == 1 else 'neeche'} (50 vs 200 average), 4H trend {'upar' if k == 1 else 'neeche'} (taakat {e4:.2f}), aur 1H par bhaav pichhle 12 ghante ke {'high ke upar' if k == 1 else 'low ke neeche'} band hua, 24h VWAP ke {'upar' if k == 1 else 'neeche'}. "
           f"Jab bade timeframe ladte nahi, tab trend ke saath {'BUY' if k == 1 else 'SELL'}. 15m/5m data is scan me nahi hai, isliye entry 1H candle par.")
    return _pack(env, sc, k, e, stop - k * 0.2 * a, a, why, dict(er4=round(e4, 3), daily_dir=dd))

# ---------------------------------------------------------------- 9. Breakout + retest
def breakout_retest(env, sc):
    if not _ok(env, sc): return None
    h1, i = env["h1"], env["i"]; c, o, hi, lo, v = h1.c.values, h1.o.values, h1.h.values, h1.l.values, h1.v.values; a = float(h1.atr.iloc[i]); vavg = float(v[i - 48:i].mean())
    if not a == a: return None
    for k in (1, -1):
        for j in range(i - 6, i - 1):                                                  # breakout candle j, retest after it, confirmation now
            lvl = float(hi[j - 30:j - 1].max()) if k == 1 else float(lo[j - 30:j - 1].min())
            brk = (c[j] > lvl + 0.1 * a) if k == 1 else (c[j] < lvl - 0.1 * a)
            if not brk or v[j] < sc.get("vol_mult", 1.3) * vavg: continue
            mid = range(j + 1, i)
            held = all((c[m] > lvl - 0.3 * a) if k == 1 else (c[m] < lvl + 0.3 * a) for m in mid)                       # no close back through the level = no false breakout
            retest = any((lo[m] <= lvl + 0.3 * a) if k == 1 else (hi[m] >= lvl - 0.3 * a) for m in mid)
            conf = (c[i] > lvl + 0.1 * a and c[i] > o[i]) if k == 1 else (c[i] < lvl - 0.1 * a and c[i] < o[i])
            if held and retest and conf:
                e = float(c[i]); ext = float(min(lo[j:i + 1])) if k == 1 else float(max(hi[j:i + 1]))
                why = (f"Bhaav ne ${lvl:,.4g} ({'resistance' if k == 1 else 'support'}) ko volume ({v[j] / vavg:.1f}x) ke saath tod diya, phir wapas us level tak aaya (retest) aur level ne {'support' if k == 1 else 'resistance'} ban kar roka; ab candle trend ki taraf band hui. "
                       f"Naya level hold hua, jhootha breakout nahi laga, isliye {'BUY' if k == 1 else 'SELL'}. Stop ATR ke hisaab se, target 2R.")
                return _pack(env, sc, k, e, ext - k * 0.2 * a, a, why, dict(level=round(lvl, 6), vol_ratio=round(v[j] / vavg, 2)))
    return None

# ---------------------------------------------------------------- 10. Statistical mean reversion (z-score)
def zscore_reversion(env, sc):
    if not _ok(env, sc): return None
    h1, i = env["h1"], env["i"]; c, o = h1.c.values, h1.o.values; a = float(h1.atr.iloc[i]); n = int(sc.get("z_window", 48))
    w = c[i - n + 1:i + 1]; mu, sd = float(w.mean()), float(w.std())
    if not a == a or sd <= 0: return None
    z = (c[i] - mu) / sd; e4 = float(h1.er4.iloc[i]); ap = a / c[i] * 100
    if e4 > sc.get("er_max", 0.30) or ap > sc.get("max_atr_pct", 3.0): return None          # never fight a strong trend / avoid wild volatility
    zt = sc.get("z_entry", 2.5)
    for k in (1, -1):
        if (z <= -zt and c[i] > o[i]) if k == 1 else (z >= zt and c[i] < o[i]):
            why = (f"Bhaav apni 48-ghante ki average se {abs(z):.1f} standard-deviation {'neeche' if k == 1 else 'upar'} chala gaya (normal me ye bahut kam hota hai) aur candle ab wapas {'upar' if k == 1 else 'neeche'} palti. "
                   f"Bade (4H) trend ki taakat kam hai ({e4:.2f}), yaani trend se ladne ka risk kam. Isliye average ki taraf wapsi par {'BUY' if k == 1 else 'SELL'}; target average. Zor se chalte trend me ye loss deta hai, isliye trend filter lagaya.")
            return _pack(env, sc, k, float(c[i]), float(c[i]) - k * 1.5 * a, a, why, dict(z=round(float(z), 2), er4=round(e4, 3)), tp=mu)
    return None

# ---------------------------------------------------------------- 11. Momentum acceleration
def momentum_accel(env, sc):
    if not _ok(env, sc): return None
    h1, i = env["h1"], env["i"]; c, v = h1.c.values, h1.v.values; a = float(h1.atr.iloc[i]); e4 = float(h1.er4.iloc[i]); n = int(sc.get("roc_n", 12))
    if not a == a or e4 < sc.get("er_min", 0.30): return None
    roc, roc3 = c[i] / c[i - n] - 1, c[i - 3] / c[i - 3 - n] - 1; vr = float(v[i - 2:i + 1].mean() / max(v[i - 50:i - 3].mean(), 1e-9)); r = float(_rsi(c[:i + 1])[-1]); dd = float(h1.dir4.iloc[i])
    for k in (1, -1):
        if k * dd > 0 and k * roc > 0.01 and k * (roc - roc3) > 0 and vr >= sc.get("vol_accel", 1.3) and ((r < 75) if k == 1 else (r > 25)):
            e = float(c[i]); why = (f"{n} ghante ka momentum {roc * 100:+.1f}% hai aur teji se badh raha hai (3 candle pehle se zyada), volume pichhle normal se {vr:.1f}x, 4H trend {'upar' if k == 1 else 'neeche'} (taakat {e4:.2f}). "
                                    f"RSI {r:.0f} (thakaan wala 75/25 zone nahi). Teji + volume + trend teeno saath: {'BUY' if k == 1 else 'SELL'}. Exhaustion hone par stop ya 2R target.")
            return _pack(env, sc, k, e, e - k * 1.5 * a, a, why, dict(roc=round(roc * 100, 2), vol_acc=round(vr, 2), rsi=round(r, 1), er4=round(e4, 3)))
    return None

# ---------------------------------------------------------------- 13. Volatility compression -> expansion
def vol_squeeze(env, sc):
    if not _ok(env, sc, 150): return None
    h1, i = env["h1"], env["i"]; c, v, hi, lo = h1.c.values, h1.v.values, h1.h.values, h1.l.values; a = float(h1.atr.iloc[i]); s = pd.Series(c)
    ma, sd = s.rolling(20).mean(), s.rolling(20).std(); bw = (4 * sd / ma).values; cur_prev = bw[i - 1]; pct = float((bw[i - 120:i - 1] <= cur_prev).mean() * 100)
    sq = sum(1 for m in range(i - 7, i) if bw[m] <= np.nanpercentile(bw[i - 120:i - 1], 15)); vr = float(v[i] / max(v[i - 24:i].mean(), 1e-9)); up, dn = float((ma + 2 * sd).iloc[i]), float((ma - 2 * sd).iloc[i]); mid = float(ma.iloc[i])
    if not a == a or sq < 4 or vr < sc.get("vol_mult", 1.3) or float(h1.atr.iloc[i]) < float(h1.atr.iloc[i - 1]): return None          # needs a real squeeze, a volume burst and rising ATR (false-expansion filter)
    for k in (1, -1):
        if (c[i] > up) if k == 1 else (c[i] < dn):
            e = float(c[i]); why = (f"Pichhle ghanto me volatility bahut sikud gayi thi (Bollinger band sabse tang 15% me, {sq}/7 candle) aur ab candle band ke {'upar' if k == 1 else 'neeche'} nikli, volume {vr:.1f}x aur ATR badh raha hai: "
                                    f"shanti ke baad move shuru. Jhoothi expansion rokne ke liye volume + ATR dono dekhe. Isliye {'BUY' if k == 1 else 'SELL'}; stop beech wale band ke paas.")
            return _pack(env, sc, k, e, mid, a, why, dict(squeeze_bars=sq, vol_ratio=round(vr, 2), bw_pct=round(pct)))
    return None

# ---------------------------------------------------------------- 15. ETH vs BTC relative strength (ETH only)
_btc = {}
def _btc_h1():
    t = _btc.get("t", 0)
    if time.time() - t > 600 or "df" not in _btc:
        try: _btc["df"] = E.candles("1H", 300).reset_index(drop=True); _btc["t"] = time.time()
        except Exception as ex: print("btc_eth_rs: btc candles error", type(ex).__name__); _btc["t"] = time.time() - 540; _btc.setdefault("df", None)
    return _btc.get("df")

def btc_eth_rs(env, sc):
    if env.get("sym") != "ETH" or not _ok(env, sc, 200): return None
    h1, i = env["h1"], env["i"]; b = _btc_h1()
    if b is None or len(b) < 250: return None
    m = h1[["ts", "c"]].merge(b[["ts", "c"]], on="ts", suffixes=("_e", "_b")).reset_index(drop=True)
    if len(m) < 200 or m.ts.iloc[-2] != h1.ts.iloc[i]: return None
    j = len(m) - 2; ratio = (m.c_e / m.c_b).values; ret = pd.Series(np.log(ratio)).diff(24).values; z = (ret[j] - np.nanmean(ret[j - 150:j])) / max(np.nanstd(ret[j - 150:j]), 1e-9)
    re, rb = pd.Series(np.log(m.c_e)).diff().values, pd.Series(np.log(m.c_b)).diff().values; corr = float(np.corrcoef(re[j - 47:j + 1], rb[j - 47:j + 1])[0, 1])
    a = float(h1.atr.iloc[i]); e = float(h1.c.iloc[i]); ema = float(h1.c.ewm(span=50, adjust=False).mean().iloc[i]); bd = float(m.c_b.iloc[j] / m.c_b.iloc[j - 24] - 1)
    if not a == a or corr < sc.get("min_corr", 0.5): return None                          # correlation broke down: the ratio signal is not trusted
    for k in (1, -1):
        if (z >= sc.get("z_entry", 1.5) and e > ema and bd > -0.03) if k == 1 else (z <= -sc.get("z_entry", 1.5) and e < ema and bd < 0.03):
            why = (f"ETH/BTC ka 24h relative performance {z:+.1f} standard-deviation par hai: ETH BTC se {'tez upar' if k == 1 else 'kamzor'} chal raha hai (correlation {corr:.2f}, yaani dono abhi bhi saath chal rahe hain, rishta toota nahi). "
                   f"ETH apne 50h average ke {'upar' if k == 1 else 'neeche'} hai. Isliye ETH me {'BUY' if k == 1 else 'SELL'} (momentum jaari rehne ka daanv). Correlation toote to ye signal band.")
            return _pack(env, sc, k, e, e - k * 1.5 * a, a, why, dict(rs_z=round(float(z), 2), corr=round(corr, 2), btc24=round(bd * 100, 2)))
    return None

SIGNALS = {n: globals()[n] for n in INTRADAY}
