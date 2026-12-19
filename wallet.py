"""Virtual wallet with an auditable ledger. All amounts in INR. Opening a trade LOCKS margin and charges the entry fee; closing releases it with P&L."""
def _add(W, now, typ, tid, amt, note):
    W["cash"] = round(W["cash"] + amt, 2)
    W["ledger"].append(dict(ts=now.isoformat(timespec="seconds"), type=typ, trade_id=tid, amount=round(amt, 2), cash=W["cash"], margin=round(W["margin"], 2), equity=round(W["cash"] + W["margin"], 2), note=note))
    del W["ledger"][:-3000]

def init(P, C, now):
    start = float(C["wallet"]["start_inr"]); W = P.get("wallet")
    if W is None:
        old = P.get("balance") if (P.get("closed") or P.get("open")) else None; base = float(old) if old is not None else start
        W = P["wallet"] = dict(start=float(P.get("start", base)) if old is not None else start, cash=0.0, margin=0.0, touched=old is not None, ledger=[])
        _add(W, now, "DEPOSIT", "", base, "Virtual wallet created")
    elif not W["touched"] and abs(W["start"] - start) > 1e-9:   # start amount changed in config before any trade
        W.update(start=start, cash=0.0, margin=0.0, ledger=[]); _add(W, now, "DEPOSIT", "", start, "Wallet reset to the start amount in config.json")
    elif W["touched"] and start > W["start"] + 1e-9:            # config start amount RAISED later: top up (history, trades and P&L are kept)
        add = round(start - W["start"], 2); W["start"] = start; _add(W, now, "DEPOSIT", "TOPUP", add, f"Wallet top-up +{add:,.0f} (start amount raised to {start:,.0f} in config)")
    sync(P); return W

def sync(P): _recompute(P); W = P["wallet"]; P["balance"] = round(W["cash"] + W["margin"], 2); P["start"] = W["start"]

# ---------------------------------------------------------------- per-strategy wallets (14 Dec): every strategy has its OWN money; P["wallet"] stays as the TOTAL (sum) view for old readers
def _recompute(P):
    Ws = P.get("wallets")
    if not Ws: return
    A = P["wallet"]; A.update(start=round(sum(w["start"] for w in Ws.values()), 2), cash=round(sum(w["cash"] for w in Ws.values()), 2), margin=round(sum(w["margin"] for w in Ws.values()), 2), touched=True)

def _both(P, now, typ, tid, amt, note, name):
    W = P["wallets"][name]; _add(W, now, typ, tid, amt, note); del W["ledger"][:-600]; _recompute(P); A = P["wallet"]
    A["ledger"].append(dict(ts=now.isoformat(timespec="seconds"), type=typ, trade_id=tid, amount=round(amt, 2), cash=A["cash"], margin=round(A["margin"], 2), equity=round(A["cash"] + A["margin"], 2), note=note, strategy=name)); del A["ledger"][:-3000]

def of(P, C, name, now):
    """The wallet of one strategy (created on first use with per_strategy_start_inr)."""
    if not C["wallet"].get("per_strategy_wallets") and "wallets" not in P: return P["wallet"]            # default: ONE shared wallet (as before 14 Dec)
    Ws = P.setdefault("wallets", {})
    if name not in Ws:
        start = float(C["wallet"].get("per_strategy_start_inr", 50000))
        Ws[name] = dict(start=start, cash=0.0, margin=0.0, touched=False, ledger=[], peak=start, max_dd_pct=0.0, created=now.isoformat(timespec="seconds")); _add(Ws[name], now, "DEPOSIT", "", start, "Strategy wallet created")
        if P.get("wallet") and P["wallet"].get("touched") and len(Ws) > 1:      # a strategy added later: total view shows the extra deposit
            _recompute(P); A = P["wallet"]; A["ledger"].append(dict(ts=now.isoformat(timespec="seconds"), type="DEPOSIT", trade_id="", amount=start, cash=A["cash"], margin=A["margin"], equity=round(A["cash"] + A["margin"], 2), note=f"New strategy wallet: {name}", strategy=name))
    return Ws[name]

