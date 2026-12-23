"""Regime router (added 23 Dec): uses the market-nature label (UPTREND / DOWNTREND / SIDEWAYS) to keep a strategy OUT of market types where it has really been losing - on its OWN live results.
How: for every cell (strategy, side, market type) the last live trades are judged. With >= min_trades trades, mean R <= block_mean_R and z <= block_z the cell is CLOSED: new signals there become 'regime' shadows
(tracked, no trade, no Telegram spam). It re-opens when the last `reopen_shadows` shadows of that cell show mean R >= reopen_mean_R and z >= reopen_z.
Honest note: there is NO built-in belief like 'trend strategies must win in uptrends'; it only acts on evidence, so with little data it blocks nothing (the default is: trade). `manual_block` lets you force a block."""
import math, statistics as stt

def cell(name, k, trend): return f"{name}|{'L' if k == 1 else 'S'}|{trend}"

def _stats(x):
    n = len(x); m = sum(x) / n if n else 0.0; se = stt.stdev(x) / math.sqrt(n) if n > 1 else 0.0
    return n, m, (m / se if se > 1e-9 else 0.0)

def blocked(P, C, name, k, now):
    cfg = C.get("regime_router") or {}
    if not cfg.get("enabled"): return None
    tr = (P.get("regime") or {}).get("trend")
    if not tr or name in (cfg.get("exclude") or []): return None
    if name in ((cfg.get("manual_block") or {}).get(tr) or []): return f"manual: {name} ko {tr} market me band rakha hai"
    c = cell(name, k, tr); G = P.setdefault("router", {}); g = G.setdefault(c, dict(closed=False, since=""))
    if not g["closed"]:
        live = [t["R"] for t in P.get("closed", []) if t.get("strategy") == name and t.get("side") == k and (t.get("regime") or {}).get("trend") == tr and t.get("R") is not None and (t.get("closed") or "") > g["since"]][-cfg.get("window", 30):]
        n, m, z = _stats(live)
        if n >= cfg.get("min_trades", 30) and m <= cfg.get("block_mean_R", -0.10) and z <= cfg.get("block_z", -1.5):
            g.update(closed=True, since=now.isoformat(timespec="seconds"), why=f"{n} live trade, avg {m:+.2f}R, z {z:+.1f}"); P.setdefault("router_log", []).append([now.isoformat(timespec="seconds"), c, "CLOSED", g["why"]])
        else: return None
    sh = []
    for s in P.get("shadow", []):
        if s.get("regime_cell") != c: continue
        if "R" not in s: break
        sh.append(float(s["R"]))
    n, m, z = _stats(sh[-cfg.get("reopen_shadows", 20):])
    if n >= cfg.get("reopen_shadows", 20) and m >= cfg.get("reopen_mean_R", 0.15) and z >= cfg.get("reopen_z", 1.5):
        g.update(closed=False, since=now.isoformat(timespec="seconds")); P.setdefault("router_log", []).append([now.isoformat(timespec="seconds"), c, "REOPENED", f"{n} shadow, avg {m:+.2f}R"]); del P["router_log"][:-200]; return None
    return f"regime-router: {name} {'LONG' if k == 1 else 'SHORT'} ko {tr} market me live results kharab the ({g.get('why', '')})"
