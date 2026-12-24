# BTC Perpetual Tool: guide

Informational and statistical only. Virtual money, no real orders. Backtests show **no proven edge** yet.

## What runs by itself
- A GitHub Action (`scan`) runs about every 5 minutes: reads BTC data, builds the analysis, runs the paper wallet, answers Telegram commands for ~3.5 minutes, then saves `state.json`.
- The Streamlit dashboard (`app.py`) only displays what the scanner saved, plus a live price.
- Strategies in the paper wallet: **Trend Pullback** (backtested, weak edge) and **Early Signal** (experimental).

## Daily use
1. Open Telegram. You get order opened / closed messages with "Kyun liya" and "Kya hua", and a 👍/👎 button after every closed trade.
2. Open the dashboard: Home (live position + advisor status), Analysis (full snapshot), Wallet (journal, ledger), Health (is everything alive).
3. Send `/status` or `/wallet` any time.

## Telegram commands
`/ping` alive? | `/status` | `/wallet` | `/ledger` | `/trades` | `/analysis` | `/lessons` | `/approve N` / `/revert N` (learned filters)
`/config` show settings | `/set name value` e.g. `/set trend_pullback.risk_pct 2` | `/notify name on|off` e.g. `/notify morning off`
`/note ID text` | `/myexit ID price` (your own exit vs the system) | `/weekly` | `/demo` (test trade, wallet untouched) | `/resetwallet confirm`
Replies come within seconds while the scanner is listening, otherwise on the next run.

## Settings (config.json)
Wallet start amount, leverage, fees, risk % per trade, stop/target, expiry, alert on/off, morning/evening hour. Change with `/set` or by editing `config.json` on GitHub.
The start amount only applies before the first trade (or after `/resetwallet confirm`).

## One-time research runs
Actions -> **research** -> Run workflow (days 2000). Builds `move_stats.json` (expected-move odds by volatility) and `backtest_v6_results.json` (exit styles). The Analysis and Backtests tabs fill in after that.

## Honest limits
- No proven profitable signal yet; judge it by the paper results over months, not days.
- Order-flow and open-interest signals need months of recorded data (`market_log.csv`).
- There is no real exchange connection and none should be added before the edge is proven.

## Upgrading from the previous version (your data is kept)
- `state.json` and `market_log.csv` are NOT in the upload set, so GitHub keeps your existing copies.
- On the first scan the new code carries over: all old early-signal trades, the open paper trade (it gets margin locked in the new wallet), the order log, wallet balance, Telegram status and the recorder history.
- GitHub also keeps every earlier version of `state.json` under the repo's commit history, so nothing is ever truly lost.

## Trade History tab (permanent record)
- Tab **📒 Trade History** lists every trade ever taken (paper wallet) or alerted (early signal): Indian time (IST) for open and close, **why it was taken**, entry/stop/targets, result, R, P/L in ₹, the tool's own review, **your feedback** (👍/👎/note from Telegram) and a full timeline. Filter, search, open one trade, or download everything as CSV.
- It is stored in its own file `trade_history.json` (written by the scanner each run). Page refresh, code upgrades, a wallet reset or a damaged `state.json` never delete it. Records are only added or updated, never removed; an update never blanks an existing field.
- Old trades are imported automatically on the first scan after you upload the new files.
- A damaged history file is moved aside (`trade_history.json.damaged-...`), never overwritten.

## Changing the tool later (safe way)
- Strategy rules: `strategies.py` (signals) and `config.json` / `/set` (risk, stop, target, expiry). The history is unaffected.
- New columns in the history tab: add the field in `history.py` (`from_paper` / `from_signal`) and one entry in the table in `app.py`. Old records keep working; the full original trade is always kept under `raw`.
- Changing the file format: bump `SCHEMA` in `history.py` and add a step in `_upgrade()`.
- Always upload the files together: `worker.py`, `paper.py`, `history.py`, `app.py`, `.github/workflows/scan.yml`.

## More Telegram commands
`/help` all commands | `/history [n]` last n trades | `/timeline ID` one trade's full story (IST) | `/stats` win rate, avg R, drawdown, streaks and an honest verdict | `/today` today's summary | `/pause` stop NEW trades and alerts (open trades still managed) | `/resume`.
The bot's command menu (the "/" button in Telegram) is filled in automatically on each run.

## Performance section (Trade History tab)
Win rate, average R with its error margin, profit factor, max drawdown, streaks, equity curve, and splits by side, strategy, outcome, weekday and time of day (IST). Below 30 closed trades it says "too few, noise": do not change any rule from small samples.
Upload together: `stats.py` (new), `worker.py`, `paper.py`, `app.py`.

## Decision Desk tab (new)
Answers the specification's 27 real-time questions in plain words, before entry (1-16) and after entry (17-27), plus: key levels ladder (previous day / 7-day high-low, VWAP, swing levels, round numbers, merged into confluence zones with distance in points and ATR), point-move classes (500 to 10,000 points as points, % and 4H-ATR multiples with historical odds), multi-timeframe table (5m, 15m, 30m, 1H, 4H), reversal evidence, derivatives and order-flow reading (funding, open interest vs price, taker buy/sell, liquidations), stage history (the model can move backwards), and a profit-booking planner where you choose the percentages.
New data recorded every scan: `flow_log.csv` (taker buy/sell balance, liquidations). It needs hours to days of scans before it shows anything.

## V7 scorecard and design document
Run **Actions -> research -> Run workflow** (days 2000) once more: it now also builds `backtest_v7_results.json` (target hit rates before the stop, hours to target, stop/false-signal rate, MFE/MAE, how often 500...10,000 points were travelled, early vs late, four ways to trade, splits). The Backtests tab shows it. `DESIGN.md` (also inside the Guide tab) is the architecture and methodology document (sections A to V of the specification).

Files for this upgrade: `levels.py`, `moves.py`, `reversal.py`, `derivs.py`, `flow.py`, `desk.py`, `decision.py`, `backtest_v7.py`, `DESIGN.md` (new) and `worker.py`, `app.py`, `.github/workflows/scan.yml`, `.github/workflows/research.yml`, `GUIDE.md` (changed).

## Continuous testing + review pack (new)
- Tool khud 24x7 paper-trade karta rehta hai. Aapko kuch chalana nahi hai.
- Har trade ke saath entry ke waqt ka poora snapshot (grade, scores, session, MTF, crowding, regime) save hota hai.
- Weak (score 50-64) early signals "near-miss" shadow trades ban jaate hain: bina risk ke extra data, taaki pata chale min_score sahi hai ya nahi.
- Dashboard ka **📦 Review** tab: progress bar (N/30 trades), calibration tables, aur download buttons (JSON + short .md).
- Telegram: `/export` (dono files), `/readiness`, `/settings` (ON/OFF buttons), `/deliveries` (last sends). 10/20/30/50/75/100... trades par milestone alert; 30+ par pack khud aa jata hai.
- Naye alerts: "Setup ban raha hai (3/4)", "Stage badla", "B/C-grade near-miss". Cooldown se repeat nahi hote.
- Jab 30+ trades ho jayein: pack ki file mujhe bhejo, main rules tune karunga.