def init_strategies(P, C, now, names):
    """One-time migration + every scan: make sure each strategy has a wallet. Old closed trades are BACKFILLED into the wallet of their strategy (nothing is lost, history is kept)."""
    if "wallets" not in P:
        P["wallets"] = {}; old = dict(P["wallet"]); P["wallet_old"] = dict(start=old.get("start"), cash=old.get("cash"), margin=old.get("margin"), note="single shared wallet before per-strategy wallets (14 Dec); its ledger continues as the TOTAL ledger")
        start = float(C["wallet"].get("per_strategy_start_inr", 50000)); closed = P.get("closed") or []
        for name in sorted(set(names) | {t.get("strategy") for t in (P.get("pos") or {}).values() if t and t.get("strategy")}):      # only ACTIVE strategies (+ any with an open trade) get a wallet; stopped strategies stay in the report only
            W = P["wallets"][name] = dict(start=start, cash=0.0, margin=0.0, touched=True, ledger=[], peak=start, max_dd_pct=0.0, created=now.isoformat(timespec="seconds"))
            mine = [t for t in closed if t.get("strategy") == name]; eq = start; pk = start; dd = 0.0
            for t in sorted(mine, key=lambda x: x.get("closed") or ""):
                eq += t.get("pnl_inr", 0.0); pk = max(pk, eq); dd = max(dd, (pk - eq) / pk * 100)
            mg = sum(t["margin_inr"] - t.get("margin_released", 0) for t in (P.get("pos") or {}).values() if t and t.get("strategy") == name)
            W["cash"] = round(eq - mg, 2); W["margin"] = round(mg, 2); W["peak"] = round(pk, 2); W["max_dd_pct"] = round(dd, 2)
            W["ledger"].append(dict(ts=now.isoformat(timespec="seconds"), type="BACKFILL", trade_id="", amount=round(eq - start, 2), cash=W["cash"], margin=W["margin"], equity=round(eq, 2), note=f"Wallet created with {start:,.0f}; {len(mine)} old closed trades of this strategy added (net {eq - start:+,.0f})"))
        _recompute(P); A = P["wallet"]; A["ledger"].append(dict(ts=now.isoformat(timespec="seconds"), type="MIGRATION", trade_id="", amount=0.0, cash=A["cash"], margin=A["margin"], equity=round(A["cash"] + A["margin"], 2), note="Per-strategy wallets started: total = sum of all strategy wallets", strategy=""))
        P["peak"] = round(A["cash"] + A["margin"], 2)
    for name in names: of(P, C, name, now)
    sync(P)

def lock(P, now, tid, margin, fee, strat=None):
    if strat and P.get("wallets") and strat in P["wallets"]:
        W = P["wallets"][strat]; W["margin"] = round(W["margin"] + margin, 2); W["touched"] = True
        _both(P, now, "MARGIN_LOCK", tid, -margin, "Margin locked for open trade", strat); _both(P, now, "FEE_ENTRY", tid, -fee, "Entry fee", strat); sync(P); return
    W = P["wallet"]; W["margin"] = round(W["margin"] + margin, 2); W["touched"] = True
    _add(W, now, "MARGIN_LOCK", tid, -margin, "Margin locked for open trade"); _add(W, now, "FEE_ENTRY", tid, -fee, "Entry fee"); sync(P)

def release(P, now, tid, margin, pnl, fee, note, strat=None):
    if strat and P.get("wallets") and strat in P["wallets"]:
        W = P["wallets"][strat]; W["margin"] = round(W["margin"] - margin, 2)
        _both(P, now, "MARGIN_RELEASE", tid, margin, "Margin released: " + note, strat); _both(P, now, "PNL_REALIZED", tid, pnl, "Gross profit/loss: " + note, strat); _both(P, now, "FEE_EXIT", tid, -fee, "Exit fee", strat)
        if abs(W["margin"]) < 0.05: W["margin"] = 0.0
        sync(P); return
    W = P["wallet"]; W["margin"] = round(W["margin"] - margin, 2)
    _add(W, now, "MARGIN_RELEASE", tid, margin, "Margin released: " + note); _add(W, now, "PNL_REALIZED", tid, pnl, "Gross profit/loss: " + note); _add(W, now, "FEE_EXIT", tid, -fee, "Exit fee")
    if abs(W["margin"]) < 0.05: W["margin"] = 0.0     # rounding dust
    sync(P)

def summary(P):
    W = P.get("wallet") or {}
    if not W: return "💰 Wallet abhi bana nahi: pehla scan hone par ban jayega."
    eq = W.get("cash", 0) + W.get("margin", 0); st = W.get("start", eq or 1); op = [t for t in (P.get("pos") or {}).values() if t]
    return (f"💰 WALLET (virtual)\nEquity ₹{eq:,.0f} ({(eq / st - 1) * 100:+.1f}% since start ₹{st:,.0f})\nFree cash ₹{W.get('cash', 0):,.0f} | in open trades ₹{W.get('margin', 0):,.0f}\n"
            f"Open positions: {len(op)} | closed: {len(P.get('closed', []))} | max drawdown {P.get('max_dd_pct', 0)}%")

def trades_text(P, n=6):
    L = ["📒 OPEN"] + ([f"{t['id']} {'BUY' if t['side'] == 1 else 'SELL'} {t['qty']} {t.get('sym', 'BTC')} @ ${t['entry']:,.{0 if t['entry'] >= 1000 else 2}f} stop ${t['sl']:,.{0 if t['entry'] >= 1000 else 2}f}" for t in (P.get("pos") or {}).values() if t] or ["none"])
    L += ["", "📕 LAST CLOSED"] + [f"{t['id']} {t['outcome']} {t['R']:+.2f}R ₹{t['pnl_inr']:,.0f}" for t in P.get("closed", [])[-n:]]
    return "\n".join(L)

