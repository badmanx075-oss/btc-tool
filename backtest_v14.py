"""V14: seven NEW strategy families, judged honestly on ~5 years of DAILY data for ~20 liquid perpetuals (public OKX data, no key).
Why daily/slow: the 1H strategies paid more in fees than they earned (gross P&L ~ 0). Slow strategies trade rarely, so fees matter much less, and these are the families with the best published evidence in crypto.
Families: (A) Donchian breakout, (B) time-series momentum, (C) cross-sectional momentum, (D) short-term reversal, (E) RSI(2) mean reversion with trend filter, (F) Bollinger squeeze breakout, (G) EMA trend cross.
Method (same spirit as V12/V13): every setting is judged on the FIRST 60% of the dates (train); the best-on-train setting of each family is then judged on the unseen last 40% (test). Test is never used for choosing.
Costs: 0.05% fee + 0.02% slippage per side on every change of position. Positions are decided at the close of day t and earn day t+1 (no look-ahead). Equal weight, gross exposure <= 1.
A family is only called PROMISING if on the test part: Sharpe >= 0.8, the market-beta-adjusted alpha has t >= 2.0 (so riding a bull market does not count), and both halves of the test are positive.
Known limits (printed in the result): today's biggest coins are survivors (flatters long-only), perpetual funding payments are not modelled (they cost longs in bull markets), ~70 settings are tried so some will look good by luck."""
import sys, json, math, time
import numpy as np, pandas as pd

