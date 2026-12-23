"""Paper trading engine: virtual wallet with ledger, strategy registry, staged exits, remarks + feedback. NO real orders are ever placed.
Rules live in config.json (settings), strategies.py (entries) and lifecycle.py (exits)."""
import datetime as dt, requests, time
import universe, fmt, gate, regime, explain, daily, newstrats, router
import moveradar as MR, methods as MT, timing as TM, confirm as CF, engine as E, backtest_v4 as W4, learn, config, wallet, lifecycle, advisor, review, strategies as ST
from config import inr

FX_DEFAULT = 88.0

def fx(P):
    try: P["fx"] = float(requests.get("https://open.er-api.com/v6/latest/USD", timeout=10).json()["rates"]["INR"])
    except Exception: pass
    return P.get("fx", FX_DEFAULT)

iso = lambda now: now.isoformat(timespec="seconds")
def jlog(P, now, kind, text): P["journal"].append(dict(ts=iso(now), kind=kind, text=text)); del P["journal"][:-500]
def ev(t, now, typ, price, note=""): t["events"].append(dict(ts=iso(now), type=typ, price=config.rp(price), note=note))
def order(P, now, tid, act, qty, price, note): P["orders"].append(dict(ts=iso(now), order_id=tid, action=act, qty_btc=round(float(qty), 6), price=config.rp(price), note=note)); del P["orders"][:-300]

def radar(h1, i):  # live checklist for trend_pullback: how close are we to a trade?
    out = {}
    for k, name in ((1, "LONG"), (-1, "SHORT")):
        c, o = k * h1.c.values, k * h1.o.values; hi, lo = (h1.h.values, h1.l.values) if k == 1 else (-h1.l.values, -h1.h.values)
        a = float(h1.atr.iloc[i]); hh, ll = float(hi[i - 23:i + 1].max()), float(lo[i - 23:i + 1].min())
        d4, e4 = float(h1.dir4.iloc[i]) * k, float(h1.er4.iloc[i]); dep = (hh - float(c[i])) / a; intact = bool(c[i] > ll + 0.5 * a); bounce = bool(c[i] > o[i])
        out[name] = [[f"4H trend {'up' if k == 1 else 'down'}", bool(d4 > 0 and e4 > 0.3), f"strength {e4:.2f}, needs above 0.30"],
                     ["Pullback from recent extreme", bool(dep >= 1.5), f"{dep:.1f} ATR, needs 1.5 or more"],
                     ["Pullback not broken", intact, "price holds above recent swing" if intact else "price broke the recent swing"],
                     ["Bounce candle", bounce, "last 1H candle closed with the trend" if bounce else "last 1H candle closed against the trend"]]
    return out

def coin_text(S):
    """Indication of every coin (BTC / ETH / SOL) in one message."""
    P = S.get("paper") or {}; L = ["🪙 INDICATION (BTC / ETH / SOL)"]
    rows = [("BTC", S.get("last_price"), P.get("methods"), P.get("radar"))] + [(k, v.get("price"), v.get("methods"), v.get("radar")) for k, v in (P.get("coins") or {}).items()]
    for sy, px, m, r in rows:
        if not m or not m.get("votes"): L.append(f"{sy}: data abhi nahi"); continue
        rd = " | ".join(f"{'BUY' if s == 'LONG' else 'SELL'} {sum(c[1] for c in r[s])}/4" for s in ("LONG", "SHORT")) if r else "-"
        op = [t for t in positions(P) if SY(t) == sy]
        L.append(f"{sy} ${px:,.{0 if (px or 0) >= 1000 else 2}f}: tareeke {m['verdict']} (LONG {m['long']} / SHORT {m['short']} of {m['total']}, net {m['net']:+.0f}) | setup radar {rd}" + (f" | open: {', '.join(t['id'] for t in op)}" if op else ""))
    L.append("Ye jaankari hai, guarantee nahi. Trade tool tabhi kholta hai jab uski shartein poori hon.")
    return "\n".join(L)

def perps_text(S, top=8):
    """/perps: strongest BUY and SELL indications across ALL perpetuals (7-method vote), from the last scan."""
    U = (S.get("universe") or {}); rows = [r for r in U.get("rows", []) if r.get("verdict")]
    if not rows: return "🌐 Perpetuals ka indication abhi nahi bana (naya scan chalne ke baad aayega)."
    buy = sorted([r for r in rows if r["verdict"] == "LONG"], key=lambda r: -r["net"])[:top]; sell = sorted([r for r in rows if r["verdict"] == "SHORT"], key=lambda r: r["net"])[:top]
    f = lambda r: f"{r['sym']} ${config.pf(r['px'])} ({r['chg']:+.1f}% 24h) net {r['net']:+.0f} | LONG {r['long']}/SHORT {r['short']} of {r['total']} | radar B{r['rb']}/4 S{r['rs']}/4"
    L = [f"🌐 SAARE PERPETUALS ({U.get('n_data', 0)} coins ka data, {U.get('n_listed', 0)} listed)", "🟢 BUY ki taraf: " + ("" if buy else "koi nahi")] + [f(r) for r in buy] + ["🔴 SELL ki taraf: " + ("" if sell else "koi nahi")] + [f(r) for r in sell]
    L.append("Ye jaankari hai, guarantee nahi. Trade tabhi khulta hai jab strategy ki shartein poori hon.")
    return "\n".join(L)

def digest(P, C, now, send):
    """Every `schedule.digest_hours` hours: all OPEN trades grouped by strategy with buy price, live price, P/L (profit shown green). Silent when nothing is open."""
    hrs = C.get("schedule", {}).get("digest_hours", 3); ops = [t for t in positions(P) if not t.get("closed")]
    last = P.get("last_digest")
    if not hrs or not ops: return
    if last and (now - dt.datetime.fromisoformat(last)).total_seconds() < hrs * 3600: return
    P["last_digest"] = iso(now); g = {}
    for t in ops: g.setdefault(fmt.strat_name(t), []).append(t)
    L = [f"📈 OPEN TRADES UPDATE  🕒 {config.ist(now, C)} IST"]; tot = 0.0
    for name, ts in sorted(g.items()):
        L.append(f"\n🧠 {name} ({len(ts)} trade)")
        for t in ts:
            px = P.get("last_px_btc") if SY(t) == "BTC" else (t.get("last_px") or t["entry"]); px = px or t["entry"]; inr_, R = fmt.live_pl(t, px); tot += inr_
            L.append(f"• {SY(t)} {'BUY' if t['side'] == 1 else 'SELL'} | buy ${config.pf(t['entry'])} → live ${config.pf(px)} | {'🟢' if inr_ >= 0 else '🔴'} {'+' if inr_ >= 0 else '-'}{inr(abs(inr_))} ({R:+.2f}R) | {t['id']}")
    Wl = P["wallet"]; L.append(f"\n🌐 Market: {(P.get('regime') or {}).get('text', 'n/a')}"); L.append(f"\n{'🟢' if tot >= 0 else '🔴'} Open P/L total {'+' if tot >= 0 else '-'}{inr(abs(tot))} | equity {inr(Wl['cash'] + Wl['margin'])}")
    send("\n".join(L), cat="digest")

