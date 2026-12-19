"""Strategy registry. To add a strategy: write signal(env, cfg) -> dict | None, register it in SIGNALS, add its block in config.json."""
import datetime as dt
import backtest_v4 as W4, methods as MT

HIN = {"price near range low": "bhaav range ke sabse neeche (support ke paas) hai", "price near range high": "bhaav range ke upar (resistance ke paas) hai",
       "failed breakdown / liquidity sweep": "neeche tootne ki koshish fail hui (stop-loss hunt jaisa) aur bhaav wapas upar aaya",
       "failed breakout / sweep of highs": "upar nikalne ki koshish fail hui aur bhaav wapas neeche aaya",
       "higher low forming": "naya higher-low ban raha hai (bikri ka dabav ghat raha hai)", "lower high forming": "naya lower-high ban raha hai (kharidari kamzor)",
       "selling volume fading": "bechne wala volume ghat raha hai", "buying volume fading": "kharidne wala volume ghat raha hai",
       "volatility compression": "volatility sikud rahi hai (badi move se pehle ki shaanti)", "momentum turning up": "momentum upar mudne laga hai", "momentum turning down": "momentum neeche mudne laga hai",
       "price not at range edge (mid-range risk)": "bhaav range ke beech mein hai (risk zyada)", "no sweep of prior lows": "pichle lows ka sweep nahi hua", "no sweep of prior highs": "pichle highs ka sweep nahi hua",
       "no higher low yet": "higher-low abhi nahi bana", "no lower high yet": "lower-high abhi nahi bana", "selling volume not fading": "bechne ka volume abhi ghata nahi", "buying volume not fading": "kharidne ka volume abhi ghata nahi",
       "no compression": "volatility sikudi nahi", "momentum not turning": "momentum abhi palta nahi", "higher-timeframe regime against setup": "bade timeframe ka trend setup ke khilaaf hai"}
hin = lambda xs: [HIN.get(x, x) for x in xs]

def feat(h1, i, k):
    c = k * h1.c.values; hi = h1.h.values if k == 1 else -h1.l.values; a = float(h1.atr.iloc[i]); ts = dt.datetime.fromtimestamp(float(h1.ts.iloc[i]) / 1000, dt.timezone.utc)
    return dict(er4=round(float(h1.er4.iloc[i]), 3), atr_pct=round(a / float(h1.c.iloc[i]) * 100, 3), depth=round((float(hi[i - 23:i + 1].max()) - float(c[i])) / a, 2), hour=ts.hour, wd=ts.weekday())

def trend_pullback(env, sc):
    h1, i = env["h1"], env["i"]; Sg = {n: [] for n in ("trend_pullback", "breakout_retest", "squeeze_breakout", "slow_trend")}
    W4.side_sigs(h1, 1, Sg, i, i + 1); W4.side_sigs(h1, -1, Sg, i, i + 1)
    if not Sg["trend_pullback"]: return None
    k = Sg["trend_pullback"][0][1]; e = float(h1.c.iloc[i]); risk = sc["stop_atr"] * float(h1.atr.iloc[i]); M = env["S"].get("market") or {}
    ctx = dict(feat(h1, i, k), side_n=k, side="LONG" if k == 1 else "SHORT", funding=float(M.get("funding", 0)), regime=M.get("regime")); up = k == 1
    why = (f"Bade (4H) chart pe {env.get('sym', 'BTC')} ka trend {'upar' if up else 'neeche'} hai (taakat {ctx['er4']:.2f}, kam se kam 0.30 chahiye thi). Us trend ke beech bhaav thoda {'neeche gira' if up else 'upar chadha'} "
           f"({ctx['depth']:.1f} ATR ki halchal) aur ab trend ki taraf palat raha hai (pichli 1H candle trend ke saath band hui). Isliye trend ke saath {'BUY' if up else 'SELL'} liya. "
           f"Stop-loss {sc['stop_atr']}×ATR door rakha taaki chhoti uthal-puthal se na toote, target risk ka {sc['target_r']} guna. Backtest mein har 3 mein ~2 trade harte hain, isliye loss normal hai.")
    return dict(side=k, entry=e, sl=e - k * risk, tp=e + k * sc["target_r"] * risk, risk=risk, mode="fixed", ctx=ctx, why=why)