## Trade confirmation (new)
- Trade khulne ke baad tool dekhta hai ki market sach mein follow-through de raha hai ya nahi (6 checks: confirm level, +0.5R, momentum, 15m/1H direction, order flow, reversal flags).
- 4/6 pass (aur bhaav aage chala ho) => Telegram "✅ TRADE CONFIRM HUA" + dashboard par green banner. Baad mein 2/6 ya kam => "⚠️ CONFIRMATION KAMZOR".
- Sirf jaankari hai: trade ka stop/target nahi badalta. Alerts `/settings` mein "Trade confirm" button se on/off.
- Commands: `/settings` (ya `/setting`), `/readiness` (ya `/ready`). Bot sirf scan-run ke dauraan jawab deta hai (GitHub cron kabhi 10-30 min late hota hai).

## Time Intelligence + Session Breakout + Daily loss guard (new)
- **🕒 Time tab / `/timing`**: pichle 1 saal ki 1H candles se: kis ghante (IST) kitni range, upar kitne points, neeche kitne points, 500+/1000+ points ki sambhavna, sessions, weekday. Worker khud ~3 din mein rebuild karta hai (time_stats.json). Pehli baar ~1 minute lagta hai.
- **Active window alert**: HIGH-activity ghanta shuru hone se ~30 min pehle Telegram alert (typical points ke saath). `/settings` mein "Active window" button se band kar sakte ho.
- **Time-aware decision**: har trade ke saath us ghante ki class (HIGH/MEDIUM/LOW) save hoti hai; Review/Time tab mein dikhta hai ki tool ke apne trades kis ghante mein jeete/haare. `timing.skip_low_activity` (default off) on karoge to LOW ghante mein naye trades nahi khulenge (`/set skip_low_activity on`). Ye sirf tab on karo jab data dikhaye ki LOW ghante mein loss zyada hai.
- **Session Breakout strategy** (experimental, risk 0.3%): 6 ghante ki tang box ka breakout + strong candle + volume 1.3x+ + 4H trend virodh mein nahi + LOW ghanta nahi. Stop box ke doosri taraf, target 2R, 24h expiry. Confirmation tracker isse bhi chalta hai. Backtest: research workflow chalao (V8): time classes pehle aadhe data se, test baaki aadhe par.
- **Daily loss guard**: aaj ka realised loss 3% (`risk.max_daily_loss_pct`) tak pahunche to naye trades band, kal tak. Khule trades chalte rahte hain.
- Direction ke baare mein: har ghante ka up/down bias zyadatar noise hota hai, isliye tool use "significant" tabhi kehta hai jab bahut saaf ho.

## Multi-method analysis + Confluence strategy (new)
- 7 alag tareeke har scan par market ko parakhte hain: Trend (EMAs), Market structure (HH/HL, break of structure), Candlestick patterns (engulfing, hammer, shooting star, morning/evening star, doji, inside bar), Support/Resistance, Momentum (RSI+MACD), Bollinger bands, Volume (spike + OBV). Har ek LONG / SHORT / neutral vote deta hai aur kaaran batata hai.
- Live extra raay (vote nahi, sirf dikhti hai): order flow, OI+price, crowding, multi-timeframe.
- Dashboard Home par "🧩 Multi-method analysis" table; Telegram `/methods`; jab 4+ tareeke ek taraf aayein to alert.
- **Har trade** (kisi bhi strategy ka) ke saath "🧩 Doosri raay" jaati hai (entry ke waqt kitne tareeke saath/khilaaf the) aur review pack mein `by_methods_agree` se pata chalega ki jab zyada tareeke saath the to trades behtar the ya nahi.
- **Confluence strategy** (experimental, risk 0.4%): 4+ tareeke ek taraf, doosri taraf 1 se zyada nahi, net score 35+. Stop aakhri swing ke paar, target 2R.
- Optional gate: `/set min_methods_agree 3` => koi bhi strategy tabhi trade legi jab kam se kam 3 tareeke saath hon (default 0 = off).
- Backtest V9 (research workflow): koi parameter fit nahi, 3 fixed strictness levels, har half, har saal, long/short alag.

## Price-action chart, timeframe-wise S/R, aggressive buy/sell (new)
- **📈 Chart tab**: candlestick chart (5m/15m/1H/4H), EMA20/50, swing points, candle patterns (▲ bullish / ▼ bearish, sirf support/resistance ke paas wale), support/resistance lines, kai-timeframe confluence zones (shaded), tool ki apni entry (neela) / stop (laal) / target (hara) lines, purane trades ke markers, volume, aur daayen taraf har price par buy (hara) vs sell (laal) volume.
- **Support/Resistance timeframe-wise** (5m, 15m, 1H, 4H, 1D): nazdeeki 2 support + 2 resistance, kitni baar bhaav palta (touches), doori. Jahan kai timeframe milte hain wo "confluence zone" sabse mazboot. Telegram: `/levels`.
- **Aggressive buy/sell**: taker (market order) side se pata chalta hai kaun dabaav daal raha hai. State: AGGRESSIVE BUYING/SELLING, MILD, ya NORMAL. Kaun se price zones par buying/selling zyada hui (4h) aur sabse zyada trading wala price. Telegram: `/flow`; aggressive hone par alert (2 ghante cooldown, `/settings` mein "Order flow" button).
- Order-flow data scanner khud jama karta hai (orderflow_profile.json, pichle 36 ghante); poori tasveer ~1 ghante baad aati hai. Coverage % dikhata hai ki kitne trades pakde gaye.
- Order-flow ki halat har trade ke saath entry ke waqt save hoti hai (review pack mein `by_aggression`), aur multi-method "live second opinion" mein bhi dikhti hai.
- Chart ke liye `requirements.txt` mein `plotly` hona zaroori hai: file upload karke Streamlit app ko Reboot karo.

