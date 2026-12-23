"""V15: honest backtest of the 8 NEW intraday strategies (newstrats.py) with EXACTLY the code that runs live (same functions, same default settings from config.py).
Data: ~24 months of 1H candles of 10 liquid perpetuals (public OKX data, no key). Not tested here (no free history): order book, arbitrage, liquidations, CVD, absorption. The 2 daily ones were judged in V14.
Rules of the simulation: signal on the CLOSE of candle i (the function only sees candles up to i), entry at that close, then candle by candle: stop checked BEFORE target inside a candle (pessimistic),
expiry after 48 candles at the close. Costs: 0.05% fee + 0.02% slippage per side. One trade per coin+strategy at a time, 6h cooldown. Same 'minimum stop distance' filter as the live bot.
NO settings were tuned on this data (live defaults only), so the last 40% is a fair out-of-sample look; still 8 strategies are tried, so a strategy is only called PROMISING if
n >= 100, t-stat of mean R >= 2.5, AND both the first-60% and last-40% averages are positive. Funding payments are not modelled. Today's biggest coins are survivors.
Usage: python backtest_v15.py [months]"""
import sys, os, json, time, math, datetime as dt
import numpy as np, pandas as pd

FEE = 0.0005 + 0.0002
COINS = ("BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "AVAX", "LINK", "LTC")
WIN = 400


def hist1h(sym, months):
    import engine as E
    need = int(months * 30.4 * 24); out, after = [], ""
    while len(out) < need:
        q = dict(instId=f"{sym}-USDT-SWAP", bar="1H", limit=100)
        if after: q["after"] = after
        try: d = E._get("market/history-candles", **q)
        except Exception as e: print(sym, "fetch stopped:", e); break
        if not d: break
        out += d; after = d[-1][0]; time.sleep(0.12)
    df = pd.DataFrame([x[:6] for x in out], columns=["ts", "o", "h", "l", "c", "v"]).astype(float)
    return df.drop_duplicates("ts").sort_values("ts").reset_index(drop=True)


def prep(h1):
    """Same columns as the live bot (atr, er4, dir4, ret30d) but built from 1H candles; everything uses only closed candles."""
    import engine as E
    h1 = h1.copy(); h1["atr"] = E.atr_series(h1)
    g = (h1.ts // 14400000).astype(int); h4 = h1.groupby(g).agg(ts=("ts", "first"), o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), n=("c", "size")).reset_index(drop=True); h4["ts"] = (h4.ts // 14400000) * 14400000
    net = h4.c - h4.c.shift(30); h4["er"] = net.abs() / h4.c.diff().abs().rolling(30).sum(); h4["dir"] = np.sign(net)
    idx = np.searchsorted(h4.ts.values + 14400000, h1.ts.values + 3600000, side="right") - 1; j = np.clip(idx, 0, None)
    h1["er4"] = np.where(idx >= 0, h4.er.values[j], np.nan); h1["dir4"] = np.where(idx >= 0, h4.dir.values[j], 0); h1["ret30d"] = h1.c / h1.c.shift(720) - 1
    return h1


def daily_of(h1):
    g = (h1.ts // 86400000).astype(int); d = h1.groupby(g).agg(ts=("ts", "first"), o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), v=("v", "sum")).reset_index(drop=True)
    d["ts"] = (d.ts // 86400000) * 86400000; d["end"] = d.ts + 86400000; return d


def run_coin(args):
    sym, h1, btc, C, months = args
    import daily, newstrats as NS, strategies as ST
    DD = daily_of(h1); CUR = [0.0]
    daily.d1 = lambda s, ttl=0: DD[DD.end <= CUR[0]].reset_index(drop=True).drop(columns="end")      # only COMPLETED days up to 'now'
    NS._btc["df"] = btc; NS._btc["t"] = time.time() + 1e12
    n = len(h1); res = {k: [] for k in NS.INTRADAY}; msp = C.get("risk", {}).get("min_stop_pct", 0)
    for name in NS.INTRADAY:
        sc = C["strategies"][name]
        if sc.get("coins") and sym not in sc["coins"]: continue
        fn = ST.SIGNALS[name]; free_at = 0; cd = sc.get("cooldown_hours", 6); exp = int(sc.get("expiry_hours", 48))
        for i in range(WIN, n - exp - 2):
            if i < free_at: continue
            w = h1.iloc[i - WIN + 1:i + 1]; nxt = w.iloc[[-1]].copy(); nxt["ts"] += 3600000; nxt[["o", "h", "l"]] = nxt.c.values[0]; nxt["v"] = 0.0; w = pd.concat([w, nxt], ignore_index=True)       # dummy next candle (no future data)
            CUR[0] = float(h1.ts.iloc[i]) + 3600000; now = dt.datetime.fromtimestamp(CUR[0] / 1000 + 60, dt.timezone.utc)
            try: sg = fn(dict(h1=w, i=len(w) - 2, S=dict(market={}), now=now, tcls="HIGH", sym=sym), sc)
            except Exception as ex: print("signal error", name, sym, type(ex).__name__, str(ex)[:80]); continue
            if not sg: continue
            k, e, sl, tp, risk = sg["side"], sg["entry"], sg["sl"], sg["tp"], sg["risk"]
            if msp and abs(e - sl) / e * 100 < msp: continue
            hh, ll, cc = h1.h.values, h1.l.values, h1.c.values; out = None
            for m in range(i + 1, i + 1 + exp):
                if (ll[m] <= sl) if k == 1 else (hh[m] >= sl): px, kind = sl, "STOP"; out = (m, px, kind); break
                if (hh[m] >= tp) if k == 1 else (ll[m] <= tp): px, kind = tp, "TARGET"; out = (m, px, kind); break
            if out is None: m = i + exp; out = (m, float(cc[m]), "EXPIRY")
            m, px, kind = out; R = (k * (px - e) - 2 * FEE * e) / risk
            res[name].append(dict(sym=sym, ts=int(h1.ts.iloc[i]), side=k, R=round(float(R), 4), kind=kind, hold=m - i, risk_pct=round(risk / e * 100, 3)))
            free_at = max(m + 1, i + 1 + cd)
    print(sym, "done", {k: len(v) for k, v in res.items()}, flush=True); return res


def stats(tr):
    n = len(tr)
    if n == 0: return dict(n=0)
    R = np.array([t["R"] for t in tr]); w = R[R > 0]; l = R[R <= 0]; sd = R.std(ddof=1) if n > 1 else 0
    cum = np.cumsum(R); dd = float((np.maximum.accumulate(cum) - cum).max())
    be = 1 / (1 + (w.mean() / abs(l.mean()))) * 100 if len(w) and len(l) and l.mean() != 0 else None
    return dict(n=n, win=round(len(w) / n * 100, 1), meanR=round(float(R.mean()), 3), sumR=round(float(R.sum()), 1), pf=round(float(w.sum() / abs(l.sum())), 2) if len(l) and l.sum() != 0 else None,
                t=round(float(R.mean() / (sd / math.sqrt(n))), 2) if sd > 0 else 0.0, maxDD_R=round(dd, 1), breakeven_win=round(be, 1) if be else None, avg_hold_h=round(float(np.mean([t["hold"] for t in tr])), 1))


def main():
    months = float(sys.argv[1]) if len(sys.argv) > 1 else 24; import config, engine as E
    C = config.load(); synth = os.environ.get("SYNTH")
    data = {}
    for s in COINS:
        if synth:
            r = np.random.default_rng(abs(hash(s)) % 999); n = int(months * 730); ret = r.normal(0, 0.004, n); c = 100 * np.exp(np.cumsum(ret)); o = np.r_[c[0], c[:-1]]
            ts = 1_600_000_000_000 // 3600000 * 3600000 + np.arange(n) * 3600000.0
            data[s] = pd.DataFrame(dict(ts=ts, o=o, h=np.maximum(o, c) * 1.002, l=np.minimum(o, c) * 0.998, c=c, v=r.uniform(100, 1000, n)))
        else: data[s] = hist1h(s, months); print(s, len(data[s]), "bars", flush=True)
    btc = data["BTC"][["ts", "o", "h", "l", "c", "v"]].reset_index(drop=True)
    tasks = [(s, prep(d), btc, C, months) for s, d in data.items() if len(d) > WIN + 200]
    import multiprocessing as mp
    with mp.get_context("fork").Pool(min(len(tasks), os.cpu_count() or 2)) as P: outs = P.map(run_coin, tasks)
    allr = {}
    for o in outs:
        for k, v in o.items(): allr.setdefault(k, []).extend(v)
    t0, t1 = min(d.ts.iloc[0] for d in data.values()), max(d.ts.iloc[-1] for d in data.values()); cut = t0 + 0.6 * (t1 - t0)
    L = [f"V15 BACKTEST: 8 new intraday strategies, live code + live default settings, {len(data)} coins, {months:g} months of 1H data.",
         f"Period {dt.datetime.fromtimestamp(t0 / 1000, dt.timezone.utc):%Y-%m-%d} -> {dt.datetime.fromtimestamp(t1 / 1000, dt.timezone.utc):%Y-%m-%d}; split at {dt.datetime.fromtimestamp(cut / 1000, dt.timezone.utc):%Y-%m-%d} (first 60% / last 40%).",
         "Costs 0.07%/side. Stop is checked before target in the same candle. No tuning on this data. Funding not modelled.", ""]
    out = {}; prom = []
    for name in newstrats_names():
        tr = allr.get(name, []); a = [t for t in tr if t["ts"] < cut]; b = [t for t in tr if t["ts"] >= cut]
        S_, A, B = stats(tr), stats(a), stats(b); lg = stats([t for t in tr if t["side"] == 1]); sh = stats([t for t in tr if t["side"] == -1])
        ok = S_.get("n", 0) >= 100 and S_.get("t", 0) >= 2.5 and A.get("meanR", -1) > 0 and B.get("meanR", -1) > 0
        coin = {s: stats([t for t in tr if t["sym"] == s]) for s in COINS if any(t["sym"] == s for t in tr)}
        out[name] = dict(all=S_, first60=A, last40=B, long=lg, short=sh, by_coin=coin, promising=ok)
        if ok: prom.append(name)
        if not S_.get("n"): L.append(f"{name}: 0 trades"); continue
        L.append(f"{name}: n={S_['n']} win {S_['win']}% (breakeven {S_['breakeven_win']}%) avgR {S_['meanR']:+.3f} PF {S_['pf']} t={S_['t']} sumR {S_['sumR']:+.1f} maxDD {S_['maxDD_R']}R hold {S_['avg_hold_h']}h")
        L.append(f"    first60: n={A.get('n', 0)} avgR {A.get('meanR', 0):+.3f} | last40: n={B.get('n', 0)} avgR {B.get('meanR', 0):+.3f} | LONG n={lg.get('n', 0)} {lg.get('meanR', 0):+.3f} | SHORT n={sh.get('n', 0)} {sh.get('meanR', 0):+.3f}  -> {'PROMISING' if ok else 'not proven'}")
    # ---- by market type (the same regime module as the live tool, but without the coin-breadth input; BTC candles only, causal)
    import regime as RG
    B = data["BTC"].reset_index(drop=True); bts = B.ts.values; rc = {}
    def reg_at(ts):
        j = int(np.searchsorted(bts, ts, side="right") - 1)
        if j < 300: return None
        if j not in rc:
            w = B.iloc[j - 299:j + 1].copy(); nx = w.iloc[[-1]].copy(); nx["ts"] += 3600000; w = pd.concat([w, nx], ignore_index=True)
            try: rc[j] = RG.classify(w, None)["trend"]
            except Exception: rc[j] = None
        return rc[j]
    for tr in allr.values():
        for t in tr: t["reg"] = reg_at(t["ts"])
    share = {}
    for j in range(300, len(B), 24): r = reg_at(float(bts[j])); share[r] = share.get(r, 0) + 1
    tot = max(sum(share.values()), 1); TN = {"UP": "UPTREND", "DOWN": "DOWNTREND", "RANGE": "SIDEWAYS"}
    L += ["MARKET TYPE (BTC) share of time: " + ", ".join(f"{TN.get(k, k)} {v * 100 // tot}%" for k, v in sorted(share.items(), key=lambda kv: -kv[1]) if k), "",
          "STRATEGY x MARKET TYPE (avg R after costs, n trades, t-stat). Cells with n<60 are noise. 8 strategies x 3 types = 24 cells: some will look good by luck.", ""]
    reg_out = {}
    for name in newstrats_names():
        row = []
        for tr_ in ("UP", "DOWN", "RANGE"):
            x = stats([t for t in allr.get(name, []) if t.get("reg") == tr_]); reg_out.setdefault(name, {})[tr_] = x
            row.append(f"{TN[tr_]}: " + (f"{x['meanR']:+.3f}R n={x['n']} t={x['t']}" if x.get("n") else "n=0"))
        L.append(f"{name}: " + " | ".join(row))
    out["_by_regime"] = reg_out; out["_regime_share"] = share
    L += ["", "VERDICT: " + (("PROMISING (still only a backtest, not a promise): " + ", ".join(prom)) if prom else "NO strategy passed (n>=100, t>=2.5, both periods positive). Treat all of them as unproven; see live paper results."),
          "Remember: 8 strategies were tried, so one can look good by luck. A pass here only earns a small-risk live test."]
    json.dump(out, open("backtest_v15_results.json", "w"), indent=1); open("backtest_v15_summary.txt", "w").write("\n".join(L)); print("\n".join(L))


def newstrats_names():
    import newstrats as NS; return list(NS.INTRADAY)


if __name__ == "__main__": main()