def radar_line(P):
    r = P.get("radar")
    return "Setup radar: " + " | ".join(f"{'BUY' if s == 'LONG' else 'SELL'} {sum(c[1] for c in r[s])}/4" for s in ("LONG", "SHORT")) if r else "Setup radar: not computed yet"

def D(t): return config.pdec(t.get("entry"))          # price decimals by size: BTC/ETH whole dollars, SOL 2, DOGE 4, PEPE 6
def SY(t): return t.get("sym", "BTC")
def positions(P): return [t for t in (P.get("pos") or {}).values() if t]

def tpx(t, lp):   # current price of the coin this trade is in (BTC uses the live BTC price, ETH/SOL use the price saved at the last scan)
    return lp if SY(t) == "BTC" else (t.get("last_px") or t["entry"])

def unreal_inr(P, px):
    return sum((tpx(t, px) - t["entry"]) * t["side"] * t["qty"] * t["remaining"] * t["fx"] for t in positions(P))

def status_text(S):
    P, lp, M = S.get("paper") or {}, S.get("last_price"), S.get("market") or {}; Wl = P.get("wallet") or {}; eq = Wl.get("cash", 0) + Wl.get("margin", 0)
    L = [f"BTC: ${config.pf(lp)}" if lp else "BTC: n/a", f"Regime: {M.get('regime', '-')}", f"Wallet equity {inr(eq)} ({(eq / Wl.get('start', eq or 1) - 1) * 100:+.1f}% since start) | free {inr(Wl.get('cash', 0))} | in trades {inr(Wl.get('margin', 0))}",
         f"Trades closed: {len(P.get('closed', []))}"]
    for t in positions(P):
        if lp: L.append(f"Open {t['id']} ({t['label']}): {(tpx(t, lp) - t['entry']) * t['side'] / t['risk']:+.2f}R | stop ${t['sl']:,.{D(t)}f} | target ${t['tp']:,.{D(t)}f}")
    if not positions(P): L += ["Open trades: none", radar_line(P)]
    return "\n".join(L)

def weekly_text(P, now):
    cut = iso(now - dt.timedelta(days=7)); wk = [t for t in P.get("closed", []) if t.get("closed", "") >= cut]; w = sum(t["R"] > 0 for t in wk); pnl = sum(t.get("pnl_inr", 0) for t in wk)
    Wl = P.get("wallet") or {}; eq = Wl.get("cash", 0) + Wl.get("margin", 0)
    return (f"📅 WEEKLY REVIEW (paper wallet)\nTrades closed: {len(wk)} | wins {w} | losses {len(wk) - w}\nNet: {'+' if pnl >= 0 else '-'}{inr(abs(pnl))} ({sum(t['R'] for t in wk):+.2f}R)\n"
            f"Equity: {inr(eq)} ({(eq / Wl.get('start', eq or 1) - 1) * 100:+.1f}% since start) | Max drawdown {P.get('max_dd_pct', 0)}%\n{radar_line(P)}\nSignals are statistical, not guaranteed.")

def ledger_text(P, n=8):
    L = (P.get("wallet") or {}).get("ledger", [])[-n:]
    return "🧾 Last wallet entries\n" + "\n".join(f"{e['ts'][5:16].replace('T', ' ')} {e['type']} {e['trade_id']} {e['amount']:+,.0f} → equity {inr(e['equity'])}" for e in L)

def migrate_open(P, C, o, now):   # a trade opened by the previous version keeps running under the new wallet (margin locked), nothing is lost
    sc = C["strategies"]["trend_pullback"]; lev, fee = C["wallet"]["leverage"], C["wallet"]["fee_rate_per_side"]; k, e, qty, fxr = o["side"], o["entry"], o.get("qty_btc") or o.get("qty"), o.get("fx", 88)
    notional = qty * e; margin = notional * fxr / lev; fee_usd = fee * notional
    t = dict(id=o["id"], strategy="trend_pullback", label=sc.get("label", "Trend Pullback"), side=k, entry=e, sl0=o["sl"], sl=o["sl"], risk=o["risk"], mode="fixed", tp=o["tp"], t1=None, t2=None, t3=None,
             partial=0.5, qty=qty, qty_btc=qty, notional_usd=round(notional, 2), margin_inr=round(margin, 2), margin_released=0.0, rem_wallet=1.0, leverage=lev, fx=fxr, risk_inr=o.get("risk_inr", 0.0),
             fees_usd=fee_usd, realized_usd=0.0, stage=0, remaining=1.0, mfe_R=0.0, mae_R=0.0, exits=[], events=[], created=o["created"], last_ts=float(o.get("entry_ts", 0)) + 3.6e6 - 1,
             expiry_h=sc["expiry_hours"], cfg=config.snapshot(C, "trend_pullback"), ctx=o.get("ctx"), why=o.get("why", ""), capped=False)
    ev(t, now, "MIGRATED", e, "carried over from the previous version"); wallet.lock(P, now, t["id"], margin, fee_usd * fxr); P["pos"]["trend_pullback"] = t
    jlog(P, now, "MIGRATED", f"{t['id']} carried over from the previous version (nothing lost)")

def user_event(S, act, tid, now):   # 👍 / 👎 buttons under a closed-trade message
    ok = learn.user_feedback(S.get("paper") or {}, tid, good=(act == "fbgood"))
    return (f"Rating save ho gayi ({'👍 achha' if act == 'fbgood' else '👎 galat'}): {tid}") if ok else f"{tid} band trades mein nahi mila."