## Move radar + Smart exit (new)
- **🚀 Move radar** (Home card, Telegram `/radar`, alert "GOOD MOVE COMING?"): score 0-100 jo bataata hai ki badi move aane ki sambhavna kitni hai. Parts: volatility dabna (compression), tang box, volume build-up, active time window, bhaav box ke kinare, 7 tareekon ka jhukaav, + live order flow / OI.
- Flow: **GOOD MOVE COMING?** (score 65+) -> trigger levels batata hai -> **MOVE SHURU** (box tootne par) -> **MOVE COMPLETE** (expected points ~80% ya thakaan ke sanket) ya **MOVE FAIL** (fake-out). 8 ghante mein kuch na ho to watch khatam. Natije dashboard mein "kitni baar sach nikla" table mein jama hote hain.
- Radar sambhavna batata hai, guarantee nahi. Backtest V10 (research workflow) aise napta hai: score 65+ ke baad agle 6 ghante mein badi move (2.5x ATR) ki dar, base rate se kitni zyada, aur unseen half par.
- **Smart exit** (paper trades, default ON): trade tab band hota hai jab (1) +1R se zyada profit ho aur thakaan 70+ / profit-booking zone ho, (2) expected move poora ho jaye, ya (3) trade 10 ghante tak chala par kuch nahi hua (stall, aur confirm nahi hua). Ye trade ko lamba chalne se rokta hai.
- Asli rule (stop/target) wali copy **shadow** mein chalti rehti hai. Review tab mein "Smart exit vs asli rule" dikhata hai ki smart exit sach mein behtar tha ya nahi. Band karna ho: `/set smart_exit off`. Settings: `exits` section (`/config`).

## 💬 Ask: kuch bhi poochho (bina API key)
Telegram par seedha sawaal bhejo (ya `/ask sawaal`), ya dashboard ke **💬 Ask** tab mein likho. Jawab tool ke apne live data aur lambi history se aata hai. Koi AI service, API key ya paisa nahi.
- **Direction** (5 min, 15 min, 30 min, 1h, 2h, 4h, 1 din): "is jaisi halat ke baad history mein upar kitni baar gaya". Agar history mein koi stable edge nahi to seedha "50-50, koi edge nahi" likhta hai. Isme jhooth nahi.
- **Kitna move**: abhi ki volatility ke hisaab se typical, 4 mein se 1 baar, 10 mein se 1 baar move (points mein).
- **Level tak pahunchna**: "kya 90000 tak jayega aaj?" ya "1000 points neeche?" -> touch hone ki sambhavna.
- **Kal ka move** (`/daily`): kal aur pichhle 6 din mein upar tak, neeche tak, range, % aur points. Stop-loss ka andaaza lene ke liye.
- Market kaisa hai, trade lu?, support/resistance, wallet, position, win rate, risk, order flow, kab active, tool kaise kaam karta hai, aur 45+ trading/stock terms (RSI, stop-loss, leverage, option, Nifty...).
- BTC ke alawa (Nifty, gold, ETH) ki direction nahi batata, kyunki uska data nahi hai. Concepts samjha deta hai.
- `ye jawab kitne sahi hain` poochho: history ki jaanch + live andaazon ka sach-jhooth.
- Pehli baar history stats (ask_stats.json) bante mein 1-2 min lagte hain, phir har 7 din mein apne aap refresh.

## 🗂 Daily archive (hamesha ke liye saved)
Har IST din (raat 12 se raat 12) ki ek row `daily_history.json` + `daily_history.csv` mein save hoti hai: open/high/low/close, upar-neeche points aur %, UP/DOWN din, din ka high-low kis ghante bana, Asia/Europe/US/Late session ka range, sabse bada 1H candle, volume, aur us din tool ke paper trade (kitne, net ₹).
- Din poora hote hi row **freeze** ho jati hai: kabhi badalti ya delete nahi hoti. Aaj ki row har scan par refresh hoti hai.
- Pehle scan par tool khud ~1 saal ka purana data bhar leta hai (OKX free data), isliye analysis pehle din se ho sakta hai.
- Telegram: `/daily` (kal), `/daily 14` (pichhle 14 din), `/daily stats` (average, weekday, session, bade din), `/daily csv` (poori file, Excel ya mujhe bhejne ke liye).
- Dashboard: Ask tab mein poori table, roz ka range chart aur CSV download.
- Ask mein bhi poochho: "pichhle 10 din ka move", "kis din sabse zyada move hota hai", "weekday wise average range".

## 🔧 31-trade review ke baad badlaav (22 Oct)
31 band trade ka review: win 29%, average -0.41R, net -₹1,168. Jeet ka average +1.31R aur haar ka -1.11R hai, isliye breakeven ke liye ~46% win rate chahiye. Teen chhote badlaav:
1. **Confluence strategy band** (default). Live 9 mein 1 jeeta, aur 5.5 saal ka backtest (V9) bhi -0.06R (NOT PROVEN). Wapas chalu: `/set confluence enabled on` (ya config mein enabled).
2. **Smart exit ka 'expected move poora hua' hissa band** (`use_expected_move` off). Shadow mein 3 baar ye jeet kaat gaya (fixed rule ne +2.07, +1.91, +2.07R diye, smart ne +1.58, +0.83, +1.57R). 'Trade kuch nahi kar raha (stall)' wala hissa chalu hai, usne 2 trade ko -1.1R se -0.2R/+0.1R par bachaya.
3. **Tight stop rule** (`min_stop_pct` = 0.5): jis setup ka stop entry se 0.5% se kam door ho wo trade nahi hota, shadow mein track hota hai. Wajah: fees 31 trade ke kul nuksaan ka 41% (5.2R of 12.7R) thi, aur tight stop mein akele fees 0.2 se 0.46R kha jati hain. Badalne ke liye: `/set min_stop_pct 0.4`.
Ye sab 31 trade dekh kar kiya gaya hai (in-sample), isliye saboot nahi. Naye niyam ke 100 trade tak naya data dekhenge.

## 🔬 Analog engine (AI bina API) + stop-loss guide
Ye ek nearest-neighbour machine-learning model hai (koi API key ya paid service nahi). Pichhle 1 saal ke har ghante ko 10 sankhyaon se naapta hai (trend ki doori ATR mein, RSI, MACD, 6 ghante ka momentum, volatility rank, volume, 48h range mein jagah, bands). Abhi ke ghante jaisi sabse milti-julti 150 purani halat dhoondhta hai aur dekhta hai ki unke baad 1 ghante, 4 ghante, 24 ghante mein kya hua: upar/neeche, range kitni, stop kitni baar chhua.
- **Ask mein**: "1 ghante me upar ya neeche?", "kitna move hoga?" ke jawab mein 🔬 ANALOG ENGINE ka hissa aata hai. **"stop loss kitna door rakhu?"** poochho to table milti hai: stop 0.5%, 1%, 1.5%... door rakhne par BUY aur SELL ka stop kitni baar chhuega.
- **Sachchai saath mein**: engine ki apni jaanch unseen data par (walk-forward) har jawab ke saath dikhti hai. Direction aksar sikke jaisi (50%) rehti hai, range ka andaaza kaam ka hota hai par sirf ATR se zyada behtar nahi. Isliye engine seedha "upar jayega" tabhi bolta hai jab statistics saaf ho aur jaanch pass ho.
- **Samajh**: typing galtiyan (upr, nichhe) chalti hain, aur follow-up sawaal ("aur 4 ghante me?") pichhla topic yaad rakhta hai.
- **Naya optional strategy 'Analog Engine'** (default BAND): sirf tab trade jab 4h lean saaf ho aur engine ki jaanch pass ho. Pehle research workflow chalao (V11 walk-forward backtest). Dashboard ke Backtests tab mein verdict dikhega. PROMISING aaye tabhi `/set analog_edge enabled on` (config mein) karo.
- Library `analog_lib.npz` har 7 din mein khud banti hai (~1 min).

