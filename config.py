"""Every tunable setting lives here. Change it by editing config.json on GitHub, or from Telegram with /set. No code change needed."""
import json, os, copy, datetime as dt
PATH = os.environ.get("BTC_CONFIG") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
DEFAULTS = {
    "wallet": {"start_inr": 50000, "leverage": 3, "fee_rate_per_side": 0.0005, "max_open_positions": 5, "max_open_per_strategy": 5, "per_strategy_wallets": True, "per_strategy_start_inr": 50000, "qty_step": 0.0001},
    "alerts": {"paper_open": True, "paper_close": True, "stage_alerts": True, "feedback_buttons": True, "advice": True, "signals": True, "reversal": True,
               "learning": True, "digest": True, "setup": True, "move": True, "flow": True, "confirm": True, "timing": True, "milestone": True, "morning": True, "evening": True, "weekly": True},
    "assets": {"extra": ["ETH", "SOL"], "strategies": ["trend_pullback", "session_breakout", "bb_rsi_vol", "donchian_trend", "rsi2_pullback", "liq_sweep_mss", "vwap_profile", "mtf_confluence", "breakout_retest", "zscore_reversion", "momentum_accel", "vol_squeeze", "btc_eth_rs", "tsmom_daily", "ema_cross_daily"]},      # extra coins traded from the SAME wallet (data: OKX/Bybit public, no key). extra = full analysis stored for these
    "universe": {"enabled": True, "max_coins": 100, "min_vol_usd": 5000000, "fetch_budget_s": 150},        # ALL liquid USDT perpetuals (top by 24h volume) get indication + paper trading; raise max_coins up to 300 for everything
    "regime_router": {"enabled": True, "min_trades": 30, "window": 30, "block_mean_R": -0.10, "block_z": -1.5, "reopen_shadows": 20, "reopen_mean_R": 0.15, "reopen_z": 1.5, "manual_block": {"DOWN": ["momentum_accel"], "RANGE": ["zscore_reversion"]}, "exclude": ["donchian_trend", "rsi2_pullback", "tsmom_daily", "ema_cross_daily"]},
    "auto_gate": {"enabled": True, "window": 20, "min_trades": 20, "max_mean_R": -0.2, "max_z": -1.5, "reopen_shadows": 30, "reopen_mean_R": 0.20, "reopen_z": 2.0, "cooldown_hours": 72, "probation_trades": 10, "exclude": ["donchian_trend", "rsi2_pullback", "tsmom_daily", "ema_cross_daily"]},      # each (strategy, side) bucket is paused automatically when its own last 20 live trades are clearly losing; shadows decide when it re-opens (gate.py)
    "schedule": {"morning_hour": 8, "evening_hour": 20, "listen_seconds": 210, "digest_hours": 3},
    "timing": {"skip_low_activity": False, "window_alerts": True},
    "risk": {"max_daily_loss_pct": 3.0, "min_methods_agree": 0, "min_stop_pct": 0.5},
    "exits": {"smart_exit": True, "min_profit_R": 1.0, "exhaustion_min": 70, "stall_hours": 10, "stall_band_R": 0.3, "use_expected_move": False},
    "strategies": {
        "trend_pullback": {"enabled": True, "label": "Trend Pullback", "risk_pct": 0.5, "long_risk_mult": 0.5, "stop_atr": 3.0, "target_r": 4.0, "expiry_hours": 120, "cooldown_hours": 24},
        "early_signal": {"enabled": False, "label": "Early Signal (experimental)", "risk_pct": 0.25, "block_hours_utc": [1, 2, 3, 4, 5, 6, 7], "min_score": 65, "partial_pct": 50, "expiry_hours": 72, "cooldown_hours": 1},
        "session_breakout": {"enabled": True, "label": "Session Breakout (experimental)", "risk_pct": 0.3, "box_hours": 6, "vol_mult": 1.3, "stop_min_atr": 1.0, "stop_max_atr": 2.5, "target_r": 2.0, "expiry_hours": 24, "cooldown_hours": 6},
        "confluence": {"enabled": False, "label": "Multi-Method Confluence (experimental)", "risk_pct": 0.4, "need": 4, "net_min": 35, "stop_min_atr": 1.2, "stop_max_atr": 3.0, "target_r": 2.0, "expiry_hours": 48, "cooldown_hours": 12},
        "bb_rsi_vol": {"enabled": True, "label": "BB + RSI + Volume (experimental)", "risk_pct": 0.3, "bb_len": 20, "bb_mult": 2.0, "rsi_len": 14, "rsi_os": 30, "rsi_ob": 70, "vol_mult": 1.5, "trend_guard": True, "guard_er": 0.5, "stop_min_atr": 0.8, "stop_max_atr": 2.0, "target_r": 1.5, "expiry_hours": 24, "cooldown_hours": 4},
        "donchian_trend": {"enabled": True, "label": "Donchian Trend (daily)", "risk_pct": 0.2, "entry_days": 20, "exit_days": 10, "max_stop_pct": 25, "expiry_hours": 720, "cooldown_hours": 48, "max_open": 8, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","DOT","LTC","BCH","TRX","ATOM","UNI","NEAR","FIL","ETC","XLM","AAVE"]},
        "rsi2_pullback": {"enabled": True, "label": "RSI2 Pullback (daily)", "risk_pct": 0.2, "rsi_max": 5, "exit_rsi": 60, "sma_days": 200, "stop_atr": 3.0, "max_stop_pct": 25, "expiry_hours": 240, "cooldown_hours": 24, "max_open": 8, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","DOT","LTC","BCH","TRX","ATOM","UNI","NEAR","FIL","ETC","XLM","AAVE"]},
        "liq_sweep_mss": {"enabled": True, "label": "Liquidity Sweep + MSS (new)", "risk_pct": 0.3, "lookback": 36, "target_r": 2.0, "stop_min_atr": 0.8, "stop_max_atr": 3.0, "expiry_hours": 48, "cooldown_hours": 6, "max_open": 3, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","LTC"]},
        "vwap_profile": {"enabled": False, "label": "Value Area + VWAP (new)", "risk_pct": 0.3, "stop_min_atr": 0.8, "target_r": 2.0, "stop_min_atr": 0.8, "stop_max_atr": 3.0, "expiry_hours": 48, "cooldown_hours": 6, "max_open": 3, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","LTC"]},
        "mtf_confluence": {"enabled": True, "label": "Multi-Timeframe Confluence (new)", "risk_pct": 0.3, "er_min": 0.25, "target_r": 2.0, "stop_min_atr": 0.8, "stop_max_atr": 3.0, "expiry_hours": 48, "cooldown_hours": 6, "max_open": 3, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","LTC"]},
        "breakout_retest": {"enabled": False, "label": "Breakout + Retest (new)", "risk_pct": 0.3, "vol_mult": 1.3, "target_r": 2.0, "stop_min_atr": 0.8, "stop_max_atr": 3.0, "expiry_hours": 48, "cooldown_hours": 6, "max_open": 3, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","LTC"]},
        "zscore_reversion": {"enabled": False, "label": "Z-Score Mean Reversion (new)", "risk_pct": 0.3, "z_entry": 2.5, "er_max": 0.30, "target_r": 2.0, "stop_min_atr": 0.8, "stop_max_atr": 3.0, "expiry_hours": 48, "cooldown_hours": 6, "max_open": 3, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","LTC"]},
        "momentum_accel": {"enabled": True, "label": "Momentum Acceleration (new)", "risk_pct": 0.3, "roc_n": 12, "er_min": 0.30, "target_r": 2.0, "stop_min_atr": 0.8, "stop_max_atr": 3.0, "expiry_hours": 48, "cooldown_hours": 6, "max_open": 3, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","LTC"]},
        "vol_squeeze": {"enabled": False, "label": "Volatility Squeeze Expansion (new)", "risk_pct": 0.3, "vol_mult": 1.3, "target_r": 2.0, "stop_min_atr": 0.8, "stop_max_atr": 3.0, "expiry_hours": 48, "cooldown_hours": 6, "max_open": 3, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","LTC"]},
        "btc_eth_rs": {"enabled": True, "label": "BTC/ETH Relative Strength (new)", "risk_pct": 0.3, "z_entry": 2.0, "min_corr": 0.5, "target_r": 2.0, "stop_min_atr": 0.8, "stop_max_atr": 3.0, "expiry_hours": 48, "cooldown_hours": 6, "max_open": 3, "coins": ["ETH"]},
        "tsmom_daily": {"enabled": True, "label": "Momentum 20d (daily, new)", "risk_pct": 0.2, "lookback_days": 20, "stop_atr": 3.0, "max_stop_pct": 25, "expiry_hours": 720, "cooldown_hours": 48, "max_open": 8, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","DOT","LTC","BCH","TRX","ATOM","UNI","NEAR","FIL","ETC","XLM","AAVE"]},
        "ema_cross_daily": {"enabled": True, "label": "EMA 10/30 cross (daily, new)", "risk_pct": 0.2, "fast": 10, "slow": 30, "stop_atr": 3.0, "max_stop_pct": 25, "expiry_hours": 720, "cooldown_hours": 48, "max_open": 8, "coins": ["BTC","ETH","SOL","BNB","XRP","DOGE","ADA","AVAX","LINK","DOT","LTC","BCH","TRX","ATOM","UNI","NEAR","FIL","ETC","XLM","AAVE"]},
        "analog_edge": {"enabled": False, "label": "Analog Engine (experimental)", "risk_pct": 0.3, "stop_atr": 1.5, "target_r": 1.5, "expiry_hours": 12, "cooldown_hours": 4, "require_validated": True}}}
LIMITS = {"lookback": (12, 100), "z_entry": (1, 5), "z_window": (20, 100), "roc_n": (4, 48), "target_r": (1, 5), "stop_min_atr": (0.3, 3), "stop_max_atr": (1, 6), "min_corr": (0, 1), "er_min": (0, 1), "er_max": (0, 1), "vol_mult": (1, 4), "lookback_days": (5, 60), "per_strategy_wallets": (0, 1), "entry_days": (5, 100), "exit_days": (3, 50), "rsi_max": (1, 20), "exit_rsi": (30, 90), "sma_days": (50, 300), "max_open": (1, 20), "max_stop_pct": (1, 50), "per_strategy_start_inr": (1000, 100000000), "max_open_per_strategy": (1, 20), "start_inr": (1000, 10000000), "leverage": (1, 20), "fee_rate_per_side": (0, 0.005), "max_open_positions": (1, 10), "qty_step": (0.00001, 0.01), "risk_pct": (0.05, 5), "long_risk_mult": (0.1, 1),
          "stop_atr": (0.5, 10), "max_coins": (0, 300), "digest_hours": (0, 48), "min_vol_usd": (0, 1e10), "fetch_budget_s": (20, 300), "bb_len": (5, 100), "bb_mult": (0.5, 5), "rsi_len": (2, 50), "rsi_os": (5, 50), "rsi_ob": (50, 95), "vol_mult": (0.5, 10), "guard_er": (0.1, 1), "stop_min_atr": (0.1, 5), "stop_max_atr": (0.5, 10), "target_r": (0.5, 20), "expiry_hours": (1, 720), "cooldown_hours": (0, 168), "partial_pct": (10, 90), "min_score": (40, 95),
          "max_daily_loss_pct": (0.5, 50), "min_methods_agree": (0, 7), "min_stop_pct": (0, 5), "exhaustion_min": (30, 100), "min_profit_R": (0.2, 10), "stall_hours": (2, 120), "stall_band_R": (0.05, 1.5), "need": (2, 7), "net_min": (10, 90), "box_hours": (3, 24), "vol_mult": (1, 5), "stop_min_atr": (0.3, 5), "stop_max_atr": (0.5, 10), "morning_hour": (0, 23), "evening_hour": (0, 23), "listen_seconds": (0, 250)}

def _merge(a, b):
    out = copy.deepcopy(a)
    for k, v in b.items(): out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out

def load():
    try: over = json.load(open(PATH))
    except Exception: over = {}
    return _merge(DEFAULTS, over)
get = load

def snapshot(C, name): return copy.deepcopy(dict(C["strategies"][name], leverage=C["wallet"]["leverage"], fee_per_side=C["wallet"]["fee_rate_per_side"]))
def ist(now, C=None): return (now + dt.timedelta(hours=5, minutes=30)).strftime("%d %b %H:%M")
def pdec(x):
    """Decimals for a price: 4 significant digits for tiny coins (PEPE 0.00001234), whole dollars for BTC."""
    a = abs(float(x or 0))
    if a >= 1000: return 0
    if a >= 10: return 2
    if a >= 1: return 3
    if a >= 0.1: return 4
    if a <= 0: return 2
    import math
    return min(10, -math.floor(math.log10(a)) + 3)
def pf(x):
    """Price text with sensible decimals for any coin (BTC 74,500 | SOL 150.25 | DOGE 0.1523 | PEPE 0.00001234)."""
    try: x = float(x)
    except Exception: return "n/a"
    return f"{x:,.{pdec(x)}f}"
def rp(x):
    x = float(x); return round(x, 1) if abs(x) >= 100 else float(f"{x:.6g}")
def inr(x): return f"{'-' if x < 0 else ''}₹{abs(x):,.0f}"

def _find(name):
    C = load()
    if "." in name: return ("strategies." + name) if name.split(".")[0] in C["strategies"] else name
    hits = [f"{sec}.{name}" if sec != "strategies" else None for sec in ("wallet", "alerts", "schedule", "timing", "risk", "exits") if name in C[sec]] + [f"strategies.{s}.{name}" for s, v in C["strategies"].items() if name in v]
    hits = [h for h in hits if h]
    return hits[0] if len(hits) == 1 else (hits if hits else None)

def set_path(path, raw):
    cfg = load(); disk = {}
    try: disk = json.load(open(PATH))
    except Exception: pass
    node, keys = cfg, path.split(".")
    for k in keys[:-1]:
        if not isinstance(node.get(k), dict): return False, f"Unknown setting: {path}"
        node = node[k]
    if keys[-1] not in node or isinstance(node[keys[-1]], dict): return False, f"Unknown setting: {path}"
    try: val = json.loads(raw)
    except Exception: return False, "Value must be a number or true/false (on/off)."
    old = node[keys[-1]]
    if isinstance(old, bool) != isinstance(val, bool) or isinstance(old, list) != isinstance(val, list): return False, f"{path} expects the same kind of value as {old!r}"
    lo, hi = LIMITS.get(keys[-1], (None, None))
    if lo is not None and not (lo <= val <= hi): return False, f"{keys[-1]} must be between {lo} and {hi}"
    d = disk
    for k in keys[:-1]: d = d.setdefault(k, {})
    d[keys[-1]] = val; json.dump(disk, open(PATH, "w"), indent=1)
    return True, f"{path}: {old} -> {val}"

def set_value(name, raw):
    p = _find(name)
    if p is None: return f"Unknown setting '{name}'. Send /config to see all."
    if isinstance(p, list): return "Kaunsa? Poora naam likho: " + ", ".join(p)
    ok, msg = set_path(p, raw.lower().replace("on", "true").replace("off", "false") if raw.lower() in ("on", "off") else raw)
    return ("✅ " if ok else "❌ ") + msg + ("\nNaye trades par lagega. Kholi hui positions pehle ki rules par chalti hain." if ok and p.startswith("strategies") else "")

def set_notify(name, onoff): return set_value("alerts." + name, "true" if onoff.lower() in ("on", "true", "1") else "false")

def show(C=None):
    C = C or load(); L = ["⚙️ SETTINGS (/set naam value, jaise /set trend_pullback.risk_pct 2)"]
    for sec in ("wallet", "schedule", "timing", "risk", "exits"): L.append(f"[{sec}] " + ", ".join(f"{k}={v}" for k, v in C[sec].items()))
    L.append("[alerts] " + ", ".join(f"{k}={'on' if v else 'off'}" for k, v in C["alerts"].items()))
    for s, v in C["strategies"].items(): L.append(f"[{s}] " + ", ".join(f"{k}={v}" for k, v in v.items() if k != "label"))
    L.append("Backtested rules: trend_pullback stop 3, target 4, expiry 120. Dusri settings untested hain.")
    return "\n".join(L)