def add_note(S, tid, text): return f"Note save ho gaya: {tid}" if learn.user_feedback(S.get("paper") or {}, tid, note=text) else f"{tid} band trades mein nahi mila."

def my_exit(S, tid, price, note, now):   # YOUR own manual exit, to compare with what the system did
    P = S.get("paper") or {}; t = next((x for x in P.get("closed", []) if x["id"] == tid), None) or next((x for x in (P.get("pos") or {}).values() if x and x["id"] == tid), None)
    if not t: return "Trade ID nahi mila (/trades dekho)."
    try: px = float(str(price).replace(",", "").replace("$", ""))
    except ValueError: return "Price number likho: /myexit ID 83500 optional-note"
    pct = round((px - t["entry"]) * t["side"] / t["entry"] * 100, 2); t["user_exit"] = dict(price=px, pct=pct, note=note, ts=iso(now))
    return f"Aapka exit ${config.pf(px)} = {pct:+.2f}% (entry ${config.pf(t['entry'])}). " + (f"System: {t['R']:+.2f}R ({t['outcome']})." if "R" in t else "System trade abhi khula hai.")

def reset_wallet(S, now):
    P = S.get("paper") or {}; S.setdefault("archive", []).append(dict(ts=iso(now), closed=P.get("closed", []), ledger=(P.get("wallet") or {}).get("ledger", [])[-50:])); S["paper"] = {}
    return "Wallet reset: purani history archive ho gayi. Naya wallet agle scan par ban jayega."

def advise(P, C, t, hr, px, now, send):   # advisory status (hold / protect / book / reversal). Never changes the trade itself.
    try:
        m = advisor.assess(t, hr, px); t["mgmt"] = m; last = t.get("mts")
        if m["status"] != t.get("mstatus") and (not last or (now - dt.datetime.fromisoformat(last)).total_seconds() > 1200):
            first = "mstatus" not in t; t["mstatus"], t["mts"] = m["status"], iso(now)
            if not first: send(advisor.message(t, m, px), cat="advice")
    except Exception as ex: print("advice error", ex)

# ---------------------------------------------------------------- exits
def apply_exit(P, C, t, kind, price, frac, now, send):
    fee = C["wallet"]["fee_rate_per_side"]; units = frac * t["qty"]; pnl = units * (price - t["entry"]) * t["side"]; fee_usd = fee * units * price
    t["rem_wallet"] = round(t["rem_wallet"] - frac, 9); margin = t["margin_inr"] - t["margin_released"] if t["rem_wallet"] <= 1e-9 else frac * t["margin_inr"]
    t["margin_released"] += margin; wallet.release(P, now, t["id"], margin, pnl * t["fx"], fee_usd * t["fx"], f"{kind} ({frac * 100:.0f}% of position)", strat=t.get("strategy"))
    t["realized_usd"] += pnl; t["fees_usd"] += fee_usd; t["exits"].append(dict(ts=iso(now), kind=kind, price=float(price), frac=round(frac, 4), pnl_inr=round(pnl * t["fx"], 2)))
    ev(t, now, kind, price, f"{frac * 100:.0f}% of position, P/L {inr(pnl * t['fx'])}"); order(P, now, t["id"], "SELL" if t["side"] == 1 else "BUY", units, price, "exit: " + kind)
    jlog(P, now, "EXIT", f"{t['id']} {kind} at ${price:,.{D(t)}f} ({frac * 100:.0f}%)")
    if kind == "T1 PARTIAL" and C["alerts"].get("stage_alerts"):
        d_ = D(t); send(f"🎯 T1 HIT ({t['id']})  🕒 {config.ist(now, C)} IST\n{frac * 100:.0f}% booked at ${price:,.{d_}f} ({'+' if pnl >= 0 else '-'}{inr(abs(pnl * t['fx']))}).\nStop moved to entry ${t['entry']:,.{d_}f}. Remaining {t['remaining'] * 100:.0f}% runs to T2 ${t['t2']:,.{d_}f}.\n{fmt.sline(t)}\n{fmt.live_line(t, price)}")

def smart_exit(S, P, C, t, hr, px, now, send):
    """Closes a paper trade early when the move looks COMPLETE (exhaustion / expected move reached) or the trade is STALLED, so trades do not run for days.
    The original fixed-rule trade keeps running as a SHADOW copy, so review_pack can show honestly whether smart exits help."""
    X = C.get("exits", {})
    if not X.get("smart_exit") or t["remaining"] <= 1e-9: return False
    try: m = advisor.assess(t, hr, px); t["mgmt"] = m
    except Exception: m = t.get("mgmt") or {}
    uR = (px - t["entry"]) * t["side"] / t["risk"]; hrs = (now - dt.datetime.fromisoformat(t["created"])).total_seconds() / 3600; exh = m.get("exhaustion", 0); reason = None
    ex = ((S.get("analysis") or {}).get("expected_move") or {}).get("expected")
    if uR >= X.get("min_profit_R", 1.0) and (exh >= X.get("exhaustion_min", 70) or m.get("stage") in ("PROFIT BOOKING", "REVERSAL DETECTED")): reason = f"move poora hone ke sanket (thakaan {exh}/100, {uR:+.1f}R)"
    elif X.get("use_expected_move") and ex and (px - t["entry"]) * t["side"] >= ex[0] and uR >= 0.5: reason = f"expected move (~{ex[0]:,.0f} pts) poora ho gaya ({uR:+.1f}R)"
    elif hrs >= X.get("stall_hours", 10) and abs(uR) < X.get("stall_band_R", 0.3) and (t.get("confirm_info") or {}).get("state") != "CONFIRMED": reason = f"{hrs:.0f} ghante mein trade ne kuch nahi kiya (stall, {uR:+.1f}R)"
    if not reason: return False
    sh = lifecycle.new_state(t["side"], t["entry"], t["sl"], t["mode"], t.get("tp"), t.get("t1"), t.get("t2"), t.get("partial", 0.5))
    sh.update(stage=t["stage"], remaining=t["remaining"], mfe_R=t["mfe_R"], mae_R=t["mae_R"], risk=t["risk"], id="SMARTSH-" + t["id"], strategy=t["strategy"], created=t["created"], expiry_h=t["expiry_h"], last_ts=t["last_ts"],
              exits=[(e["kind"], e["price"], e["frac"]) for e in t["exits"]], smart_R_at_exit=round(uR, 2), reason=reason)
    P.setdefault("smartshadow", []).append(sh); del P["smartshadow"][:-60]
    frac = t["remaining"]; t["remaining"] = 0; t["smart_reason"] = reason; jlog(P, now, "SMART EXIT", f"{t['id']}: {reason}"); apply_exit(P, C, t, "SMART EXIT", px, frac, now, send)
    send(f"🏁 SMART EXIT ({t['id']}): {reason}\n{fmt.sline(t)}\n{fmt.live_line(t, px)}\nTrade lamba na chale isliye band kiya. Asli rule (stop/target) wali copy shadow mein chalti rahegi, taaki pata chale smart exit behtar tha ya nahi.", cat="paper_close")
    finalize(P, C, t, now, send); return True

