"""Plain-language 'kab aur kyu profit / loss hua' for every trade and every strategy (added 14 Dec). Works on any closed trade dict (also old ones without a regime tag)."""
import datetime as dt
import regime as RG

CAUSES = {
    "clean_win": "saaf jeet (trade sahi chala, target/smart-exit se kamaya)",
    "trail_win": "trailing/signal exit se profit lock hua",
    "fee_eaten": "gross profit tha par fees ne kha liya",
    "gave_back": "profit me tha par wapas palat gaya (profit lock nahi hua)",
    "never_worked": "entry ke baad bhaav kabhi sahi taraf chala hi nahi (signal fail)",
    "stopped_in_noise": "thoda hila ke stop chhua (market ka shor), phir bhaav sahi taraf gaya",
    "time_stall": "time khatam / kuch nahi hua (stall)",
    "wrong_regime": "galat market me liya (strategy ka style market se mel nahi khata)",
    "other_loss": "normal loss (stop-loss)"}

def _hold(t): return float(t.get("hold_h") or 0)

def trade(t):
    """Returns dict(cause, text, kind) for one CLOSED trade."""
    R = float(t.get("R") or 0); gross = float(t.get("gross_usd") or 0); net = float(t.get("net_usd") or 0); mfe = float(t.get("mfe_R") or 0); mae = float(t.get("mae_R") or 0)
    kinds = [e["kind"] for e in t.get("exits", [])]; oc = t.get("outcome", ""); h = _hold(t); st = t.get("strategy", ""); Rg = t.get("regime") or {}; fitv = RG.fit(st, Rg, t.get("side", 1))
    side = "LONG" if t.get("side") == 1 else "SHORT"; mk = f" Entry ke time market: {Rg['text']}." if Rg.get("text") else ""
    if R > 0:
        if "SIGNAL EXIT" in kinds: cause, w = "trail_win", f"{h:.0f}h me daily signal ne exit diya, {R:+.2f}R."
        elif oc == "SMART EXIT": cause, w = "clean_win", f"Smart-exit ne move poora hone par kamaya ({R:+.2f}R, best {mfe:.1f}R tak gaya)."
        elif "STOP-LOSS" in kinds: cause, w = "trail_win", f"Stop upar khisak chuka tha, usne profit lock kiya ({R:+.2f}R)."
        else: cause, w = "clean_win", f"{oc}: {R:+.2f}R, {h:.0f}h me."
        if fitv == "good": w += " Market ka nature strategy ke mutabik tha."
        return dict(cause=cause, kind="win", text=w + mk)
    if gross > 0 and net <= 0: return dict(cause="fee_eaten", kind="loss", text=f"Gross +${gross:.2f} tha par fees ${t.get('fees_usd', 0):.2f} ne profit kha liya ({R:+.2f}R). Chhota stop/target = fees ka bojh zyada." + mk)
    if oc in ("EXPIRED",) or "EXPIRED" in kinds or (oc == "SMART EXIT" and "stall" in str(t.get("smart_reason", ""))):
        return dict(cause="time_stall", kind="loss", text=f"{h:.0f}h tak trade ne kuch khaas nahi kiya, isliye time/stall par band ({R:+.2f}R)." + mk)
    if "SIGNAL EXIT" in kinds: return dict(cause="other_loss", kind="loss", text=f"Daily signal exit par thoda loss ({R:+.2f}R)." + mk)
    if mfe >= 1.0: return dict(cause="gave_back", kind="loss", text=f"Trade {mfe:.1f}R tak profit me tha, par stop/target ke bina wapas gira aur {R:+.2f}R pe band hua. Ye 'profit wapas dena' hai." + mk)
    if fitv == "bad": return dict(cause="wrong_regime", kind="loss", text=f"{side} trade sahi market me nahi tha ({R:+.2f}R): ye strategy ka style is market (trend/range) ke saath mel nahi khata." + mk)
    if mfe < 0.3: return dict(cause="never_worked", kind="loss", text=f"Entry ke baad bhaav kabhi sahi taraf nahi gaya (best sirf {mfe:.1f}R), seedha stop tak gira ({R:+.2f}R). Signal/entry timing fail." + mk)
    if mae < 1.3 and h < 1.0: return dict(cause="stopped_in_noise", kind="loss", text=f"Bahut jaldi ({h:.1f}h) stop chhu gaya ({R:+.2f}R): market ka shor, stop paas tha." + mk)
    return dict(cause="other_loss", kind="loss", text=f"Stop-loss laga ({R:+.2f}R, {h:.0f}h, best {mfe:.1f}R). Normal loss: har strategy me kuch loss aate hi hain." + mk)