def eq(W): return round(W["cash"] + W["margin"], 2)

def mark(W):
    """Update the peak / max drawdown of ONE wallet after a trade closed."""
    e = eq(W); W["peak"] = max(W.get("peak", W["start"]), e); W["max_dd_pct"] = max(W.get("max_dd_pct", 0.0), round((W["peak"] - e) / W["peak"] * 100, 2))

def strategies_text(P, C=None):
    R = strat_rows(P, C)
    if not R: return summary(P)
    Ws = P.get("wallets") or {}
    L = ["💼 STRATEGY WALLETS (har chalu strategy ka apna ₹ wallet)" if Ws else "💼 STRATEGY-WISE RESULT (paisa ek hi shared wallet me; hisaab har strategy ka alag)"]
    for n, W_ in sorted(Ws.items()): e_ = eq(W_); L.append(f"{'🟢' if e_ >= W_['start'] else '🔴'} {((C or {}).get('strategies', {}).get(n) or {}).get('label', n)}: wallet ₹{e_:,.0f} ({(e_ / W_['start'] - 1) * 100:+.1f}%) | free ₹{W_['cash']:,.0f} | open ₹{W_['margin']:,.0f} | max DD {W_.get('max_dd_pct', 0)}%")
    if Ws: L.append("\nPurani/band strategies ka record (sirf report):")
    for r in R:
        if r["name"] in Ws: continue
        L.append(f"{'🟢' if r['net'] >= 0 else '🔴'} {r['label']}: net ₹{r['net']:+,.0f} | trades {r['n']} win {r['win']}% avg {r['avgR']:+.2f}R")
    for r in ([] if Ws else R): L.append(f"{'🟢' if r['net'] >= 0 else '🔴'} {r['label']}: net ₹{r['net']:+,.0f} | trades {r['n']} win {r['win']}% avg {r['avgR']:+.2f}R | worst giravat ₹{r['dd']:,.0f} | open ₹{r['open_margin']:,.0f}")
    L.append("\n" + summary(P)); return "\n".join(L)

def collapse(P, C, now):
    """Per-strategy wallets OFF again: the extra start deposits are removed and everything goes back into ONE shared wallet (start = wallet.start_inr).
    Trades, P&L, margin and the full ledger are kept; the separate wallets are archived in P['wallets_archive'] (nothing is deleted)."""
    Ws = P.get("wallets")
    if not Ws: return False
    A = P["wallet"]; start = float(C["wallet"]["start_inr"]); cash = round(sum(w["cash"] for w in Ws.values()) - sum(w["start"] for w in Ws.values()) + start, 2); margin = round(sum(w["margin"] for w in Ws.values()), 2)
    P["wallets_archive"] = dict(ts=now.isoformat(timespec="seconds"), wallets=Ws); P.pop("wallets")
    A.update(start=start, cash=cash, margin=margin, touched=True)
    A["ledger"].append(dict(ts=now.isoformat(timespec="seconds"), type="COLLAPSE", trade_id="", amount=0.0, cash=cash, margin=margin, equity=round(cash + margin, 2), note=f"Extra per-strategy deposits removed: back to ONE shared wallet (start {start:,.0f}). Equity kept: {cash + margin:,.2f}", strategy=""))
    eqv = pk = start                                                   # real peak of the shared wallet from its closed trades (not the 7x-deposit peak)
    for t in sorted(P.get("closed", []), key=lambda t: t.get("closed") or ""): eqv += t.get("pnl_inr", 0.0); pk = max(pk, eqv)
    P["peak"] = round(max(pk, cash + margin), 2); sync(P); return True

def strat_rows(P, C=None):
    """Per-strategy results from closed trades (works with ONE shared wallet: the money is shared, the numbers are separate)."""
    rows = []; Cs = (C or {}).get("strategies", {})
    for n in sorted({t.get("strategy") for t in P.get("closed", []) if t.get("strategy")}):
        ts = sorted([t for t in P["closed"] if t.get("strategy") == n and t.get("R") is not None], key=lambda t: t.get("closed") or "")
        eqv = pk = dd = 0.0
        for t in ts: eqv += t.get("pnl_inr", 0.0); pk = max(pk, eqv); dd = max(dd, pk - eqv)
        w = sum(1 for t in ts if t["R"] > 0); mg = sum(t["margin_inr"] - t.get("margin_released", 0) for t in (P.get("pos") or {}).values() if t and t.get("strategy") == n)
        rows.append(dict(name=n, label=Cs.get(n, {}).get("label", n), n=len(ts), win=round(w * 100 / len(ts)) if ts else 0, avgR=round(sum(t["R"] for t in ts) / len(ts), 3) if ts else 0, net=round(eqv), dd=round(dd), open_margin=round(mg)))
    return rows