def finalize(P, C, t, now, send):
    net = t["realized_usd"] - t["fees_usd"]; R = net / (t["qty"] * t["risk"]); kinds = [e["kind"] for e in t["exits"]]; fr = sum(e["frac"] for e in t["exits"]) or 1
    outcome = ("SIGNAL EXIT" if "SIGNAL EXIT" in kinds else "SMART EXIT" if "SMART EXIT" in kinds else "T2 REACHED" if "T2 TARGET" in kinds else "TARGET" if "TARGET" in kinds else "EXPIRED" if "EXPIRED" in kinds else "T1 BOOKED, STOPPED AT ENTRY" if "BREAKEVEN STOP" in kinds else "STOP-LOSS")
    t.update(closed=iso(now), outcome=outcome, exit=sum(e["price"] * e["frac"] for e in t["exits"]) / fr, R=round(float(R), 3), pnl_inr=round(float(net * t["fx"]), 2), net_usd=round(float(net), 2),
             gross_usd=round(float(t["realized_usd"]), 2), fees_usd=round(float(t["fees_usd"]), 2), mfe_R=round(t["mfe_R"], 2), mae_R=round(t["mae_R"], 2),
             hold_h=round((now - dt.datetime.fromisoformat(t["created"])).total_seconds() / 3600, 1))
    try: t["regime_exit"] = regime.tag(P); t["explain"] = explain.trade(t)
    except Exception as ex: print("explain error", ex)
    t["lesson"] = learn.postmortem(t); t["feedback"] = dict(auto=learn.feedback(t), user=None); ev(t, now, "CLOSED", t["exit"], outcome)
    P["closed"].append(t); P["pos"][t.get("key", t["strategy"])] = None; wallet.sync(P); P["peak"] = max(P["peak"], P["balance"]); (P.get("wallets") or {}).get(t["strategy"]) and wallet.mark(P["wallets"][t["strategy"]])
    P["max_dd_pct"] = max(P["max_dd_pct"], round((P["peak"] - P["balance"]) / P["peak"] * 100, 2)); Wl = (P.get("wallets") or {}).get(t["strategy"]) or P["wallet"]; npro = len(P["proposals"]); learn.update(P)
    jlog(P, now, "CLOSED", f"{t['id']} {outcome} {R:+.2f}R {inr(t['pnl_inr'])}")
    if C["alerts"].get("paper_close"):
        ex = " + ".join(f"{e['kind']} {e['frac'] * 100:.0f}% @ ${e['price']:,.{D(t)}f}" for e in t["exits"]); act = "SELL (close long)" if t["side"] == 1 else "BUY (cover short)"
        btn = [[{"text": "👍 Achha trade", "callback_data": f"fbgood|{t['id']}"}, {"text": "👎 Galat trade", "callback_data": f"fbbad|{t['id']}"}]] if C["alerts"].get("feedback_buttons") else None
        send(f"📝 PAPER ORDER CLOSED (virtual)  🕒 {config.ist(now, C)} IST\n{fmt.sline(t)}\nOrder ID: {t['id']}\nAction: {act}\nQty: {t['qty']} {SY(t)} | opened {config.ist(dt.datetime.fromisoformat(t['created']), C)}\n"
             f"Entry ${t['entry']:,.{D(t)}f} → avg exit ${t['exit']:,.{D(t)}f}  [{outcome}]\nExits: {ex}\nGross ${t['gross_usd']:+,.2f} | Fees ${t['fees_usd']:,.2f} | Net {'+' if t['pnl_inr'] >= 0 else '-'}{inr(abs(t['pnl_inr']))} ({R:+.2f}R)\n"
             f"💼 {t.get('label', t['strategy']) + ' wallet' if P.get('wallets') else 'Wallet'}: {inr(Wl['cash'] + Wl['margin'])} ({((Wl['cash'] + Wl['margin']) / Wl['start'] - 1) * 100:+.1f}% since start) | free {inr(Wl['cash'])} | max drawdown {Wl.get('max_dd_pct', 0)}%\n🔎 Kab/kyu: {t.get('explain', {}).get('text', '')}\n"
             f"💬 Kya hua: {t['lesson']}\n📝 Feedback: {t['feedback']['auto']['verdict']}\nRate it with the buttons, or send: /note {t['id']} your remark" + ("\n💡 New filter idea. Send /lessons." if len(P["proposals"]) > npro else ""), buttons=btn)

def manage(P, C, t, h15, px, now, send):
    for c in h15[h15.ts > t["last_ts"]].itertuples():
        for kind, price, frac in lifecycle.advance(t, c): apply_exit(P, C, t, kind, price, frac, now, send)
        if t["remaining"] <= 1e-9: break
    if t["remaining"] > 1e-9 and (now - dt.datetime.fromisoformat(t["created"])).total_seconds() / 3600 >= t["expiry_h"]:
        frac = t["remaining"]; t["remaining"] = 0; apply_exit(P, C, t, "EXPIRED", px, frac, now, send)
    try:                                                         # progress snapshots (best/worst move so far) at 1/2/4/6/8 h: lets a later review test "exit early if the trade has not worked by hour X" on REAL paths, not guesses
        h_ = (now - dt.datetime.fromisoformat(t["created"])).total_seconds() / 3600; pth = t.setdefault("path", {})
        for cp in (1, 2, 4, 6, 8):
            if h_ >= cp and f"{cp}h" not in pth and t["remaining"] > 1e-9: pth[f"{cp}h"] = dict(mfe=round(float(t.get("mfe_R", 0)), 2), mae=round(float(t.get("mae_R", 0)), 2), uR=round((px - t["entry"]) * t["side"] / t["risk"], 2))
    except Exception as ex: print("path log error", ex)
    if len(h15) > 1: t["last_ts"] = max(t["last_ts"], float(h15.ts.iloc[-2]))
    if t["remaining"] <= 1e-9: finalize(P, C, t, now, send)

