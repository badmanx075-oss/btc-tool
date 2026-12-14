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
        for name in sorted(set(names) | {t.get("strategy") for t in closed if t.get("strategy")}):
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
    Ws = P.get("wallets") or {}
    if not Ws: return summary(P)
    L = ["💼 STRATEGY WALLETS (har strategy ka apna paisa)"]; tot = 0; st = 0
    for n, W in sorted(Ws.items()):
        e = eq(W); tot += e; st += W["start"]; ts = [t for t in P.get("closed", []) if t.get("strategy") == n]; wins = sum(1 for t in ts if t.get("R", 0) > 0)
        lab = ((C or {}).get("strategies", {}).get(n) or {}).get("label", n)
        L.append(f"{'🟢' if e >= W['start'] else '🔴'} {lab}: ₹{e:,.0f} ({(e / W['start'] - 1) * 100:+.1f}%) | trades {len(ts)} win {wins * 100 // max(len(ts), 1)}% | max DD {W.get('max_dd_pct', 0)}% | open ₹{W['margin']:,.0f}")
    L.append(f"\nTOTAL: ₹{tot:,.0f} ({(tot / st - 1) * 100:+.1f}% on ₹{st:,.0f})"); return "\n".join(L)