def early_signal(env, sc):
    r = env.get("scan")
    if not r or not r["signal"].startswith("EARLY") or r["score"] < sc["min_score"]: return None
    k = 1 if r["side"] == "LONG" else -1; e = float(r["entry"]); risk = abs(e - r["sl"])
    if risk <= 0: return None
    now, M, h1 = env["now"], env["S"].get("market") or {}, env["h1"]; a = float(h1.atr.iloc[-2] / h1.c.iloc[-2] * 100)
    ctx = dict(score=r["score"], regime=r["regime"], side_n=k, side=r["side"], hour=now.hour, wd=now.weekday(), funding=float(M.get("funding", 0)), atr_pct=round(a, 3))
    why = (f"Bhaav range ke {'neeche (support)' if k == 1 else 'upar (resistance)'} ke paas tha aur ye cheezein ek saath mili: " + "; ".join(hin(r["pro"])) + f". Setup score {r['score']}/100 (kam se kam {sc['min_score']} chahiye). "
           + ("Kamzor pehlu: " + "; ".join(hin(r["con"][:2])) + ". " if r["con"] else "") + "Ye 'early' signal hai (palatne se pehle pakadne ki koshish), isliye risk kam rakha aur aadha profit T1 par book hota hai. Iska pichla backtest record negative tha, to ise experiment samjho.")
    return dict(side=k, entry=e, sl=float(r["sl"]), t1=float(r["t1"]), t2=float(r["t2"]), t3=float(r["t3"]), tp=float(r["t2"]), confirm=float(r["confirm"]), risk=risk, mode="staged", ctx=ctx, why=why)

def session_breakout(env, sc):
    """Breakout of a tight 6h box, only inside an active time window, with volume + 4H trend not against it. Fixed target (2R). Experimental."""
    h1, i, now = env["h1"], env["i"], env["now"]; n = int(sc.get("box_hours", 6))
    if i < 60 or env.get("tcls") == "LOW": return None
    ts = float(h1.ts.iloc[i]) / 1000
    if now.timestamp() - (ts + 3600) > 1800: return None                      # candle closed >30 min ago: too late to enter
    a = float(h1.atr.iloc[i]); c, o, hi, lo = h1.c.values, h1.o.values, h1.h.values, h1.l.values
    bh, bl = float(hi[i - n:i].max()), float(lo[i - n:i].min())
    if not (a == a) or (bh - bl) > 2.5 * a: return None                       # box must be tight (compression)
    vr = float(h1.v.iloc[i] / max(h1.v.iloc[i - 24:i].mean(), 1e-9)); rngc = max(hi[i] - lo[i], 1e-9)
    for k in (1, -1):
        brk = (c[i] > bh + 0.1 * a) if k == 1 else (c[i] < bl - 0.1 * a)
        strong = ((c[i] - lo[i]) / rngc >= 0.7) if k == 1 else ((hi[i] - c[i]) / rngc >= 0.7)
        if not (brk and strong and vr >= sc.get("vol_mult", 1.3) and float(h1.dir4.iloc[i]) * k >= 0): continue
        e = float(c[i]); stop = (bl - 0.2 * a) if k == 1 else (bh + 0.2 * a); risk = min(max(abs(e - stop), sc.get("stop_min_atr", 1.0) * a), sc.get("stop_max_atr", 2.5) * a)
        ctx = dict(side_n=k, side="LONG" if k == 1 else "SHORT", hour=now.hour, wd=now.weekday(), atr_pct=round(a / e * 100, 3), vol_ratio=round(vr, 2), box_atr=round((bh - bl) / a, 2), tcls=env.get("tcls"),
                   regime=(env["S"].get("market") or {}).get("regime"), funding=float((env["S"].get("market") or {}).get("funding", 0)))
        why = (f"Pichle {n} ghante bhaav ek tang box mein ({ctx['box_atr']:.1f} ATR) ghoom raha tha. Ab 1H candle ne box ke {'upar' if k == 1 else 'neeche'} mazboot band di, volume normal ka {vr:.1f} guna tha, "
               f"aur bade (4H) trend ne iska virodh nahi kiya. {'Active samay' if env.get('tcls') == 'HIGH' else 'Theek-thaak samay'} mein breakout hone se follow-through ki sambhavna behtar hoti hai. Isliye {'BUY' if k == 1 else 'SELL'} liya. "
               f"Stop box ke doosri taraf, target {sc.get('target_r', 2)}R. Ye experimental hai: backtest se pehle isse sabit nahi maana jaata.")
        return dict(side=k, entry=e, sl=e - k * risk, tp=e + k * sc.get("target_r", 2.0) * risk, confirm=e + k * 0.5 * a, risk=risk, mode="fixed", ctx=ctx, why=why)
    return None