# ---------------------------------------------------------------- entries
def open_position(P, C, name, sg, now, h15, fxr, send, sym="BTC"):
    key = name if sym == "BTC" else f"{name}@{sym}"; sc = C["strategies"][name]; Wl = wallet.of(P, C, name, now); k, e = sg["side"], sg["entry"]; fee, lev = C["wallet"]["fee_rate_per_side"], C["wallet"]["leverage"]
    rpct = sc["risk_pct"] * (float(sc.get("long_risk_mult", 1.0)) if k == 1 else 1.0); qty = (Wl["cash"] + Wl["margin"]) * rpct / 100 / (sg["risk"] * fxr); cap = Wl["cash"] * 0.99 / (e * fxr * (1 / lev + fee)); capped = qty > cap; qty = min(qty, cap)
    step = C["wallet"].get("qty_step", 0.0001); qty = round(int(qty / step) * step, 6)
    if qty < step: jlog(P, now, "SKIPPED", f"{name} {'LONG' if k == 1 else 'SHORT'} signal skipped: not enough free balance"); return False
    P["n"][key] = P["n"].get(key, 0) + 1; side = "LONG" if k == 1 else "SHORT"; tid = f"{ {'trend_pullback': 'TP', 'session_breakout': 'SB', 'confluence': 'CF', 'analog_edge': 'AE', 'bb_rsi_vol': 'BB', 'donchian_trend': 'DT', 'rsi2_pullback': 'R2', 'liq_sweep_mss': 'LS', 'vwap_profile': 'VP', 'mtf_confluence': 'MT', 'breakout_retest': 'BR', 'zscore_reversion': 'ZR', 'momentum_accel': 'MA', 'vol_squeeze': 'VS', 'btc_eth_rs': 'RS', 'tsmom_daily': 'TM', 'ema_cross_daily': 'EC'}.get(name, 'ES') }{'' if sym == 'BTC' else '-' + sym}-{side}-{now.strftime('%Y%m%d')}-{P['n'][key]:03d}"
    notional = qty * e; margin = notional * fxr / lev; fee_usd = fee * notional
    t = dict(id=tid, strategy=name, sym=sym, key=key, label=sc.get("label", name) + ("" if sym == "BTC" else f" · {sym}"), side=k, entry=e, sl0=sg["sl"], sl=sg["sl"], risk=sg["risk"], mode=sg["mode"], tp=sg.get("tp"), t1=sg.get("t1"), t2=sg.get("t2"), t3=sg.get("t3"),
             partial=sc.get("partial_pct", 50) / 100, qty=qty, qty_btc=qty, notional_usd=round(notional, 2), margin_inr=round(margin, 2), margin_released=0.0, rem_wallet=1.0, leverage=lev, fx=fxr,
             risk_inr=round(qty * sg["risk"] * fxr, 2), fees_usd=fee_usd, realized_usd=0.0, stage=0, remaining=1.0, mfe_R=0.0, mae_R=0.0, exits=[], events=[], created=iso(now),
             last_ts=float(h15.ts.iloc[-1]), expiry_h=sc["expiry_hours"], cfg=config.snapshot(C, name), ctx=sg["ctx"], entry_ctx=sg.get("entry_ctx"), confirm_lvl=sg.get("confirm"), grade=review.grade(name, sg["ctx"]), why=sg["why"], capped=bool(capped))
    ev(t, now, "OPENED", e, f"qty {qty} {sym}, margin {inr(margin)}"); t["regime"] = regime.tag(P); wallet.lock(P, now, tid, margin, fee_usd * fxr, strat=name); P["pos"][key] = t; P["last_entry"][key] = now.timestamp() * 1000
    order(P, now, tid, "BUY" if k == 1 else "SELL", qty, e, "entry (market, paper fill)"); jlog(P, now, "OPENED", f"{tid} {side} {qty} {sym} at ${e:,.{D(t)}f} (margin {inr(margin)})"); Wl = wallet.of(P, C, name, now)
    d_ = D(t); plan = (f"Stop-loss ${t['sl']:,.{d_}f} | {('Target $' + format(t['tp'], ',.' + str(d_) + 'f') + ' (' + str(sc.get('target_r')) + 'R)') if sc.get('target_r') else 'Koi fixed target nahi: exit signal/trailing stop se'}" if sg["mode"] == "fixed" else
            f"Stop-loss ${t['sl']:,.{d_}f} | T1 ${t['t1']:,.{d_}f} ({sc['partial_pct']}% booked, stop to entry) | T2 ${t['t2']:,.{d_}f} (rest)")
    if C["alerts"].get("paper_open"):
        send(f"📝 PAPER ORDER PLACED (virtual)  🕒 {config.ist(now, C)} IST\n{fmt.sline(t)} | Grade {t['grade']}\nOrder ID: {tid}\nAction: {'BUY' if k == 1 else 'SELL'} ({side}) {sym}USDT Perpetual\nQty: {qty} {sym} @ ${e:,.{d_}f}\n"
             f"Position value ${config.pf(notional)} ({inr(notional * fxr)}) | margin locked {inr(margin)} ({lev}x) | entry fee {inr(fee_usd * fxr)}\n{plan}\n"
             f"Risk {inr(t['risk_inr'])} ({round(rpct, 3)}% of equity)" + (" | size capped by free balance" if capped else "") + f"\n💬 Kyun liya: {t['why']}\n🧩 Doosri raay: {(t.get('entry_ctx') or {}).get('methods_text', 'n/a')}\n"
             f"💼 {sc.get('label', name) + ' wallet' if P.get('wallets') else 'Wallet'}: free {inr(Wl['cash'])} | in trades {inr(Wl['margin'])} | equity {inr(Wl['cash'] + Wl['margin'])}\n🌐 Market: {(t.get('regime') or {}).get('text', 'n/a')}")
    return True