## 30 Oct update (tool check)
- **Scan cadence fix:** GitHub ne cron throttle kar diya (28 Oct se ~100 runs/din -> ~5/din). Ab `scan.yml` har 15 min trigger karta hai aur ek run ~5.5 ghante zinda rehkar khud har 5 min scan karta hai (`LOOP_MINUTES=330`). Concurrency group se runs overlap nahi karte.
- **Performance review (37 trades):** win 24%, mean -0.48R, net -Rs1606. RANGE regime mein 29 trades -0.72R. Edge abhi proven nahi.
- **Change:** early_signal risk_pct 0.5 -> 0.25 (R-statistics same rehti hain, loss aadha). Baaki rules wahi; 100 trades tak zyada badlav nahi.
- analog_edge disabled hi rahega (V11 NOT PROVEN).
- **Trade History (70 records) analysis:** 70 = 37 paper trades + 32 purane alert-signals + 1 open. Early-signal family (54 closed): ~33% win. Asia ghante 01-07 UTC mein 1/13 (paper) aur 2/12 (alerts) jite. Isliye early_signal in ghanto mein ab shadow trade banta hai (`block_hours_utc`), asli paper trade nahi. Shadow result se check hota rahega ki filter sach mein madad karta hai ya nahi; setting se list khali karke band kar sakte ho.

## V12 (win rate + profit dono)
`backtest_v12.py`: 240 rule combos (pullback-resume aur 24/48h breakout, sirf bade trend ke saath; stop 1.5/2/3 ATR, target 1-3R, Asia ghante ke saath/bina) 5 saal ke 1H data par. Pehle 60% par chuna jata hai, baaki 40% par (unseen) judge hota hai. Result `backtest_v12_results.json` mein: win%, mean R, profit factor. Verdict tabhi PROMISING jab test mean R 95% par > 0 aur dono test-halves positive. Research workflow (Actions -> research -> Run workflow) se chalta hai.

## Multi-asset (ETH + SOL), shared wallet
- Ab `trend_pullback` aur `session_breakout` BTC ke saath **ETH aur SOL** par bhi chalte hain, **ek hi Rs20,000 wallet** se (max 5 open positions, daily loss limit sab par ek saath). Data: OKX `{COIN}-USDT-SWAP` (fallback Bybit), free, no key.
- `early_signal`, `confluence`, `analog_edge` abhi sirf BTC (ye BTC ke order-flow/analysis par bane hain). Ask, analog, daily archive bhi BTC ke hi hain.
- Trade ID: `TP-ETH-LONG-...`, `SB-SOL-SHORT-...`. Telegram alert mein label "Trend Pullback · ETH".
- Review pack mein `by_asset` hai, taaki BTC/ETH/SOL ka result alag dikhe. Ye strategies abhi proven nahi hain: ETH/SOL par bhi result alag-alag dekho.
- Setting: `config.json` mein `{"assets": {"extra": ["ETH", "SOL"]}}`. Khali list `[]` = sirf BTC. Aur coin (jaise XRP, DOGE, ya gold token XAUT) ka naam list mein jodo; coin ka OKX par `-USDT-SWAP` perpetual hona chahiye. (Gold maine default mein nahi joda: tum ne ETH+SOL chuna tha.)
- Dhyan: BTC, ETH, SOL aksar ek saath chalte hain, isliye ek hi direction ke 3 trades ek hi bet jaisa hai.
- **Coin-wise result (alag-alag):** Dashboard ke Trade History tab mein sabse upar "Coin-wise scorecard" hai: BTC, ETH, SOL ka alag win %, avg R, net Rs, open trades. Neeche "Show details for" se ek coin chuno to uska poora performance/table alag dikhta hai. Telegram: `/coins` (alag win rate) aur `/stats` ke neeche bhi. Ask mein "performance" poochne par coin-wise line aati hai.
- ETH/SOL position ka P/L unke apne price se banta hai (BTC price se nahi).

## 3 Nov update
- **Loop-run watchdog fix:** purana 5.5 minute ka watchdog loop-mode run ko beech mein maar deta tha ("Timeout (0:05:30)"). Ab har 5-min cycle par watchdog dobara lagta hai (ek cycle 7 min se zyada atke to hi kill).
- **Wallet Rs50,000:** config default `start_inr` 20000 -> 50000. Chalte hue wallet mein Rs30,000 ka DEPOSIT (TOPUP) ledger mein judta hai; trades, history aur P&L waise hi rehte hain. Dhyan: risk % equity ka hota hai, isliye ab har trade ka rupee-risk ~2.5 guna hoga. Wapas 20000 karne ke liye wallet reset karna padega (config se auto-ghatega nahi).
- **Chart tab:** upar "TradingView" (asli TradingView chart: Indicators button se koi bhi indicator, drawing tools, BTC/ETH/SOL, OKX/BINANCE/BYBIT data) ya "Tool chart" (support/resistance + trade levels). Live price wala widget (Home) bilkul nahi chheda.

## Live chart, ETH/SOL live rate, ETH/SOL indication
- **Chart tab -> "📈 Live chart":** TradingView ki open-source library se bana chart: BTC/ETH/SOL, 5m-1D, indicators EMA20/50/200, Bollinger, VWAP, Volume, RSI, MACD (button se on/off). Tumhara choice (coin, timeframe, indicators) **browser mein save** hota hai, isliye page refresh par reset nahi hota. Candles seedha OKX se (fallback Binance/Bybit), har 3 sec update, IST time. Khule paper trade ki entry/stop/target lines bhi dikhti hain. "📊 TradingView" aur "🧭 Tool chart" purane option wahi hain (TradingView widget apne indicators save nahi karta; ye uski limit hai).
- **ETH/SOL live rate:** Home tab mein BTC live price ke neeche "ETH / SOL live" (OKX websocket, band hone par Binance REST). Khule trade ka P/L bhi wahi dikhta hai. BTC wala live widget nahi chheda.
- **ETH/SOL indication:** har scan par ETH aur SOL ke liye BTC jaisa 7-tareeke ka vote + setup radar (3/4, 4/4). Home tab mein "🪙 Indication" table, Telegram `/ind`, aur alerts: "ETH: SETUP BAN RAHA HAI 3/4" aur "ETH: TAREEKE EK SAATH AAYE". BTC ke "early signal" alerts abhi sirf BTC ke hain.