def _stats(ts):
    n = len(ts); R = [t["R"] for t in ts]; w = [r for r in R if r > 0]; l = [r for r in R if r <= 0]; pnl = sum(t.get("pnl_inr", 0) for t in ts)
    return dict(n=n, win=round(len(w) / n * 100, 1) if n else 0, meanR=round(sum(R) / n, 3) if n else 0, sumR=round(sum(R), 2), pnl=round(pnl, 0), pf=round(sum(w) / abs(sum(l)), 2) if l and sum(l) != 0 else None)

def report(closed, name=None):
    """Deep analysis of one strategy (or all): by cause, regime, side, coin, exit type, weekday/hour + best/worst trades and a plain-language summary."""
    ts = [t for t in closed if t.get("R") is not None and (name is None or t.get("strategy") == name)]
    out = dict(name=name, overall=_stats(ts), by_cause={}, by_trend={}, by_vol={}, by_side={}, by_coin={}, by_exit={}, by_hour={}, best=[], worst=[], text="")
    EX = {id(t): (t.get("explain") or trade(t)) for t in ts}            # computed on the fly: old trades are NOT modified
    def grp(key):
        d = {}
        for t in ts: d.setdefault(key(t), []).append(t)
        return {k: _stats(v) for k, v in sorted(d.items(), key=lambda kv: -len(kv[1]))}
    out["by_cause"] = grp(lambda t: EX[id(t)]["cause"]); out["by_trend"] = grp(lambda t: (t.get("regime") or {}).get("trend") or "unknown"); out["by_vol"] = grp(lambda t: (t.get("regime") or {}).get("vol") or "unknown")
    out["by_side"] = grp(lambda t: "LONG" if t.get("side") == 1 else "SHORT"); out["by_coin"] = grp(lambda t: t.get("sym", "BTC")); out["by_exit"] = grp(lambda t: t.get("outcome", "?"))
    def hr(t):
        try: return int((dt.datetime.fromisoformat(t["created"]) + dt.timedelta(hours=5, minutes=30)).hour // 6) * 6
        except Exception: return -1
    out["by_hour"] = {f"{k:02d}-{k + 6:02d} IST": v for k, v in grp(hr).items() if k >= 0}
    s = sorted(ts, key=lambda t: t["R"]); out["worst"] = [dict(id=t["id"], R=t["R"], pnl=t.get("pnl_inr"), why=EX[id(t)]["text"]) for t in s[:5]]; out["best"] = [dict(id=t["id"], R=t["R"], pnl=t.get("pnl_inr"), why=EX[id(t)]["text"]) for t in s[::-1][:5]]
    o = out["overall"]
    if not ts: out["text"] = "Abhi koi closed trade nahi."; return out
    L = [f"{name or 'Sab strategies'}: {o['n']} trade, win {o['win']}%, avg {o['meanR']:+.2f}R, net ₹{o['pnl']:,.0f}."]
    loss = {k: v for k, v in out["by_cause"].items() if k not in ("clean_win", "trail_win")}
    if loss:
        k, v = min(loss.items(), key=lambda kv: kv[1]["pnl"]); L.append(f"Sabse bada nuksan: '{CAUSES.get(k, k)}' ({v['n']} trade, ₹{v['pnl']:,.0f}).")
    win = {k: v for k, v in out["by_cause"].items() if k in ("clean_win", "trail_win")}
    if win: k, v = max(win.items(), key=lambda kv: kv[1]["pnl"]); L.append(f"Kamai ka main source: '{CAUSES.get(k, k)}' ({v['n']} trade, ₹{v['pnl']:+,.0f}).")
    kn = {k: v for k, v in out["by_trend"].items() if k != "unknown" and v["n"] >= 5}
    if len(kn) >= 2:
        b, w = max(kn.items(), key=lambda kv: kv[1]["meanR"]), min(kn.items(), key=lambda kv: kv[1]["meanR"]); nm = {"UP": "uptrend", "DOWN": "downtrend", "RANGE": "sideways"}
        L.append(f"Market ke hisaab se: sabse achha {nm.get(b[0], b[0])} me ({b[1]['meanR']:+.2f}R, {b[1]['n']} trade), sabse kharab {nm.get(w[0], w[0])} me ({w[1]['meanR']:+.2f}R, {w[1]['n']} trade).")
    elif not kn: L.append("Market-regime ka breakdown naye trades se banega (regime tag aaj se lag raha hai).")
    if o["n"] < 30: L.append("⚠️ 30 se kam trade: ye sirf andaaza hai, pakka nateeja nahi.")
    out["text"] = "\n".join(L); return out

def text(P, C, name=None):
    cl = P.get("closed", []); names = [name] if name else sorted({t.get("strategy") for t in cl if t.get("strategy")})
    return "\n\n".join(("🔎 " + (C["strategies"].get(n, {}).get("label", n))) + "\n" + report(cl, n)["text"] for n in names)

INFO = {
 "trend_pullback": ("4H trend ke beech chhoti giravat/chadhav ke baad trend ki taraf wapsi pakadta hai (1H).", "Saaf trend me; sideways ya jhatke wale market me stop hota hai."),
 "session_breakout": ("6 ghante ke tang box ka volume ke saath breakout, active samay me (1H).", "Shaant ke baad asli move me; jhoothe breakout wale din me stop."),
 "bb_rsi_vol": ("Bollinger+RSI+Volume reversal (band hai, backtest me edge nahi mila).", "-"),
 "donchian_trend": ("Daily 20-din ke closing high ka breakout, 10-din low par trailing stop (long-only).", "Lambe trend me; sideways me kai chhote loss."),
 "rsi2_pullback": ("Upar ke trend (200-din average ke upar) me daily RSI2<5 ki tez giravat par buy.", "Trend me dip-buy; girte market me signal nahi aata."),
 "liq_sweep_mss": ("Pichhle high/low ke stop-loss level ka sweep + market structure shift ke baad palat (1H).", "Fake-move ke baad palat me; seedhe chalte trend me galat."),
 "vwap_profile": ("48h volume profile ka value area (VAL/POC/VAH): bahar se wapas andar band hone par POC tak mean-reversion.", "Range/rotation me; breakout wale din me haarta hai."),
 "mtf_confluence": ("Daily + 4H + 1H teeno ek taraf ho tabhi 12h breakout (VWAP ke saath).", "Saaf trending market; timeframe conflict me trade hi nahi leta."),
 "breakout_retest": ("Volume wala breakout, level ka retest hold, phir entry (jhootha breakout rokta hai).", "Mazboot trend me; choppy market me retest fail."),
 "zscore_reversion": ("Bhaav 48h average se 2.5 std door + palti candle: average par wapsi (strong trend me nahi).", "Range me; zor ke trend me 'girta chaaku'."),
 "momentum_accel": ("12h ROC badh raha, volume 1.3x, 4H trend saath, RSI thaka nahi.", "Tez trend me; late entry par reversal me stop."),
 "vol_squeeze": ("Tang Bollinger band ke baad volume + ATR ke saath band se bahar close.", "Shanti ke baad badi move me; jhoothi expansion me stop."),
 "btc_eth_rs": ("ETH/BTC relative strength z-score (correlation tootne par band), sirf ETH.", "Jab ETH-BTC saath chalein par ETH tez/kamzor ho."),
 "tsmom_daily": ("Daily 20-din ka return negative se positive ho to long, wapas negative ho to exit.", "Trending coins me; sideways me whipsaw."),
 "ema_cross_daily": ("Daily EMA10 ne EMA30 ko upar kaata to long, neeche kaate to exit.", "Lambe trend me; sideways me kai chhote loss."),
}


TN = {"UP": "UPTREND", "DOWN": "DOWNTREND", "RANGE": "SIDEWAYS"}

def regime_matrix(closed):
    """{strategy: {trend: stats}} from LIVE trades that carry a regime tag (old trades have none)."""
    out = {}
    for t in closed:
        tr = (t.get("regime") or {}).get("trend")
        if tr and t.get("R") is not None and t.get("strategy"): out.setdefault(t["strategy"], {}).setdefault(tr, []).append(t)
    return {n: {tr: _stats(v) for tr, v in d.items()} for n, d in out.items()}

def advice(closed, labels=None, min_n=15):
    """Plain-language 'which strategy suits which market' - ONLY from live results with at least min_n trades per cell; else it says there is not enough data yet."""
    M = regime_matrix(closed); L = []; lab = lambda n: (labels or {}).get(n, n)
    for tr in ("UP", "DOWN", "RANGE"):
        cells = [(n, d[tr]) for n, d in M.items() if tr in d and d[tr]["n"] >= min_n]
        good = sorted([c for c in cells if c[1]["meanR"] > 0.05], key=lambda c: -c[1]["meanR"]); bad = sorted([c for c in cells if c[1]["meanR"] < -0.10], key=lambda c: c[1]["meanR"])
        n_all = sum(d[tr]["n"] for d in M.values() if tr in d)
        s = f"{TN[tr]}: "
        if not cells: s += f"abhi kam data ({n_all} tagged trade; har strategy ke {min_n}+ chahiye)."
        else:
            if good: s += "achhi chal rahi: " + ", ".join(f"{lab(n)} ({st['meanR']:+.2f}R, {st['n']})" for n, st in good[:4]) + ". "
            if bad: s += "kharab: " + ", ".join(f"{lab(n)} ({st['meanR']:+.2f}R, {st['n']})" for n, st in bad[:4]) + ". "
            if not good and not bad: s += "koi saaf jeet/haar nahi."
        L.append(s)
    return "\n".join(L)