def shadow_step(sh, h15, now, fee):  # a signal skipped by a learned filter is still simulated, to verify the filter helps
    for c in h15[h15.ts > sh["last_ts"]].itertuples():
        for kind, price, frac in lifecycle.advance(sh, c): sh["exits"].append((kind, price, frac))
        if sh["remaining"] <= 1e-9: break
    if sh["remaining"] > 1e-9 and (now - dt.datetime.fromisoformat(sh["created"])).total_seconds() / 3600 >= sh["expiry_h"]:
        sh["exits"].append(("EXPIRED", float(h15.c.iloc[-1]), sh["remaining"])); sh["remaining"] = 0
    if len(h15) > 1: sh["last_ts"] = max(sh["last_ts"], float(h15.ts.iloc[-2]))
    if sh["remaining"] <= 1e-9: sh["R"] = round(float(lifecycle.trade_R(sh["exits"], sh["entry"], sh["side"], sh["risk"], fee)), 3)

def daily_loss_hit(P, C, now, send):
    """Per STRATEGY: once a strategy's realised loss today reaches risk.max_daily_loss_pct of ITS OWN wallet start, only that strategy stops opening trades for the rest of the (IST) day. Returns the set of halted strategies."""
    lim = C.get("risk", {}).get("max_daily_loss_pct", 0); out = set()
    if not lim: return out
    day = lambda d: (d + dt.timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d"); today = day(now); guard = P.get("loss_guard")
    if not isinstance(guard, dict): guard = P["loss_guard"] = {}
    for name, W in (P.get("wallets") or {"": P.get("wallet") or {}}).items():
        start = W.get("start") or 20000
        pnl = sum(t.get("pnl_inr", 0) for t in P.get("closed", []) if t.get("closed") and (not name or t.get("strategy") == name) and day(dt.datetime.fromisoformat(t["closed"])) == today)
        if pnl <= -lim / 100 * start:
            out.add(name)
            if guard.get(name) != today:
                guard[name] = today; send(f"🛑 DAILY LOSS LIMIT ({C['strategies'].get(name, {}).get('label', name) or 'wallet'})\nAaj is strategy ka realised loss {inr(pnl)} (limit {lim}% = {inr(lim / 100 * start)}). Aaj iske naye trades nahi khulenge. Khule trades chalte rahenge; baaki strategies normal. Kal subah (IST) se normal.", cat="paper_close")
    return out

def run(S, send, now, scan=None):
    C = config.load(); P = S.setdefault("paper", {})
    for key, v in dict(closed=[], pos={}, n={}, last_entry={}, filters=[], proposals=[], shadow=[], lessons={}, journal=[], orders=[], peak=0.0, max_dd_pct=0.0).items(): P.setdefault(key, v)
    if not isinstance(P["n"], dict): P["n"] = {"trend_pullback": P["n"]}
    old_open, old_last = P.get("open"), P.pop("last_entry_ts", None)           # data from the previous version: kept, never discarded
    wallet.init(P, C, now); (wallet.init_strategies(P, C, now, [n for n, v in C["strategies"].items() if v.get("enabled")]) if C["wallet"].get("per_strategy_wallets") else wallet.collapse(P, C, now)); P["peak"] = max(P["peak"], P["balance"]); P.pop("open", None)
    if old_last and "trend_pullback" not in P["last_entry"]: P["last_entry"]["trend_pullback"] = float(old_last) + 3.6e6
    if old_open and not P["pos"].get("trend_pullback"): migrate_open(P, C, old_open, now)
    h15, hr = E.candles("15m", 300), E.candles("1H", 300); px = float(h15.c.iloc[-1]); fee = C["wallet"]["fee_rate_per_side"]
    h1 = W4.prep(hr); i = len(h1) - 2; P["radar"] = dict(ts=iso(now), price=px, **radar(h1, i))
    XA = {}                                                      # other coins: own candles, same wallet. extra (ETH, SOL) = eager 15m+1H; the rest of the universe = 1H now, 15m only when needed
    UC = C.get("universe") or {}; U = S.setdefault("universe", {}); extra = list(C.get("assets", {}).get("extra") or [])
    rows = universe.listing(UC.get("max_coins", 100), UC.get("min_vol_usd", 5e6)) if UC.get("enabled") else []
    tick = {r["sym"]: r["px"] for r in rows}
    for sy in extra:
        try:
            a15, a1 = E.candles_sym(sy, "15m", 300), E.candles_sym(sy, "1H", 300); XA[sy] = universe.Coin(sym=sy, h15=a15, hr=a1, px=float(a15.c.iloc[-1]), h1=W4.prep(a1))
        except Exception as ex: print("extra coin data error", sy, ex)
    keep = {SY(t) for t in positions(P)} | {sh.get("sym", "BTC") for sh in P["shadow"] if "R" not in sh}          # a coin with an open trade/shadow is always fetched, even if it left the top list
    want = [r["sym"] for r in rows if r["sym"] not in XA] + [s_ for s_ in keep if s_ != "BTC" and s_ not in XA and s_ not in tick]
    for sy, a1 in universe.fetch_h1(want, UC.get("fetch_budget_s", 150)).items():
        try: XA[sy] = universe.Coin(sym=sy, hr=a1, px=float(tick.get(sy) or a1.c.iloc[-1]), h1=W4.prep(a1))
        except Exception as ex: print("coin data error", sy, ex)
    urows = []
    for r in rows:                                               # compact per-coin indication for the dashboard's "all perpetuals" table (full 7-method detail is computed on demand there)
        rec = dict(r); v = XA.get(r["sym"])
        if v is not None and r["sym"] not in extra:
            try: rec.update(universe.indication(v["h1"], len(v["h1"]) - 2))
            except Exception as ex: print("indication error", r["sym"], type(ex).__name__)
        urows.append(rec)
    if rows: U.update(ts=iso(now), n_listed=len(rows), n_data=sum(1 for r in rows if r["sym"] in XA), rows=urows)
    def h15_of(sy):
        try: return h15 if sy == "BTC" else (XA[sy]["h15"] if sy in XA else None)
        except Exception as ex: print("15m fetch error", sy, type(ex).__name__); return None
    P.setdefault("coins", {})
    for sy in extra:                                             # full indication for ETH / SOL, same checklist + 7-method vote as BTC (shown on the dashboard, alerts via notify)
        v = XA.get(sy)
        if v is None: continue
        try:
            h1c = v["h1"]; ic = len(h1c) - 2; mrc = MT.consensus(MT.votes(MT.prepare(h1c.reset_index(drop=True)), ic)); P["coins"][sy] = dict(ts=iso(now), price=v["px"], methods=mrc, radar=radar(h1c, ic))
        except Exception as ex: print("coin indication error", sy, ex)
    def feed(t):                                                 # candles/price of the coin this trade is in (None if its data failed this scan)
        sy = SY(t)
        if sy == "BTC": return (h15, hr, px)
        h_ = h15_of(sy)
        return (h_, XA[sy]["hr"], XA[sy]["px"]) if h_ is not None else None
    d = P.get("demo")
    if d:                                                       # demo trade: tests the pipeline, never touches the wallet
        k = d["side"]; age = (now - dt.datetime.fromisoformat(d["created"])).total_seconds() / 3600; hit = None
        if (px <= d["sl"]) if k == 1 else (px >= d["sl"]): hit = ("STOP-LOSS", d["sl"])
        elif (px >= d["tp"]) if k == 1 else (px <= d["tp"]): hit = ("TARGET", d["tp"])
        elif age >= 1: hit = ("TIME UP (1h)", px)
        if hit:
            usd = (hit[1] - d["entry"]) * k * d["qty"]; P["demo"] = None; jlog(P, now, "DEMO", f"{d['id']} closed {hit[0]}")
            send(f"🧪 DEMO ORDER CLOSED (test only, wallet NOT changed)  🕒 {config.ist(now, C)} IST\n{d['id']}\n{hit[0]} at ${config.pf(hit[1])}\nWould-be P/L: {'+' if usd >= 0 else '-'}{inr(abs(usd * d['fx']))}\nPipeline works: scan -> order -> monitor -> close -> Telegram.")
    elif P.pop("force_demo", False):
        fxr = fx(P); e = px; risk = 0.003 * px; qty = round(P["wallet"]["cash"] * 0.002 / (risk * fxr), 4) or 0.0001
        P["demo"] = dict(id=f"DEMO-{now.strftime('%H%M')}", side=1, entry=e, sl=e - risk, tp=e + risk, risk=risk, qty=qty, fx=fxr, created=iso(now), why="Ye sirf test (demo) trade hai: scan, order, monitor, close aur Telegram chal rahe hain ya nahi, ye jaanchne ke liye.")
        send(f"🧪 DEMO ORDER PLACED (test only, wallet NOT affected)  🕒 {config.ist(now, C)} IST\nOrder ID: {P['demo']['id']}\nBUY (LONG) {qty} BTC @ ${config.pf(e)}\nStop ${config.pf(e - risk)} | Target ${config.pf(e + risk)}\nCloses at stop/target or within 1 hour.")
    for sh in P.get("smartshadow", []):
        if "R" not in sh: shadow_step(sh, h15, now, fee)
    for sh in P["shadow"]:
        if "R" not in sh and "mode" in sh:
            h_ = h15_of(sh.get("sym", "BTC"))
            if h_ is not None: shadow_step(sh, h_, now, fee)
    keep = {id(x) for x in [x for x in P["shadow"] if "R" in x][-100:] + [x for x in P["shadow"] if "R" not in x][-300:]}      # never drop an UNFINISHED shadow early (slow 4R winners would vanish and bias the auto-gate re-open decision)
    P["shadow"][:] = [x for x in P["shadow"] if id(x) in keep]
    for m in learn.check_filters(P): send(m)
    for name, t in list(P["pos"].items()):
        fd = feed(t) if t else None
        if fd: t["last_px"] = fd[2]; manage(P, C, t, fd[0], fd[2], now, send)
    try: regime.update(P, h1, {sy: v["h1"] for sy, v in XA.items()}, now)                     # market nature (trend / volatility / breadth), one label per scan
    except Exception as ex: print("regime error", ex)
    for name, t in list(P["pos"].items()):
        fd = feed(t) if t else None
        if not fd or t.get("closed"): continue
        if t.get("strategy") in daily.STRATS:                       # daily strategies: own exits (trailing N-day low / RSI2 back up); the 10h stall smart-exit would kill them
            if daily.step(P, C, t, fd[2], now, send, apply_exit, finalize): continue
            continue
        if t.get("strategy") in newstrats.INTRADAY: continue          # new intraday strategies: plain stop / 2R target / 48h expiry (no stall smart-exit; stats first, tuning later)
        if C["alerts"].get("advice"): advise(P, C, t, fd[1], fd[2], now, send)
        if smart_exit(S, P, C, t, fd[1], fd[2], now, send): continue
        if SY(t) == "BTC":
            try: CF.step(S, P, C, t, px, now, send, ev, config.ist)
            except Exception as ex: print("confirm error", ex)
    try: P["last_px_btc"] = px; digest(P, C, now, send)
    except Exception as ex: print("digest error", ex)
    try: review.near_miss_step(S, P, scan, C["strategies"].get("early_signal", {}), h15, now, fee)
    except Exception as e: print("near-miss error", e)
    mI = mres = None
    try:                                                         # multi-method analysis (7 price methods + live second opinion), every scan
        mI = MT.prepare(h1.reset_index(drop=True)); mres = MT.consensus(MT.votes(mI, i)); mres["extras"] = MT.live_extras(S); mres["ts"] = iso(now); mres["price"] = px; P["methods"] = mres
    except Exception as ex: print("methods error", ex)
    try:                                                         # move radar: 'good move coming' -> 'move started' -> 'move complete'
        TS_ = TM.load(); rm = MR.live(S, mI, i, now, TM.cls_of(TS_, now.hour), TM.cls_of(TS_, (now.hour + 1) % 24)); P["radar_move"] = rm; MR.watch(S, rm, px, mI, i, now, send)
    except Exception as ex: print("move radar error", ex)
    tcls = TM.cls_of(TM.load(), now.hour); loss_hit = daily_loss_hit(P, C, now, send)
    try: gate.update(P, C, now, send)
    except Exception as ex: print("gate error", ex)
    SETS = [("BTC", h1, i, (lambda: h15), scan, mI, mres)] + [(sy, v["h1"], len(v["h1"]) - 2, (lambda v=v: v["h15"]), None, None, None) for sy, v in XA.items()]
    for sym, h1_, i_, h15_, scan_, mI_, mres_ in SETS:
        for name, sc in C["strategies"].items():
            if name in loss_hit or (tcls == "LOW" and C["timing"].get("skip_low_activity")): continue
            key = name if sym == "BTC" else f"{name}@{sym}"
            if sym != "BTC" and name not in (C.get("assets", {}).get("strategies") or []): continue          # early_signal / confluence / analog_edge read BTC-only data
            if S.get("paused") or not sc.get("enabled") or P["pos"].get(key) or name not in ST.SIGNALS: continue
            if now.timestamp() * 1000 - P["last_entry"].get(key, 0) < sc.get("cooldown_hours", 1) * 3.6e6: continue
            if P.get("wallets"): capn = sum(1 for t_ in positions(P) if t_.get("strategy") == name) >= sc.get("max_open", C["wallet"].get("max_open_per_strategy", 5))
            elif name in daily.STRATS: capn = sum(1 for t_ in positions(P) if t_.get("strategy") == name) >= sc.get("max_open", 8)          # daily strategies: own limit, so they never steal the slots of the others
            else: capn = sum(1 for t_ in positions(P) if t_.get("strategy") not in daily.STRATS) >= C["wallet"]["max_open_positions"]       # shared wallet: global limit as before
            if capn: continue
            sg = ST.SIGNALS[name](dict(h1=h1_, i=i_, S=S if sym == "BTC" else dict(market={}), scan=scan_, now=now, tcls=tcls, mI=mI_, sym=sym), sc)
            if not sg: continue
            P["last_entry"][key] = now.timestamp() * 1000; blk = learn.blocked_by(P, sg["ctx"], name) if sym == "BTC" else None
            msp = C.get("risk", {}).get("min_stop_pct", 0); spct = abs(sg["entry"] - sg["sl"]) / sg["entry"] * 100
            if msp and spct < msp - 1e-6 and not blk:                                    # stop too tight: round-trip fees alone would eat 0.1%/stop% of the risk (31-trade review: fees = 41% of all losses)
                fee_r = 2 * C["wallet"]["fee_rate_per_side"] * 100 / max(spct, 1e-9)
                blk = dict(id="stop", text=f"stop sirf {spct:.2f}% door (minimum {msp}%): fees akele ~{fee_r:.2f}R kha jati")
            bh = (sc.get("block_hours_utc") or []) if name == "early_signal" else []
            if bh and not blk and now.hour in bh:                                         # 30 Oct review: early_signal in 01-07 UTC (Asia) won 1/13 paper + 2/12 alerts; blocked trades are tracked as shadows so the data keeps coming
                blk = dict(id="hour", text=f"{now.hour:02d}:00 UTC (Asia ghante): is strategy ne in ghanto mein ~15% trade jite (50 mein se ~10 nahi)")
            if not blk and gate.closed(P, C, name, sg["side"]): blk = dict(id="gate", text=f"auto-gate: {gate.bucket(name, sg['side'])} abhi band (haar raha hai)")
            if not blk and name != "early_signal":
                rb = router.blocked(P, C, name, sg["side"], now)
                if rb: blk = dict(id="regime", text=rb)
            if blk:
                sh = lifecycle.new_state(sg["side"], sg["entry"], sg["sl"], sg["mode"], sg.get("tp"), sg.get("t1"), sg.get("t2"), sc.get("partial_pct", 50) / 100)
                sh.update(sym=sym, id=f"SHADOW-{name[:2].upper()}{'' if sym == 'BTC' else '-' + sym}-{now.strftime('%Y%m%d%H%M')}", strategy=name, filter=blk["text"], gate=(gate.bucket(name, sg["side"]) if blk["id"] == "gate" else None), regime_cell=(router.cell(name, sg["side"], (P.get("regime") or {}).get("trend")) if blk["id"] == "regime" else None), ctx=sg["ctx"], exits=[], last_ts=float(h15_().ts.iloc[-1]), created=iso(now), expiry_h=sc["expiry_hours"])
                P["shadow"].append(sh); jlog(P, now, "FILTERED", f"{name} signal skipped by filter #{blk['id']}")
                (blk["id"] not in ("gate", "regime")) and send(f"🧠 Signal skipped by {'tight-stop rule' if blk['id'] == 'stop' else 'hour rule' if blk['id'] == 'hour' else 'learned filter #' + str(blk['id'])}: {blk['text']}\nIt is tracked as a shadow trade to check whether the filter really helps.", cat="setup"); continue
            if sym == "BTC":
                try: sg["entry_ctx"] = review.entry_ctx(S, now)
                except Exception as e: print("ctx error", e)
            if mres_ and mres_.get("votes"):
                k_ = sg["side"]; ag, op = (mres_["long"], mres_["short"]) if k_ == 1 else (mres_["short"], mres_["long"])
                sg["entry_ctx"] = dict(sg.get("entry_ctx") or {}, methods=dict(verdict=mres_["verdict"], net=mres_["net"], agree=ag, against=op, total=mres_["total"], keys=[v["key"] for v in mres_["votes"] if v["dir"] == k_]),
                                       methods_text=f"{ag}/{mres_['total']} methods trade ke saath, {op} khilaaf (consensus: {mres_['verdict']})")
                mg_ = C.get("risk", {}).get("min_methods_agree", 0)
                if mg_ and ag < mg_:
                    jlog(P, now, "FILTERED", f"{name} skipped: only {ag} methods agree (need {mg_})"); send(f"🧩 Signal skipped: sirf {ag}/{mres_['total']} methods trade ke saath ({mg_} chahiye). {name} {'BUY' if k_ == 1 else 'SELL'} chhoda gaya.", cat="setup"); continue
            jlog(P, now, "SIGNAL", f"{name} {'LONG' if sg['side'] == 1 else 'SHORT'} signal at ${sg['entry']:,.{0 if sg['entry'] >= 1000 else 2}f}")
            if not open_position(P, C, name, sg, now, h15_(), fx(P), send, sym=sym): P["last_entry"][key] = now.timestamp() * 1000 - max(sc.get("cooldown_hours", 1) - 1, 0) * 3.6e6
