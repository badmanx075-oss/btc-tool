"""Market nature & movement (added 14 Dec): reads the market the same way every scan and writes ONE label per scan:
TREND (up / down / sideways-range), VOLATILITY (low / normal / high) and BREADTH (how many coins move together). Every new trade is TAGGED with it, so reports can show
'in which kind of market did each strategy win or lose'. It only DESCRIBES; it never blocks or changes a trade."""
import numpy as np, pandas as pd

def _er(c, n):
    c = np.asarray(c, float)
    if len(c) < n + 1: return float("nan")
    w = c[-n - 1:]; path = np.abs(np.diff(w)).sum(); return float(abs(w[-1] - w[0]) / path) if path > 0 else 0.0

def _ema(c, n): return pd.Series(c).ewm(span=n, adjust=False).mean().values

def classify(h1, coins=None):
    """h1: BTC 1H frame (needs c,h,l). coins: {sym: 1H frame} for breadth. Returns the regime dict."""
    breadth_hint = None
    try:
        _n = [(f.c.values[-2] > f.c.values[-26]) for f in (coins or {}).values() if len(f) > 30]; breadth_hint = round(sum(_n) / len(_n) * 100) if len(_n) >= 8 else None
    except Exception: pass
    c = h1.c.values.astype(float); i = len(c) - 2                               # last CLOSED candle
    cc = c[:i + 1]; px = float(cc[-1]); r24 = (px / cc[-25] - 1) * 100 if len(cc) > 25 else 0.0; r7 = (px / cc[-169] - 1) * 100 if len(cc) > 169 else r24
    er1, er4 = _er(cc, 24), _er(cc, 96); e50, e200 = float(_ema(cc, 50)[-1]), float(_ema(cc, 200)[-1]) if len(cc) >= 200 else float(_ema(cc, 50)[-1])
    up_stack, dn_stack = px > e50 > e200, px < e50 < e200
    if er4 >= 0.22 and up_stack: trend = "UP"
    elif er4 >= 0.22 and dn_stack: trend = "DOWN"
    elif er4 >= 0.15 and r7 > 2 and px > e50: trend = "UP"
    elif er4 >= 0.15 and r7 < -2 and px < e50: trend = "DOWN"
    elif breadth_hint is not None and breadth_hint <= 30 and r7 < -2 and px < e50: trend = "DOWN"        # most coins falling together + BTC below its 50h average and down on the week
    elif breadth_hint is not None and breadth_hint >= 70 and r7 > 2 and px > e50: trend = "UP"
    else: trend = "RANGE"
    strength = "strong" if er4 >= 0.35 else "weak" if er4 < 0.22 else "medium"
    pc = np.r_[cc[0], cc[:-1]]; hh, ll = h1.h.values[:i + 1].astype(float), h1.l.values[:i + 1].astype(float)
    tr = np.maximum(hh - ll, np.maximum(np.abs(hh - pc), np.abs(ll - pc))); atrp = pd.Series(tr / cc * 100).rolling(14).mean().dropna().values
    cur = float(atrp[-1]) if len(atrp) else 0.0; pct = float((atrp[-240:] <= cur).mean() * 100) if len(atrp) else 50.0
    vol = "HIGH" if pct >= 80 else "LOW" if pct <= 25 else "NORMAL"
    up_n = tot = 0
    for sy, f in (coins or {}).items():
        try:
            cs = f.c.values.astype(float); j = len(cs) - 2
            if j > 25: tot += 1; up_n += int(cs[j] > cs[j - 24])
        except Exception: pass
    breadth = round(up_n / tot * 100) if tot >= 8 else None
    bt = ("sab coins ek saath upar" if breadth is not None and breadth >= 75 else "zyada coins upar" if breadth is not None and breadth >= 58 else "zyada coins neeche" if breadth is not None and breadth <= 42 else "sab coins ek saath neeche" if breadth is not None and breadth <= 25 else "mixed (sab alag-alag)") if breadth is not None else "n/a"
    tname = {"UP": "UPTREND", "DOWN": "DOWNTREND", "RANGE": "SIDEWAYS (range)"}[trend]
    tip = {"UP": "trend-following (Donchian, Trend Pullback LONG) ko madad; mean-reversion SHORT risky",
           "DOWN": "trend-following SHORT ko madad; LONG / dip-buy risky (girta chaaku mat pakdo)",
           "RANGE": "trend-following me 'whipsaw' (jhoothe breakout) zyada; mean-reversion (BB, RSI) ke liye behtar"}[trend]
    if vol == "HIGH": tip += "; volatility ooncha: stop jaldi chhuta hai, size chhota rakho"
    if vol == "LOW": tip += "; volatility kam: bada move banne se pehle ki shanti ho sakti hai (squeeze)"
    text = f"{tname} ({strength}) | volatility {vol} | breadth {breadth if breadth is not None else 'n/a'}% coins upar ({bt}) | BTC 24h {r24:+.1f}%, 7d {r7:+.1f}%"
    return dict(trend=trend, strength=strength, vol=vol, vol_pct=round(pct), breadth=breadth, breadth_text=bt, er24=round(er1, 2), er96=round(er4, 2), r24=round(r24, 2), r7=round(r7, 2), btc=round(px, 2), text=text, tip=tip)

def update(P, h1, coins, now):
    """Called once per scan. Stores P['regime'] (latest) and P['regime_log'] (one point every ~3 h, for the dashboard)."""
    R = classify(h1, coins); R["ts"] = now.replace(microsecond=0).isoformat(); P["regime"] = R
    lg = P.setdefault("regime_log", [])
    if not lg or (now - __import__("datetime").datetime.fromisoformat(lg[-1]["ts"])).total_seconds() >= 3 * 3600:
        lg.append({k: R[k] for k in ("ts", "trend", "strength", "vol", "breadth", "r24", "btc")}); del lg[:-600]
    return R

def tag(P):
    """Compact copy of the current regime, stored inside each trade at entry/exit."""
    R = P.get("regime") or {}
    return {k: R.get(k) for k in ("trend", "strength", "vol", "breadth", "r24", "text", "ts")} if R else {}

def fit(strategy, R, side=1):
    """Does the market kind suit the strategy's style (and the trade's side)? 'good' / 'bad' / 'neutral' (used for the plain-language explanation)."""
    if not R: return "neutral"
    tr = R.get("trend"); want = "UP" if side == 1 else "DOWN"
    if strategy in ("donchian_trend", "trend_pullback", "session_breakout"):
        return "good" if tr == want else "bad"                   # trend strategies need a trend IN THEIR DIRECTION; range or opposite trend = whipsaw
    if strategy == "bb_rsi_vol": return "good" if tr == "RANGE" else "neutral"
    if strategy == "rsi2_pullback": return "bad" if tr == "DOWN" else "neutral"
    return "neutral"