def confluence(env, sc):
    """Trades only when several independent methods (trend, structure, candlesticks, S/R, momentum, bands, volume) agree. Experimental."""
    h1, i, now = env["h1"], env["i"], env["now"]
    if env.get("tcls") == "LOW" and sc.get("skip_low", False): return None
    if now.timestamp() - (float(h1.ts.iloc[i]) / 1000 + 3600) > 1800: return None              # candle closed >30 min ago: too late
    I = env.get("mI") or MT.prepare(h1.reset_index(drop=True)); res = MT.consensus(MT.votes(I, i), int(sc.get("need", 4)), sc.get("net_min", 35))
    if res["verdict"] == "WAIT": return None
    k = 1 if res["verdict"] == "LONG" else -1; a = float(I["atr"][i]); e = float(I["c"][i]); piv = MT._last_pivots(I, i, I["sl"] if k == 1 else I["sh"], 1)
    stop = (float(piv[0]) - 0.2 * a * k) if len(piv) else e - k * 2 * a; risk = min(max(abs(e - stop), sc.get("stop_min_atr", 1.2) * a), sc.get("stop_max_atr", 3.0) * a)
    agree = [v for v in res["votes"] if v["dir"] == k]; ctx = dict(side_n=k, side=res["verdict"], hour=now.hour, wd=now.weekday(), atr_pct=round(a / e * 100, 3), net=res["net"], agree=len(agree), tcls=env.get("tcls"),
                                                                    regime=(env["S"].get("market") or {}).get("regime"), funding=float((env["S"].get("market") or {}).get("funding", 0)), methods=[v["key"] for v in agree])
    why = (f"{len(agree)} alag-alag tareeke ek hi taraf ({'BUY' if k == 1 else 'SELL'}) bol rahe the (net score {res['net']:+.0f}): " + "; ".join(f"{v['name']}: {v['why']}" for v in agree)
           + f". Stop aakhri swing ke us paar, target {sc.get('target_r', 2)}R. Ye experimental hai: backtest (V9) se pehle isse sabit nahi maana jaata.")
    return dict(side=k, entry=e, sl=e - k * risk, tp=e + k * sc.get("target_r", 2.0) * risk, confirm=e + k * 0.5 * a, risk=risk, mode="fixed", ctx=ctx, why=why)

def analog_edge(env, sc):
    """Nearest-neighbour ('analog') engine: trades only when the engine finds a clear, statistically supported lean at the 4h horizon
    AND (live) the engine passed its own unseen-data check. Disabled by default until backtest V11 shows a real edge."""
    h1, i, now = env["h1"], env["i"], env["now"]
    A = env.get("analog") or (env["S"].get("analog") or {})
    if now.timestamp() - (float(h1.ts.iloc[i]) / 1000 + 3600) > 1800: return None              # candle closed >30 min ago: too late
    if A.get("signal") not in ("LONG", "SHORT"): return None
    if sc.get("require_validated", True) and not A.get("validated"): return None
    k = 1 if A["signal"] == "LONG" else -1; I = env.get("mI") or MT.prepare(h1.reset_index(drop=True)); a = float(I["atr"][i]); e = float(I["c"][i])
    risk = max(sc.get("stop_atr", 1.5) * a, e * 0.005)
    ctx = dict(side_n=k, side=A["signal"], hour=now.hour, wd=now.weekday(), atr_pct=round(a / e * 100, 3), p4=A.get("p4"), tcls=env.get("tcls"), regime=(env["S"].get("market") or {}).get("regime"), funding=float((env["S"].get("market") or {}).get("funding", 0)))
    why = (f"Analog engine: pichhle saal ki sabse milti-julti 150 halat mein se {A.get('p4', 0) * 100:.0f}% mein agle 4 ghante mein bhaav upar gaya, jo normal se saaf alag hai, isliye {'BUY' if k == 1 else 'SELL'}. "
           f"Stop 1.5 ATR, target {sc.get('target_r', 1.5)}R. Ye experimental hai: backtest V11 se pehle isse sabit nahi maana jaata.")
    return dict(side=k, entry=e, sl=e - k * risk, tp=e + k * sc.get("target_r", 1.5) * risk, confirm=e + k * 0.5 * a, risk=risk, mode="fixed", ctx=ctx, why=why)