## 4 Nov: corrupt state.json fix
- Wajah: run beech mein kat gaya (cancel/timeout) aur `state.json` aadhi likhi hui commit ho gayi; uske baad har scan us file par crash hota raha.
- Fix: (1) `safeio.py`: state.json ab temp file se atomic replace hoti hai (beech mein kat bhi jaye to adhoori file nahi banti). (2) Load karte waqt file kharab mile to git history se pichhli valid copy automatic wapas aati hai. (3) `scan.yml` commit se pehle JSON check karta hai, kharab ho to pichhli sahi copy restore. (4) Har run ke end par agla run turant queue hota hai (GitHub cron beech mein 2-3 ghante gayab ho jata tha). Dhyan: bot rokna ho to Actions mein scan workflow ko "Disable" karo, sirf run cancel karne se agla run chain se shuru ho jayega.
- Repo mein `app (1).py`, `GUIDE (1).md`, `GUIDE (2).md` jaisi extra copies padi hain (upload ke waqt bani). Ye kuch nahi karti, delete kar sakte ho.
- **"Bot connected" har 5 min:** chain wala agla run `workflow_dispatch` se shuru hota tha, aur worker har cycle par "Bot connected. Manual test run OK." bhejta tha. Ab ye message sirf tab aata hai jab tum khud "Run workflow" dabao, aur run mein sirf ek baar (chained run chup rehta hai).

## 5 Nov: coin selector, full analysis for ETH/SOL, chart v2
- **Coin selector (dashboard ke upar):** BTC / ETH / SOL chuno, to Home, Chart, Decision Desk, Analysis, Trade History sab us coin ke ho jaate hain. Chuna hua coin URL mein yaad rehta hai (browser refresh par bhi). Ask, Time, Old signals abhi BTC ke hain (tab mein likha aata hai). Wallet, Review, Health, Settings sab coins ke liye ek hi hain.
- **ETH/SOL ka poora analysis:** `coindesk.py`: BTC wale hi functions ETH/SOL ke apne candles par chalte hain (regime/signal, multi-timeframe trend, support/resistance, decision-desk data, stage/checklist) aur state.json ke `coindesk` mein jaate hain (~8 KB/coin). Order-flow tape, ghante-wise stats aur move-statistics BTC-only rahe.
- **Chart v2 (Live chart):** indicator search box (EMA, SMA, WMA, Bollinger, VWAP, Supertrend, Donchian, Keltner, Volume, RSI, MACD, Stochastic, ATR, ADX, CCI, OBV, MFI, ROC): add karo, length badlo, hatao; Horizontal line aur Trend line draw karo. Sab (coin, timeframe, indicators, drawings) browser mein save: refresh par jas ka tas. TradingView widget ke indicators save nahi ho sakte (uski limit), isliye ye alag chart hai.

## Update: Live chart me Pivot Points + 36 indicators
- "📈 Live chart" me ab Pivot Points Standard (Traditional/Fibonacci/Camarilla/Woodie; day/week/month) + Ichimoku, Parabolic SAR, DEMA/TEMA/HMA, LinReg, Williams %R, AO, Aroon, TRIX, CMF, UO, StochRSI, Momentum, BB Width, PPO, TSI jude hain (total 36).
- Indicators sirf isi Live chart me browser ke andar save rehte hain. Embedded TradingView widget me save hona platform limit hai.
- Sirf `livechart.py` badla; upload karke dashboard reboot karo.

## Update: hang-proof scan
- scan.yml: `timeout -s KILL 20400 python -u worker.py` (5h40m hard kill) + PYTHONUNBUFFERED, taaki run kabhi atke nahi aur log live dikhe.

## Update: 50-trade review (9 Nov)
Numbers (khud recompute kiye): 50 trades, win 30%, mean -0.41R, net -Rs2,233, PF 0.41 (t=-2.75, yaani ye sirf luck nahi hai).
Strategy-wise: early_signal n=27 -0.39R (backtest bhi negative tha), confluence n=9 -0.75R (pehle se OFF), session_breakout n=9 -0.16R, trend_pullback n=5 -0.4R (dono abhi noise).
Badlav: early_signal ab OFF (config.py + config.json). Wapas on: /set early_signal.enabled on
Baaki sab same. Subgroup patterns (Asia, MILD SELLING, regime) ignore kiye: har group chhota hai, 40+ trades se pehle ye luck hota hai.
Smart-exit rakha: 14 trades me +0.34R vs fixed +0.02R (chhota sample, par direction sahi).
Early signal OFF karne se purane 27 trades ka -10.4R hata ke ginte to baaki 41->14 trades -0.25R (ye sirf peeche dekhna hai, proof nahi).

## Update: saare perpetuals + naya strategy BB+RSI+Volume (10 Nov)
**1. Saare perpetual futures (top coins by volume)**
- Har scan me OKX se saare USDT perpetuals ki list (ek call) aur top 100 (24h volume >= $5M) ka 1H data aata hai (~100 calls, ~10-15 sec, parallel + rate-limited).
- Har coin par wahi 7-tareeke vote + setup radar, aur teeno strategies (trend_pullback, session_breakout, bb_rsi_vol) paper trade karti hain. BTC par sab enabled strategies chalti hain (early_signal OFF hai).
- Wallet shared hai, max 5 open positions (BTC pehle check hota hai). Naya coin tabhi khulta hai jab strategy ki shart puri ho.
- Poora list chahiye: config.json me `{"universe": {"max_coins": 300, "min_vol_usd": 0}}` (scan thoda lamba hoga; time budget `fetch_budget_s`).
- Dashboard: Home par "Saare perpetuals" table (filter: BUY/SELL/radar 3/4+/open trade). Upar Coin selector (search) se kisi bhi coin ka poora analysis: ETH/SOL ka saved snapshot, baaki coins ka live (public candles se, 2 min cache).
- Telegram: `/perps` = kaun se coins BUY/SELL ke sabse kareeb. `/coins` = har coin ka win rate alag.
- Chhote daam ke coins (DOGE, PEPE) ka price sahi decimals me dikhta hai. Kuch deep BTC-style tables (points/ATR columns) sub-$1 coins par rounded dikh sakte hain.
**2. Naya strategy bb_rsi_vol (experimental, alag se test hoga)**
- LONG: 1H candle ne lower Bollinger(20,2) chhua + RSI<=30 + volume >= 1.5x normal + candle upar band hui. SHORT: ulta (upper band, RSI>=70).
- 4H me strong trend ulta ho to trade nahi (trend_guard). Stop spike ke extreme ke us paar, target 1.5R, expiry 24h, risk 0.3%.
- Settings /set se badal sakte ho: bb_rsi_vol.rsi_os, vol_mult, bb_mult, target_r, trend_guard (on/off), enabled.
- Backtest: research workflow ab V13 bhi chalata hai (9 coins, 5 saal, train/test) -> backtest_v13_results.json. Jab tak ye result na aaye, ise sabit mat maano.
**Dhyan:** coins badhne se trades badhenge, par edge nahi. Tool ka overall result abhi negative hai; naye strategy ko bhi 30+ trades ya V13 result ke baad hi judge karo.