FEE = 0.0005 + 0.0002                      # per side: taker fee + slippage
COINS = ("BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "AVAX", "LINK", "DOT", "LTC", "BCH", "TRX", "ATOM", "UNI", "NEAR", "FIL", "ETC", "XLM", "AAVE")
ANN = 365


def hist1d_sym(sym, days):
    import engine as E
    out, after = [], ""
    while len(out) < days:
        q = dict(instId=f"{sym}-USDT-SWAP", bar="1D", limit=100)
        if after: q["after"] = after
        try: d = E._get("market/history-candles", **q)
        except Exception as e: print(sym, "fetch stopped:", e); break
        if not d: break
        out += d; after = d[-1][0]; time.sleep(0.12)
    df = pd.DataFrame([x[:6] for x in out], columns=["ts", "o", "h", "l", "c", "v"]).astype(float)
    return df.drop_duplicates("ts").sort_values("ts").reset_index(drop=True)


# ---------------------------------------------------------------- signal families: each returns a weight DataFrame (rows = days, columns = coins), decided at that day's close
def _avail(C, look):                                          # a coin can only be traded once it has `look` days of history
    return C.notna().rolling(look, min_periods=look).sum().ge(look)


def _norm(pos, ok):                                           # per-coin positions in {-1,0,1} -> weights with gross exposure <= 1
    pos = pos.where(ok, 0.0).fillna(0.0); n = ok.sum(axis=1).clip(lower=1)
    return pos.div(n, axis=0)


def fam_donchian(C, N, long_short):
    M = max(N // 2, 5); hi, lo = C.rolling(N).max().shift(1), C.rolling(N).min().shift(1); xh, xl = C.rolling(M).max().shift(1), C.rolling(M).min().shift(1)
    pos = pd.DataFrame(0.0, index=C.index, columns=C.columns); cur = pd.Series(0.0, index=C.columns)
    for t in range(len(C)):
        c = C.iloc[t]
        up = c > hi.iloc[t]; dn = c < lo.iloc[t]
        ex_l = (cur > 0) & (c < xl.iloc[t]); ex_s = (cur < 0) & (c > xh.iloc[t])
        cur = cur.mask(ex_l | ex_s, 0.0); cur = cur.mask(up & (cur <= 0), 1.0)
        if long_short: cur = cur.mask(dn & (cur >= 0), -1.0)
        else: cur = cur.mask(dn & (cur > 0), 0.0)
        pos.iloc[t] = cur.values
    return _norm(pos, _avail(C, N + 1))


def fam_tsmom(C, L, long_short):
    s = np.sign(C / C.shift(L) - 1.0); s = s if long_short else s.clip(lower=0)
    return _norm(s, _avail(C, L + 1))


def _xs(C, score, hold, frac, long_short):
    w = pd.DataFrame(0.0, index=C.index, columns=C.columns); cur = pd.Series(0.0, index=C.columns)
    for t in range(len(C)):
        if t % hold == 0:
            sc = score.iloc[t].dropna()
            if len(sc) >= 6:
                k = max(int(math.ceil(frac * len(sc))), 1); order = sc.sort_values(); cur = pd.Series(0.0, index=C.columns)
                if long_short: cur[order.index[-k:]] = 0.5 / k; cur[order.index[:k]] = -0.5 / k
                else: cur[order.index[-k:]] = 1.0 / k
            else: cur = pd.Series(0.0, index=C.columns)
        w.iloc[t] = cur.values
    return w


def fam_xsmom(C, L, hold, long_short): return _xs(C, C / C.shift(L) - 1.0, hold, 0.3, long_short)
def fam_reversal(C, L, hold): return _xs(C, -(C / C.shift(L) - 1.0), hold, 0.3, True)


def _rsi(C, n):
    d = C.diff(); up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def fam_rsi2(C, lo, sma, shorts):
    r = _rsi(C, 2); m = C.rolling(sma).mean(); pos = pd.DataFrame(0.0, index=C.index, columns=C.columns); cur = pd.Series(0.0, index=C.columns)
    for t in range(len(C)):
        rt, c, mt = r.iloc[t], C.iloc[t], m.iloc[t]
        cur = cur.mask((cur > 0) & (rt > 60), 0.0).mask((cur < 0) & (rt < 40), 0.0)
        cur = cur.mask((cur == 0) & (rt < lo) & (c > mt), 1.0)
        if shorts: cur = cur.mask((cur == 0) & (rt > 100 - lo) & (c < mt), -1.0)
        pos.iloc[t] = cur.values
    return _norm(pos, _avail(C, sma + 2))


def fam_squeeze(C, pct, shorts):
    mid = C.rolling(20).mean(); sd = C.rolling(20).std(ddof=0); width = (4 * sd) / mid; rank = width.rolling(120).apply(lambda x: (x[-1] >= x).mean(), raw=True)
    sq = (rank <= pct / 100).astype(float).rolling(5).max() > 0; up, dn = mid + 2 * sd, mid - 2 * sd
    pos = pd.DataFrame(0.0, index=C.index, columns=C.columns); cur = pd.Series(0.0, index=C.columns)
    for t in range(len(C)):
        c, mt = C.iloc[t], mid.iloc[t]
        cur = cur.mask((cur > 0) & (c < mt), 0.0).mask((cur < 0) & (c > mt), 0.0)
        cur = cur.mask((cur == 0) & sq.iloc[t] & (c > up.iloc[t]), 1.0)
        if shorts: cur = cur.mask((cur == 0) & sq.iloc[t] & (c < dn.iloc[t]), -1.0)
        pos.iloc[t] = cur.values
    return _norm(pos, _avail(C, 141))


def fam_ema(C, f, s, long_short):
    d = np.sign(C.ewm(span=f, adjust=False).mean() - C.ewm(span=s, adjust=False).mean()); d = d if long_short else d.clip(lower=0)
    return _norm(d, _avail(C, s + 1))


def grid():
    g = []
    for N in (20, 40, 55, 100):
        for ls in (False, True): g.append(("A Donchian breakout", f"N{N}/{'long-short' if ls else 'long-only'}", lambda C, N=N, ls=ls: fam_donchian(C, N, ls)))
    for L in (20, 40, 60, 90, 120, 180):
        for ls in (False, True): g.append(("B Time-series momentum", f"L{L}/{'long-short' if ls else 'long-only'}", lambda C, L=L, ls=ls: fam_tsmom(C, L, ls)))
    for L in (7, 14, 30, 60, 90):
        for h in (7, 14):
            for ls in (False, True): g.append(("C Cross-sectional momentum", f"L{L}/hold{h}/{'long-short' if ls else 'long-only'}", lambda C, L=L, h=h, ls=ls: fam_xsmom(C, L, h, ls)))
    for L in (1, 2, 3):
        for h in (1, 2, 3): g.append(("D Short-term reversal", f"L{L}/hold{h}", lambda C, L=L, h=h: fam_reversal(C, L, h)))
    for lo in (5, 10, 15):
        for sm in (100, 200):
            for sh in (False, True): g.append(("E RSI2 mean reversion", f"rsi<{lo}/sma{sm}/{'with-shorts' if sh else 'long-only'}", lambda C, lo=lo, sm=sm, sh=sh: fam_rsi2(C, lo, sm, sh)))
    for pct in (10, 20):
        for sh in (False, True): g.append(("F Bollinger squeeze breakout", f"squeeze<{pct}pct/{'long-short' if sh else 'long-only'}", lambda C, pct=pct, sh=sh: fam_squeeze(C, pct, sh)))
    for f, s in ((10, 30), (20, 50), (50, 200)):
        for ls in (False, True): g.append(("G EMA trend cross", f"{f}/{s}/{'long-short' if ls else 'long-only'}", lambda C, f=f, s=s, ls=ls: fam_ema(C, f, s, ls)))
    return g


# ---------------------------------------------------------------- evaluation
def port_returns(C, W):
    R = C.pct_change().fillna(0.0); P = W.shift(1).fillna(0.0)
    gross = (P * R).sum(axis=1); cost = FEE * P.diff().abs().fillna(P.abs()).sum(axis=1)
    return gross - cost, P.diff().abs().sum(axis=1)


def metrics(r, turn=None):
    r = pd.Series(r).dropna(); n = len(r)
    if n < 60 or r.std(ddof=1) == 0: return dict(n=n)
    m, sd = float(r.mean()), float(r.std(ddof=1)); eq = (1 + r).cumprod(); dd = float((eq / eq.cummax() - 1).min())
    out = dict(n=n, ann_ret_pct=round(m * ANN * 100, 1), ann_vol_pct=round(sd * math.sqrt(ANN) * 100, 1), sharpe=round(m / sd * math.sqrt(ANN), 2), t=round(m / (sd / math.sqrt(n)), 2), max_dd_pct=round(dd * 100, 1), total_ret_pct=round(float(eq.iloc[-1] - 1) * 100, 1))
    if turn is not None: out["turnover_per_year"] = round(float(pd.Series(turn).loc[r.index].mean()) * ANN, 1)
    return out


def alpha_t(r, bench):
    d = pd.concat([r, bench], axis=1).dropna(); d.columns = ["y", "x"]
    if len(d) < 60 or d.x.std() == 0: return dict()
    X = np.c_[np.ones(len(d)), d.x.values]; b, res, *_ = np.linalg.lstsq(X, d.y.values, rcond=None); e = d.y.values - X @ b
    s2 = e @ e / (len(d) - 2); cov = s2 * np.linalg.inv(X.T @ X); return dict(alpha_ann_pct=round(float(b[0]) * ANN * 100, 1), alpha_t=round(float(b[0] / math.sqrt(cov[0, 0])), 2), beta=round(float(b[1]), 2))


def run(closes, split_frac=0.6):
    C = closes.sort_index(); cnt = C.notna().sum(axis=1); C = C[cnt >= 3]
    split = C.index[int(len(C) * split_frac)]; mid = C.index[int(len(C) * (split_frac + 1) / 2)]
    ew = (C.pct_change().fillna(0.0)).where(C.notna()).mean(axis=1)                         # equal-weight buy&hold of the available coins = the "market"
    tr, te = lambda s: s[s.index < split], lambda s: s[s.index >= split]
    bench = dict(equal_weight_buy_hold_test=metrics(te(ew)), equal_weight_buy_hold_train=metrics(tr(ew)))
    rows = []
    for fam, name, fn in grid():
        try: W = fn(C); r, turn = port_returns(C, W)
        except Exception as e: print("failed", fam, name, type(e).__name__, e); continue
        rows.append(dict(family=fam, rule=name, train=metrics(tr(r), tr(turn)), test=metrics(te(r), te(turn)), test_h1=metrics(te(r)[te(r).index < mid]), test_h2=metrics(te(r)[te(r).index >= mid]), alpha_test=alpha_t(te(r), te(ew))))
    fams = {}
    for row in rows: fams.setdefault(row["family"], []).append(row)
    summary = []
    for fam, rs in fams.items():
        ok = [x for x in rs if x["train"].get("n", 0) >= 300 and x["test"].get("n", 0) >= 150]
        if not ok: summary.append(dict(family=fam, verdict="NOT ENOUGH DATA")); continue
        best = max(ok, key=lambda x: x["train"].get("sharpe", -9)); te_, a = best["test"], best["alpha_test"]
        passes = (te_.get("sharpe", -9) >= 0.8 and a.get("alpha_t", -9) >= 2.0 and best["test_h1"].get("sharpe", -9) > 0 and best["test_h2"].get("sharpe", -9) > 0)
        summary.append(dict(family=fam, combos=len(ok), pct_combos_positive_on_test=round(100 * sum(x["test"].get("sharpe", -9) > 0 for x in ok) / len(ok), 1), chosen_on_train=best["rule"], train=best["train"], test=te_, test_h1=best["test_h1"], test_h2=best["test_h2"], alpha_test=a,
                            verdict="PROMISING (paper-trade it first)" if passes else "NOT PROVEN"))
    promising = [s for s in summary if s["verdict"].startswith("PROMISING")]
    verdict = f"{len(promising)} of {len(summary)} families look promising: " + ", ".join(s["family"] for s in promising) if promising else "NO FAMILY PASSED the strict out-of-sample test"
    res = dict(coins=list(C.columns), days=len(C), first_day=str(C.index[0])[:10], split_day=str(split)[:10], last_day=str(C.index[-1])[:10], costs_per_side_pct=FEE * 100, benchmark=bench, verdict=verdict, families=summary, all_combos=rows,
               caveats=["survivorship: today's biggest coins only (flatters long-only)", "perpetual funding payments not modelled", f"{len(rows)} settings tried: some look good by luck, that is why only best-on-TRAIN is judged on TEST", "daily close fills assumed (slippage is in the 0.02% cost)"])
    return res


def main(days=2000, coins=COINS, loader=hist1d_sym):
    cols = {}
    for s in coins:
        try:
            df = loader(s, days).reset_index(drop=True)
            if len(df) >= 400: cols[s] = pd.Series(df.c.values, index=pd.to_datetime(df.ts.values, unit="ms").normalize())
            print(s, len(df), "days")
        except Exception as e: print(s, "failed", type(e).__name__, e)
    if len(cols) < 6: print("too few coins loaded"); return None
    res = run(pd.DataFrame(cols))
    json.dump(res, open("backtest_v14_results.json", "w"), indent=1)
    lines = [f"V14 daily-strategy backtest | {res['first_day']} -> {res['last_day']} | train/test split {res['split_day']} | {len(res['coins'])} coins", f"VERDICT: {res['verdict']}",
             f"Market (equal-weight buy&hold) on test: {json.dumps(res['benchmark']['equal_weight_buy_hold_test'])}", ""]
    for s in res["families"]:
        if "test" not in s: lines.append(f"{s['family']}: {s['verdict']}"); continue
        lines.append(f"{s['family']}: {s['verdict']} | chose {s['chosen_on_train']} | {s['pct_combos_positive_on_test']}% of its settings positive on test")
        lines.append(f"   train sharpe {s['train'].get('sharpe')} | TEST sharpe {s['test'].get('sharpe')} ret {s['test'].get('ann_ret_pct')}%/yr dd {s['test'].get('max_dd_pct')}% | alpha_t {s['alpha_test'].get('alpha_t')} beta {s['alpha_test'].get('beta')} | halves {s['test_h1'].get('sharpe')}/{s['test_h2'].get('sharpe')}")
    open("backtest_v14_summary.txt", "w").write("\n".join(lines) + "\n\nCaveats: " + "; ".join(res["caveats"]) + "\n")
    print("\n".join(lines)); return res


if __name__ == "__main__": main(int(sys.argv[1]) if len(sys.argv) > 1 else 2000)