def bb_rsi_vol(env, sc):
    """Bollinger + RSI + volume reversion (experimental, added 10 Nov). All THREE must agree on a CLOSED 1H candle:
    LONG : price pierced the lower Bollinger band AND RSI is oversold AND volume is well above normal (selling climax) AND the candle closed up (bounce).
    SHORT: mirror image at the upper band / overbought. Skips fading a STRONG 4H trend (a band touch in a strong trend is usually continuation, not reversal).
    Stop just beyond the spike extreme, fixed target. Works on every coin."""
    h1, i, now = env["h1"], env["i"], env["now"]; n = int(sc.get("bb_len", 20)); m = float(sc.get("bb_mult", 2.0)); rl = int(sc.get("rsi_len", 14))
    if i < max(n, rl) + 30 or env.get("tcls") == "LOW" and sc.get("skip_low", False): return None
    if now.timestamp() - (float(h1.ts.iloc[i]) / 1000 + 3600) > 1800: return None              # candle closed >30 min ago: too late
    c, o, hi, lo, v = h1.c.values, h1.o.values, h1.h.values, h1.l.values, h1.v.values; a = float(h1.atr.iloc[i])
    if not (a == a) or a <= 0: return None
    w = c[i - n + 1:i + 1]; mid = float(w.mean()); sd = float(w.std()); up, dn = mid + m * sd, mid - m * sd
    d = h1.c.diff().iloc[:i + 1]; g = d.clip(lower=0).ewm(alpha=1 / rl, adjust=False).mean().iloc[-1]; l_ = (-d.clip(upper=0)).ewm(alpha=1 / rl, adjust=False).mean().iloc[-1]
    rsi = 100.0 if l_ == 0 else 100 - 100 / (1 + g / l_); vr = float(v[i] / max(v[i - 24:i].mean(), 1e-12)); rng = max(hi[i] - lo[i], 1e-12)
    os_, ob_, vm = sc.get("rsi_os", 30), sc.get("rsi_ob", 70), sc.get("vol_mult", 1.5)
    for k in (1, -1):
        band = (lo[i] <= dn) if k == 1 else (hi[i] >= up); rs_ok = (rsi <= os_) if k == 1 else (rsi >= ob_); bounce = (c[i] > o[i]) if k == 1 else (c[i] < o[i])
        if not (band and rs_ok and vr >= vm and bounce): continue
        er4, d4 = float(h1.er4.iloc[i]), float(h1.dir4.iloc[i])
        if sc.get("trend_guard", True) and er4 == er4 and er4 >= sc.get("guard_er", 0.5) and d4 * k < 0: continue      # strong 4H trend against the reversal: do not fade it
        e = float(c[i]); ext = float(min(lo[i], lo[i - 1]) if k == 1 else max(hi[i], hi[i - 1])); stop = ext - k * 0.3 * a
        risk = min(max(abs(e - stop), sc.get("stop_min_atr", 0.8) * a), sc.get("stop_max_atr", 2.0) * a); M = env["S"].get("market") or {}
        ctx = dict(side_n=k, side="LONG" if k == 1 else "SHORT", hour=now.hour, wd=now.weekday(), atr_pct=round(a / e * 100, 3), rsi=round(float(rsi), 1), vol_ratio=round(vr, 2),
                   bb_pct=round(float((c[i] - dn) / max(up - dn, 1e-12) * 100), 1), er4=round(er4, 3) if er4 == er4 else None, tcls=env.get("tcls"), regime=M.get("regime"), funding=float(M.get("funding", 0)))
        why = (f"Bhaav ne {'neeche' if k == 1 else 'upar'} wale Bollinger band ko chhua/tod diya, RSI {rsi:.0f} ({'oversold, 30 ke neeche' if k == 1 else 'overbought, 70 ke upar'}) hai, aur volume normal ka {vr:.1f} guna tha "
               f"(bhagdad jaisi bikri/kharidari). Candle ulta band hui ({'upar' if k == 1 else 'neeche'}), yaani palatne ke shuruaati sanket. Teeno shartein ek saath mili, isliye {'BUY' if k == 1 else 'SELL'} liya. "
               f"Stop spike ke extreme ke us paar, target {sc.get('target_r', 1.5)}R. Ye experimental hai: backtest se pehle isse sabit nahi maana jaata, aur mean-reversion strong trend me aksar harta hai.")
        return dict(side=k, entry=e, sl=e - k * risk, tp=e + k * sc.get("target_r", 1.5) * risk, confirm=e + k * 0.5 * a, risk=risk, mode="fixed", ctx=ctx, why=why)
    return None

import daily as _daily
import newstrats as _ns
SIGNALS = {**_ns.SIGNALS, "tsmom_daily": _daily.tsmom_daily, "ema_cross_daily": _daily.ema_cross_daily, "donchian_trend": _daily.donchian_trend, "rsi2_pullback": _daily.rsi2_pullback, "trend_pullback": trend_pullback, "early_signal": early_signal, "session_breakout": session_breakout, "confluence": confluence, "analog_edge": analog_edge, "bb_rsi_vol": bb_rsi_vol}