## Update: strategy note, reports, Telegram live updates (10 Nov)
- Har trade me strategy ka naam save hota hai (history, dashboard, Telegram sab jagah). Trade ID prefix bhi batata hai: TP = Trend Pullback, SB = Session Breakout, BB = BB+RSI+Volume, ES = Early Signal, CF = Confluence; coin ka naam ID me hota hai (jaise BB-DOGE-LONG-...).
- Dashboard me naya tab "📑 Reports": total win rate, strategy-wise, coin-wise (har coin ki alag entry), coin x strategy, aur ek coin ki poori report + CSV download.
- Telegram: har trade message (order open, T1, position update, smart exit, close) me "🧠 Strategy | 🪙 coin | ID" aur BUY/SELL price -> live price -> P/L (profit 🟢, loss 🔴), stop, target dikhta hai.
- Naya "📈 OPEN TRADES UPDATE": har 3 ghante me sab open trades strategy ke hisaab se (buy price, live price, P/L). Band karna: /set digest_hours 0 ya /notify digest off. Ghanta badalna: /set digest_hours 2.
- Naye Telegram commands: /report (total + strategy + coin), /strategies, /perps.

## Update: watchdog (11 Nov)
Scan run #1803 GitHub ke runner par 9 ghante se "Install" me atka raha (timeouts bhi kaam nahi kiye). Naya `.github/workflows/watchdog.yml` har 20 minute me check karta hai aur 6h15m se purane scan run ko cancel + force-cancel kar deta hai, taaki agla scan shuru ho sake.

## Fix (12 Nov): Trade History me alag win rate
Trade History ka "Show details for" filter selected coin (BTC) par khulta tha, isliye wahan sirf BTC ka win rate (~26%) dikhta tha, jabki Reports me saare coins ka (~36%). Ab default "All" hai, caption batata hai ki numbers kis filter ke hain, aur win ki definition dono jagah R > 0 hai.

## Update: 75-trade review (12 Nov)
Numbers (khud recompute kiye): 75 trades, win 36%, mean -0.30R, net -Rs3,107. 
- Purani (ES + CF, ab OFF) 36 trades: -0.48R. Abhi chalne wali (TP + SB + BB) 39 trades: win 46%, mean -0.137R (t = -1.06): zero se alag saabit nahi, par profitable bhi nahi.
- Smart exit (paired, wahi trades): 21/30 me behtar (p=0.02). Trend Pullback me 15/16: smart exit +0.10R vs fixed rule -0.72R. Yaani entry me khud edge nahi, smart exit loss kaat raha hai.
- Full stop-loss (12 trades) -1.05R aur sab ka best move 0.2R se kam: stop chhota nahi, entry hi kaam nahi karti. Fees ka asar chhota (-1.05R, ideal -1.0R).
Badlav: (1) trend_pullback risk 1.0% -> 0.5% (sabse bada risk bina saboot wali strategy par; R wahi rehta hai, sirf Rs ka ghata aadha). /set trend_pullback.risk_pct 1 se wapas. (2) Har trade ab 1/2/4/6/8 ghante par best/worst move save karta hai (review pack me `path`). (3) early_exit_test.py: jab 30+ trades me path data ho, `python early_exit_test.py review_pack.json` batayega ki "X ghante me kaam na kare to nikal jao" rule asli data par kaam karta hai ya nahi.
Jo nahi badla (data nahi): LONG/SHORT bias (market gir raha tha), coin-class filter (n kam), score/grade filters.

## Update: 100-trade review (16 Nov 2026)
- `trend_pullback.long_risk_mult = 0.5`: LONG trades of Trend Pullback now risk half (0.25% instead of 0.5%); SHORT unchanged. Reason: LONG 13 trades, 15% win, -0.48R (z about -2.6), SHORT 29 trades -0.04R. This is a probation size cut, NOT a block and NOT a proven edge; the market was falling this period. Revert: `/set trend_pullback.long_risk_mult 1`.
- Smart exit: earlier "p=0.02" was a sign test (it wins more often: 32 of 49) but on the mean it is NOT better: smart +0.25R vs fixed rule +0.33R. Stall exits give up the rare 4R winners. Kept as is (lower variance); `path` data will test a better stall rule.

## Update: Auto-gate (25 Nov 2026)
Har (strategy, LONG/SHORT) bucket apne hi live results se khud band/chalu hota hai. Market ka nature guess nahi karta.
- **Band:** bucket ke last 20 live trades (re-open ke baad wale) ka avg ≤ -0.2R aur z ≤ -1.5 → naye signals trade nahi hote, shadow me chalte hain (Telegram: 🚦 AUTO-GATE ... BAND).
- **Dobara chalu:** shadow ke last 10 finished signals ka avg ≥ +0.15R → bucket khud chalu (probation, naye sire se judge).
- Settings `config.json` ke `auto_gate` me: enabled, window, min_trades, max_mean_R, max_z, reopen_shadows, reopen_mean_R. Band karne ke liye `{"auto_gate": {"enabled": false}}`.
- Shadow plain stop/target par chalte hain (smart exit nahi), isliye ye sirf mota andaza hai. Koi data delete nahi hota. Review pack me `auto_gate` status aata hai.
- Pehle se maujooda data par: Trend Pullback LONG (last 20: -0.22R, z -2.1) turant band hoga.

## Update: A, V & X chat (26 Nov 2026, last seen + notification 29 Nov)
Dashboard me **👥 Chat** tab, password se secure. Naam chuno (A, V ya X) + password.
- **Password** (code/GitHub me kabhi mat likhna, repo public hai): Streamlit Cloud → App → Settings → Secrets:
  `CHAT_PIN_A = "..."`, `CHAT_PIN_V = "..."`, `CHAT_PIN_X = "..."` (ya sabke liye ek: `CHAT_PIN = "..."`). **Jis naam ka password set nahi, wo naam login me dikhta hi nahi** (X chahiye to CHAT_PIN_X zaroor daalo). Jab tak koi password set nahi, chat band rehti hai.
- 5 galat try par 5 minute ka lock; Logout button; har naye browser me phir login.
- **Last seen:** har user ke aage 🟢 online ya "last seen 10:42 IST (5 min pehle)". Restart ke baad bhi yaad rehta hai.
- **Notification (dashboard kisi browser tab me khula ho tab hi):** naya message aane par (1) browser tab ka title "(1) 💬 Naya message - BTC Tool" ho jata hai, (2) Chat tab ke aage 🔴 aa jata hai, (3) "🔔 Browser notification chalu karo" button dabane par (ek baar allow karna hota hai) desktop/phone notification bhi aata hai; click karke dashboard par aa jao. Chat tab kholne par ~3 second me sab saaf.
- **Limit:** dashboard tab band ho ya browser band ho to notification nahi aayega (iske liye Telegram chahiye: `TG_TOKEN` + `TG_CHAT_ID` secrets me daalo, har message Telegram par bhi jayega). Streamlit Cloud app ko sula de ya redeploy kare to history ud sakti hai.

## Update: Auto-gate reopen ab zyada sakht (4 Dec 2026)
- Pehle reopen 10 shadow signals ke avg +0.15R par ho jata tha. Shadow me ek 4R winner se avg bahut hil jata hai, isliye Trend Pullback LONG 1 Dec ko kismat se dobara chalu hua aur live me 12 trades -0.27R (-₹385) raha.
- Ab reopen ke liye: kam se kam 20 shadows, avg ≥ +0.15R **aur z ≥ 1.5**, aur band hue 72 ghante guzar chuke ho. Reopen ke baad probation: sirf **10 live trades** ke baad dobara judge hota hai (pehle 20).
- config.json `auto_gate`: reopen_shadows 20, reopen_z 1.5, cooldown_hours 72, probation_trades 10.

## Update: shadow list bug fix (8 Dec 2026)
Shadow list 100 par kat jati thi aur auto-gate ke shadows se bhar gayi (near-miss/filter shadows ke liye jagah nahi bachi). Slow resolve hone wale (4R winner wale) unfinished shadows nikal jate the, sirf jaldi stop hone wale bachte the, isliye Trend Pullback SHORT ka shadow avg -1.02R (7 signals) jhoothi tarah kharab dikh raha tha. Ab: aakhri 100 finished + saare unfinished (max 300) rakhte hain. Purane evict ho chuke shadows wapas nahi aayenge, nayi list saaf banegi.

## Update: gate shadow window bias fix (13 Dec 2026)
Band bucket ke shadow results "jo pehle khatam hue" us order me ginte the, isliye jaldi stop hone wale (-1R) pehle aate aur der se 4R tak jane wale baad me. Window jhooth-moothe kharab dikhta tha. Ab shadows **banne ke order me** ginte hain aur pehle unfinished shadow par ruk jate hain (dheemi jeet kabhi skip nahi hoti). Purani biased window ek baar reset hoti hai.

## Update: V14 daily strategies backtest (13 Dec 2026)
7 naye strategy families (Donchian breakout, time-series momentum, cross-sectional momentum, short-term reversal, RSI2 mean reversion, Bollinger squeeze, EMA trend cross), ~20 coins, daily data, fees+slippage ke saath. Sirf BACKTEST hai, live me kuch nahi lagta.
- Chalane ke liye: Actions → **research_v14** → Run workflow (10-20 minute). Khatam hone par repo me `backtest_v14_summary.txt` (chhota, wahi bhejo) aur `backtest_v14_results.json` aate hain.
- PROMISING tabhi jab test hisse me Sharpe ≥ 0.8, market-beta hata ke alpha t ≥ 2.0 aur test ke dono aadhe hisse positive hon. Naye signal live paper me tabhi jayenge jab ye pass ho.


## Update 14 Dec: Strategy Wallets + Daily strategies + Market Regime + "Kab/Kyu" analysis

**Upload (Add file -> Upload files, replace):** wallet.py, paper.py, daily.py, regime.py, explain.py, strategies.py, config.py, gate.py, review.py, worker.py, app.py. Naya code agle chained run (<=5.5h) se lagta hai; jaldi lagana ho to current run cancel karke "Run workflow".

1. **Har strategy ka apna wallet** (start `wallet.per_strategy_start_inr` = 50,000). Aapne "$50000" likha tha par tool ka wallet ₹ me hai, isliye ₹50,000 rakha. Dollar jitna chahiye to config.json me `"wallet": {"per_strategy_start_inr": 4400000}` jaisa ek number badlo.
   - Purane closed trades apni strategy ke wallet me BACKFILL hue (kuch delete nahi hua). Puraana shared wallet ka ledger "total ledger" ban gaya.
   - Total (`P["wallet"]`) = sab wallets ka jod, isliye purane screens/commands chalte rahe.
   - Daily loss limit ab har strategy ka apna (3% of uska wallet). Open positions ki limit bhi har strategy ki apni (5, daily ke liye 8).
2. **Do daily strategies** (long-only, 20 coins, risk 0.2%): `donchian_trend` (20-din closing breakout, stop 10-din low jo roz upar khisakta hai) aur `rsi2_pullback` (RSI2<5, 200-din average ke upar, exit RSI2>60 / 10 din / 3xATR stop). V14 backtest me ye "pakki" nahi thi: ye forward-test hai. Backtest sirf close use karta tha, live me real stop hai, isliye thoda fark. Auto-gate inpe nahi lagta (config `auto_gate.exclude`), 10h stall smart-exit bhi nahi.
3. **Market Regime** (`regime.py`): trend (up/down/sideways), volatility, breadth, har scan par. Home tab, digest aur har naye trade par tag. Sirf batata hai, trade rokta nahi.
4. **Kab/kyu**: har trade band hone par Telegram me "Kab/kyu" line. Dashboard ka naya tab **💼 Strategy Wallets**: wallet table, equity curve, reason/regime/ghante/coin/exit ke hisaab se breakdown, best/worst 5 trades. Telegram: `/sw`, `/why [strategy]`, `/regime`.
5. Regime ka breakdown sirf naye trades se banega (purane trades par tag nahi hai); baaki analysis purane trades par bhi chalta hai.


## Update 15 Dec: wapas ONE shared wallet + regime fix
- Extra per-strategy wallets (₹50,000 x 7) hata diye: ab phir ek hi wallet (start `wallet.start_inr` = 50,000). Equity wahi rahi (≈₹46.3k), trades aur ledger safe; purane alag wallets `paper.wallets_archive` me archive. Naya scan pehle cycle me khud collapse kar dega.
- Strategy-wise hisaab ab bhi milta hai (closed trades se): dashboard tab **💼 Strategy Wallets** (naam wahi), Telegram `/sw`, `/why`.
- Position limit pehle jaisi: global 5 (daily strategies ki apni alag limit 8, taaki slots na chheenein).
- Regime: ab "DOWN" tab bhi dikhata hai jab >=70% coins girte hon + BTC 7 din me -2% se zyada + 50h average ke neeche (UP ka ulta).
- Dobara per-strategy wallet chahiye to config `wallet.per_strategy_wallets: true`.


## Update 19 Dec: strategy wallets wapas ON
- `config.py`: `wallet.per_strategy_wallets = True`. Sirf CHALU strategies ko ₹50,000 wallet milta hai (Trend Pullback, Session Breakout, Donchian, RSI2 = total ₹2,00,000). Band strategies (BB, Confluence, Early Signal) ka record sirf report me.
- Purane trades unki strategy ke wallet me jud jaate hain (Trend Pullback ≈₹47.4k, Session Breakout ≈₹50.1k).
- Wapas ek wallet chahiye to `per_strategy_wallets: False`.


## Update 19 Dec (2): 10 nayi strategies + har strategy ka section + Notes
**Upload:** newstrats.py (NAYA), notes.py (NAYA), daily.py, strategies.py, config.py, paper.py, explain.py, app.py. Phir scan cancel -> Run workflow.

1. **10 nayi paper strategies**, har ek ka apna ₹50,000 wallet (kul 14 wallet = ₹7,00,000 virtual). Sab UNPROVEN, risk chhota (intraday 0.3%, daily 0.2% apne wallet ka):
   Liquidity Sweep+MSS, Value Area+VWAP, Multi-Timeframe, Breakout+Retest, Z-Score Reversion, Momentum Acceleration, Volatility Squeeze, ETH/BTC Relative Strength (sirf ETH), Momentum 20d (daily), EMA 10/30 cross (daily).
   Intraday wali 10 bade coins par (BTC ETH SOL BNB XRP DOGE ADA AVAX LINK LTC), max 3 positions, 6h cooldown, stop/2R target/48h expiry. Auto-gate unpar lagta hai (20 trade ke baad); daily wali gate se bahar.
2. **Nahi jodi:** Order Book Imbalance, Cross-Exchange Arbitrage, Liquidation, CVD, Absorption (free data me history/tick data nahi: nakli result banta). Funding+OI aur Adaptive-Regime alag se (regime module already hai).
3. **Dashboard:** "💼 Strategy Wallets" tab me har strategy ka apna expander-section (wallet, kya karti hai, kab chalti/fail hoti hai, kyu jeeti/haari, last 10 trades). Naya tab nahi joda.
4. **🔒 Notes:** sidebar (upar-left ka > arrow) me. Password sirf Streamlit Secrets me `NOTES_PIN = "..."`. File server par encrypted (cryptography ho to). Streamlit sleep/redeploy par kho sakti hai: "Backup" download ya Telegram backup use karo.


## V15 backtest (8 nayi intraday strategies)
1. `backtest_v15.py` repo ke main folder me, `research_v15.yml` `.github/workflows/` me upload karo. (newstrats.py, daily.py, strategies.py, config.py bhi upload ho chuki honi chahiye: backtest wahi live code chalata hai.)
2. GitHub -> Actions -> **research_v15** -> Run workflow (months = 24). ~15-25 minute.
3. Khatam hone par `backtest_v15_summary.txt` repo me aa jaata hai: use khol ke yahan paste karo.
- Koi setting tune nahi hui; last 40% out-of-sample hai. PROMISING sirf tab jab n>=100, t>=2.5 aur dono hisse positive. Funding model nahi hai.


## V15 result (19 Dec) -> action
24 mahine, 10 coins, fees ke baad: koi strategy pass nahi hui. Saaf negative (t<=-1.8): vwap_profile (-0.16R, t=-5.9), breakout_retest (-0.06R, t=-2.2), vol_squeeze (-0.06R, t=-1.8) -> config me `enabled: false`. Baaki (liq_sweep_mss, mtf_confluence ~0R; zscore, momentum thode negative par pakka nahi; btc_eth_rs +0.16R par t=1.7 aur last-40% negative) chhote risk par live paper me data dene ke liye chalu.


## Update 23 Dec: regime-router, permanent Notes/Chat, Telegram file, wallet balance table
**Upload:** router.py (NAYA), store.py (NAYA), notes.py, chat.py, paper.py, config.py, explain.py, app.py, worker.py, backtest_v15.py.
1. **Market-nature ke hisaab se strategy:** `router.py`. Har (strategy, LONG/SHORT, market type) ka alag hisaab: 30+ live trade me avg <= -0.10R aur z <= -1.5 ho to us market me wo strategy band (signal "regime shadow" ban jaata hai); 20 shadow me avg >= +0.15R, z >= 1.5 ho to dobara khulti hai. Pehle se koi maan-yata (jaise 'uptrend me trend strategy jeetegi') nahi: sirf data. Dashboard (Strategy Wallets tab) me "🧭 Market ke nature ke hisaab se strategy" table + Telegram `/regime` me bhi. Config: `regime_router`; `manual_block: {"RANGE": ["liq_sweep_mss"]}` se zabardasti band kar sakte ho.
2. **Backtest by market type:** `backtest_v15.py` ab har strategy ka UP/DOWN/SIDEWAYS wise result bhi deta hai. Dobara chalao (research_v15) aur summary paste karo: us se tay hoga ki kaun si strategy kis market me chalaani hai (24 cells = kuch kismat se achhe dikhenge, isliye n>=60 dekho).
3. **Notes/Chat hamesha rahe:** Streamlit ki disk temporary hai. Free hal: PRIVATE GitHub repo (jaise `btc-tool-data`) + token. Steps: (a) GitHub me naya PRIVATE repo banao. (b) Settings -> Developer settings -> Fine-grained tokens -> sirf us repo, Contents = Read and write. (c) Streamlit Secrets me: `GH_TOKEN = "..."`, `DATA_REPO = "badmanx075-oss/btc-tool-data"` (optional `DATA_KEY`, warna NOTES_PIN se encrypt). Repo private na ho to kuch store nahi hota. Token kabhi repo me mat likhna.
4. **Telegram par file:** Notes me "📎 Notes ki file Telegram par bhejo"; Chat tab me "💾 Chat history" expander me Download + "📎 File Telegram par bhejo" (TG_TOKEN / TG_CHAT_ID secrets chahiye).
5. **Wallet me kitna bacha:** Strategy Wallets tab ke upar table: har strategy ka equity, free (bacha), trades me laga, return, max DD + total.


## V15 by market type (23 Dec) -> action
Backtest (24 mahine, 10 coins, fees ke baad): koi cell multiple-testing ke baad pakka positive nahi. Saaf negative: vwap_profile (har market), vol_squeeze (trend me -0.25R / -0.51R), breakout_retest (-0.06R). `regime_router.manual_block`: momentum_accel DOWNTREND me (n=366, -0.14R, t=-2.0), zscore_reversion SIDEWAYS me (n=773, -0.10R, t=-2.0). Baaki live data se router khud tay karega.

## 24 Dec - losses ke baad safai
- Live data: session_breakout (LONG/SHORT) aur trend_pullback ka auto-gate band hai; session_breakout SHORT 16 Dec ko 20 shadow (+0.45R) par reopen hua, phir 23 Dec ko dobara band (20 trade, -0.29R) -> reopen rule dhila tha.
- Badlav: auto-gate reopen ab 30 shadow, avg >= +0.20R, z >= 2.0. zscore_reversion band (backtest -0.067R, live 0/4).
- Koi strategy "sirf profit" ki guarantee nahi deti; ye sirf proven-loser ko roakta hai.
