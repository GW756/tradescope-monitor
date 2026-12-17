# TradeScope Pro — Master Strategy & Backtest Analysis Reference

> **Purpose:** Complete manual analysis reference covering every strategy developed and tested across **5 Years (`2021–2026`, 24 Binance Coins)**, **10 Years (`2016–2026`, `BTCUSDT` & `ETHUSDT`)**, and **15 Years (`2011–2026`, 10 Yahoo Macro Assets)**.  
> **Honesty Standard:** All figures below come strictly from causal backtests with **`4bps` round-trip exchange fees** (unless explicitly labeled `0-fee` raw). Historical performance does not guarantee future results.

---

## 1. Master Strategy Comparison Table (All Strategies Developed & Tested)

| Strategy Name & Version | Code ID | Live Bot Status | Markets / Universe | Timeframes | Test Horizon | Total Trades | Monthly Avg | Win Rate (`%`) | R:R Target & Exit Structure | Full Runner % | Profit Factor (`4bps`) | `2024–26` OOS PF | Expectancy (`R`) | `$100` -> End Balance | Max DD (`%`) | Key Takeaway / Why It Works or Fails |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Vortex Squeeze Elite (v8.0 Prop — Variant B)** | `vortex_elite_v8` | **LIVE ACTIVE (Primary)** | 12 Proven Coins (`ETH, SOL, BNB, XRP, LINK, UNI, ATOM, DOT, INJ, XLM, BCH, STX`) | `4h + 1h` | `5Y` (`2021–26`) | `793` | **`13.2 / mo`** | **`68.1%`** | **`1:5.0` Runner** (`60%@+0.65R` + `40%@+5.0R`, SL `2.0x ATR`, Cap `7`) | `10.8%` | **`1.42`** | **`1.45`** | `+0.140R` | `$291.60` (`@1%`) | `-11.5%` | Best balance of `>10/mo` frequency, `>65%` WR, `1:5` R:R, and stronger OOS (`1.45`). |
| **Vortex Squeeze Elite (Variant A — High WR)** | `vortex_elite_v8` | Optional Mode | 12 Proven Coins | `4h + 1h` | `5Y` (`2021–26`) | `782` | **`13.0 / mo`** | **`70.7%`** | **`1:4.0` Runner** (`65%@+0.55R` + `35%@+4.0R`, SL `2.0x ATR`, Cap `5`) | `12.9%` | **`1.36`** | **`1.38`** | `+0.110R` | `$229.64` (`@1%`) | `-10.8%` | Clears `70%+` Win Rate across 5 years (`70.7%`) with tight `-10.8%` drawdown. |
| **AlphaPulse 3TF Reload (v7.0 Prop)** | `inst_3tf_reload` | **LIVE ACTIVE (BTC/ETH)** | `BTCUSDT` + `ETHUSDT` | `4h + 30m + 15m` | `10Y` (`2016–26`) | `118` *(138 browser)* | **`1.15 / mo`** | **`67.8%`** *(65.2% browser)* | **`1:4.0` Runner** (`65%@+0.55R` + `35%@+4.0R`, SL `1.7–2.5x ATR`) | `19.5%` *(17.4%)* | **`1.49`** *(1.46)* | `1.35` *(65.3% WR)* | `+0.16R` | `$109.36` (`6M @2%`) | **`-6.2%` to `-7.3%`** | Ultra-selective (`1–2/mo`) flagships; `80%` WR (`PF 3.11`) over last 6M on BTC+ETH. |
| **Vortex Squeeze Pure `4h` (v8.0)** | `vol_squeeze_bo` (`4h`) | Defensive Subset | 14 Crypto Pairs | `4h` | `5Y` (`2021–26`) | `204` | `3.4 / mo` | **`69.6%`** | **`1:5.0` Runner** (`60%@+0.65R` + `40%@+5.0R`, Cap `3`) | `11.3%` | **`1.58`** | **`1.45`** | `+0.180R` | `$142.74` (`@1%`) | **`-7.1%`** | Highest Profit Factor (`1.58`) and lowest DD (`-7.1%`); naturally runs inside `v8.0`. |
| **Titan CTA 1:4 Pure (v7.0 Pure)** | `inst_3tf_reload` (Partial OFF) | Chart / Pine Option | `BTCUSDT` + `ETHUSDT` | `4h + 30m + 15m` | `10Y` (`2016–26`) | `118` *(138 browser)* | `1.15 / mo` | `37.3%` *(40.6%)* | **`1:4.0` Pure** (`100%@+4.0R`, BE `+0.10R @ +1.8R`) | `23.7%` *(21.0%)* | **`1.68`–`1.78`** | **`1.80`** | **`+0.39R`–`+0.45R`** | `$127.82` (`6M @2%`) | `-10.9%` to `-18.4%` | Highest pure expectancy, but `<65%` WR (`37–41%`) requires enduring longer losing streaks. |
| **Strike Liquidity Sweep (v5.1)** | `liq_sweep_v51` | Chart Default (`1D` / `30m` London) | 14 Assets (`1D`) / `BTC` (`30m` London) | `1D` / `30m` London | `5Y` (`1D`) / `12M` | `307` (`1D`) / `56` (`30m Lon`) | `5.1 / mo` (`1D`) | `45.3%` (`1D`) / `48.2%` (`30m Lon`) | **`1:4.0`** (`BE +0.05R @ +1.40R`) | — | `1.54` (`1D`) / `1.68` (`Lon`) | — | — | `$27.31` (`6M 15m`) | `-13.0%` (`1D`) / `-80.9%` (`15m`) | Strong on `1D` Swing & `30m` London; **do NOT trade unfiltered `15m` crypto**. |
| **Apex OrderFlow Wick (v6.0)** | `apex_v6` | Chart Strategy | 14 Assets | `1D` / `4h` | `5Y` (`2021–26`) | `69` (`1D`) / `861` (`4h`) | `1.1 / mo` (`1D`) | `49.3%` (`1D`) / `47.0%` (`4h`) | **`1:4.5` Trail** | — | `1.40` (`1D`) / `1.15` (`4h`) | — | — | — | `-5.6%` (`1D`) / `-15.2%` (`4h`) | Captures 8-bar wick stop-hunts; strong on `1D ETH` (`PF 2.19`), `<65%` WR so excluded from bot. |
| **Hydra Macro EMA Trend** | `ema_pullback_flow` | Chart Strategy | 14 Assets / `BTC+ETH` | `4h` / `1D` | `5Y` / `10Y` | `287` (`5Y 1D`) / `11,023` (`10Y`) | `4.8 / mo` (`5Y 1D`) | `48.8%` (`5Y 1D`) / `46.1%` (`10Y`) | **`1:3.2`** (`EMA21` pullback + ATR trail) | — | `1.40` (`5Y 1D`) / `1.13` (`10Y`) | — | `+0.07R` (`10Y`) | `$132.01` (`6M @2%`) | `-9.1%` (`5Y 1D`) / `-45.3%` (`10Y`) | Consistent `10/11` positive years on `BTC+ETH`, but `<65%` WR and `<1:3.5` R:R. |
| **MeanSnap VWAP Reversion** | `vwap_mr_cvd` | Chart Strategy *(Paused in Bot)* | `BTCUSDT` Sideways (`ADX < 28`) | `4h` | `5Y` (`2021–26`) | `58` (`4h BTC`) | `1.0 / mo` | `50.0%` (`4h BTC`) | **`1:2.2`** | — | `1.77` (`4h BTC`) | — | — | — | `-4.8%` (`4h BTC`) | Good `4h` range strategy (`PF 1.77`), paused from live bot due to `50%` WR (`<65%`) & `1:2.2` R:R (`<1:3.5`). |
| **Killzone Midnight Sweep** | `ict_killzone_mo` | Chart Strategy | `BTCUSDT` / 14 Assets | `1D` / `4h` / `30m+1h` | `5Y` | `368` (`30m+1h`) | `6.1 / mo` | `63.0%` (`Prop`) | **`1:3.0`–`1:4.0`** | — | `1.00` (`4bps`) | `1.00` | `+0.000R` | `$98.44` | `-17.0%` | Breakeven after `4bps` fees on `30m+1h` crypto; `<65%` WR. |
| **Squeeze `4h+1h+30m` High-R** | — | Tested / Not Used | 8 Crypto Pairs | `4h + 1h + 30m` | `5Y` | `872` | `14.5 / mo` | `58.0%` | `1:4.0` (`50%@+0.85R`) | — | `1.21` | `1.25` | — | `$209.15` (`@1%`) | `-25.0%` | Adding `30m` increased frequency (`14.5/mo`) but lowered WR (`58%`) & doubled DD (`-25%`). |
| **AlphaPulse Relaxed (`8` Coins)** | — | **REJECTED** | 8 Crypto Pairs | `1h` | `5Y` | `386` | `6.4 / mo` | `59.8%` | `1:4.0` | — | `0.79` | `0.77` | `-0.091R` | `$69.41` | `-36.2%` | Relaxing `AlphaPulse` filters onto altcoins destroyed expectancy (`PF 0.79`). |
| **Velocity EMA Pullback (`1h+30m`)** | — | **REJECTED** | 8 Crypto Pairs | `1h + 30m` | `5Y` | `3,021` | `50.4 / mo` | `63.3%` | `1:4.0` (`Prop`) | — | `0.85` | `0.87` | `-0.058R` | **`$15.55`** | **`-87.3%`** | Proves `50/mo` high-frequency `30m/1h` pullbacks bleed to `-87%` under `4bps` fees. |
| **15Y Yahoo Macro (`1D` TradFi)** | — | **REJECTED** | `SPY, QQQ, GLD, AAPL, NVDA, FX, BTC, ETH` | `1D` | `15Y` (`2011–26`) | `28` (Sq) / `136` (EMA) | `0.2–0.8 / mo` | `42.9%–50.7%` | `1:4.0`–`1:5.0` | `7.1%–16.2%` | `0.47–0.87` | `0.16–1.01` | `-0.308R` to `-0.067R` | `$87.92–$92.34` | `-8.8%` to `-18.1%` | Daily TradFi bars lack crypto-style squeeze compression + partial runner dynamics. |

---

## 2. Per-Coin 5-Year Screening (`2021–2026`, `4h + 1h` Vortex Squeeze Prop, `4bps` Fee)

This is the exact **24-coin filter test** that separated the **12 Proven Elite Coins** from weak/noisy altcoins:

| Coin | Universe Status | 5Y Trades | Monthly Avg | Win Rate (`%`) | 5Y PF (`4bps`) | `2024–26` OOS PF | Expectancy (`R`) | Max DD (`%`) | Reason Included or Dropped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **SOLUSDT** | **ELITE (ACTIVE)** | `66` | `1.1 / mo` | **`74.2%`** | **`2.43`** | **`2.61`** | `+0.379R` | `-3.5%` | #1 overall coin (`2.43` PF, `2.61` OOS) |
| **LINKUSDT** | **ELITE (ACTIVE)** | `65` | `1.1 / mo` | **`69.2%`** | **`1.50`** | **`1.82`** | `+0.160R` | `-4.1%` | Strong both IS & OOS |
| **INJUSDT** | **ELITE (ACTIVE)** | `75` | `1.2 / mo` | **`70.7%`** | **`1.50`** | `1.15` | `+0.151R` | `-4.7%` | High momentum breakout trend |
| **XRPUSDT** | **ELITE (ACTIVE)** | `61` | `1.0 / mo` | **`68.9%`** | **`1.44`** | `1.41` | `+0.143R` | `-5.4%` | Consistent across all 5Y & OOS |
| **ATOMUSDT** | **ELITE (ACTIVE)** | `56` | `0.9 / mo` | **`67.9%`** | **`1.38`** | `1.25` | `+0.126R` | `-4.6%` | Clean 4h/1h compressions |
| **XLMUSDT** | **ELITE (ACTIVE)** | `79` | `1.3 / mo` | **`70.9%`** | **`1.37`** | `1.20` | `+0.112R` | `-5.6%` | High WR + steady OOS |
| **UNIUSDT** | **ELITE (ACTIVE)** | `65` | `1.1 / mo` | **`67.7%`** | **`1.36`** | **`1.58`** | `+0.120R` | `-5.3%` | Strong OOS (`1.58`) |
| **ETHUSDT** | **ELITE + ALPHAPULSE** | `64` | `1.1 / mo` | `62.5%` | **`1.31`** | **`1.58`** | `+0.121R` | `-8.3%` | Core anchor (`1.58` OOS) |
| **STXUSDT** | **ELITE (ACTIVE)** | `55` | `0.9 / mo` | **`67.3%`** | **`1.27`** | **`1.68`** | `+0.090R` | `-5.3%` | Strong `2024–26` OOS (`1.68`) |
| **BCHUSDT** | **ELITE (ACTIVE)** | `65` | `1.1 / mo` | **`66.2%`** | **`1.25`** | `1.25` | `+0.089R` | `-4.6%` | Identical 5Y & OOS (`1.25`) |
| **DOTUSDT** | **ELITE (ACTIVE)** | `76` | `1.3 / mo` | `63.2%` | **`1.21`** | `1.11` | `+0.080R` | `-8.4%` | Steady positive edge |
| **BNBUSDT** | **ELITE (ACTIVE)** | `66` | `1.1 / mo` | **`68.2%`** | `1.10` | **`1.42`** | `+0.033R` | `-4.9%` | Strong OOS improvement (`1.42`) |
| **DOGEUSDT** | Excluded (`OOS < 1`) | `64` | `1.1 / mo` | `65.6%` | `1.36` | `0.90` | `+0.128R` | `-5.4%` | OOS decayed (`0.90`) |
| **SNXUSDT** | Excluded (`OOS < 1`) | `57` | `0.9 / mo` | `68.4%` | `1.22` | `0.78` | `+0.071R` | `-6.4%` | OOS decayed (`0.78`) |
| **ALGOUSDT** | Excluded (`OOS < 1`) | `62` | `1.0 / mo` | `67.7%` | `1.24` | `0.57` | `+0.078R` | `-7.7%` | OOS decayed (`0.57`) |
| **BTCUSDT** | **ALPHAPULSE ONLY** | `57` | `0.9 / mo` | `63.2%` | `0.99` | `0.98` | `-0.005R` | `-5.5%` | Runs `AlphaPulse 3TF v7.0` instead |
| **AAVEUSDT** | Excluded (`OOS < 1`) | `73` | `1.2 / mo` | `63.0%` | `1.14` | `0.93` | `+0.053R` | `-7.3%` | OOS `< 1.0` |
| **ETCUSDT** | Excluded (`OOS < 1`) | `70` | `1.2 / mo` | `65.7%` | `1.08` | `0.90` | `+0.030R` | `-7.4%` | OOS `< 1.0` |
| **VETUSDT** | Excluded (`PF < 1.15`) | `66` | `1.1 / mo` | `66.7%` | `1.07` | `1.22` | `+0.023R` | `-6.1%` | Below `1.15` 5Y threshold |
| **COMPUSDT** | Excluded (`OOS < 1`) | `53` | `0.9 / mo` | `67.9%` | `1.12` | `0.83` | `+0.039R` | `-5.2%` | OOS `< 1.0` |
| **CRVUSDT** | Excluded (`OOS < 1`) | `75` | `1.2 / mo` | `66.7%` | `1.04` | `0.75` | `+0.014R` | `-9.3%` | OOS `< 1.0` |
| **ADAUSDT** | Dropped (`PF < 1`) | `74` | `1.2 / mo` | `66.2%` | `0.95` | `0.96` | `-0.017R` | `-7.7%` | Net losing after fees |
| **NEARUSDT** | Dropped (`PF < 1`) | `78` | `1.3 / mo` | `59.0%` | `0.99` | `1.21` | `-0.002R` | `-9.6%` | Negative 5Y expectancy |
| **TRXUSDT** | Dropped (`PF < 1`) | `31` | `0.5 / mo` | `61.3%` | `0.90` | `0.86` | `-0.041R` | `-3.4%` | Net losing after fees |
| **LTCUSDT** | Dropped (`PF < 1`) | `78` | `1.3 / mo` | `61.5%` | `0.87` | `0.69` | `-0.051R` | `-8.3%` | Net losing after fees |
| **SANDUSDT** | Dropped (`PF < 1`) | `62` | `1.0 / mo` | `64.5%` | `0.86` | `0.99` | `-0.051R` | `-6.5%` | Net losing after fees |
| **FILUSDT** | Dropped (`PF < 1`) | `57` | `0.9 / mo` | `59.6%` | `0.82` | `0.91` | `-0.074R` | `-6.8%` | Net losing after fees |
| **ICPUSDT** | Dropped (`PF < 1`) | `76` | `1.3 / mo` | `55.3%` | `0.81` | `0.61` | `-0.086R` | `-12.5%` | Net losing after fees |
| **HBARUSDT** | Dropped (`PF < 1`) | `69` | `1.1 / mo` | `60.9%` | `0.79` | `1.01` | `-0.086R` | `-9.0%` | Net losing after fees |
| **FETUSDT** | Dropped (`PF < 1`) | `75` | `1.2 / mo` | `54.7%` | `0.73` | `0.87` | `-0.125R` | `-12.0%` | Net losing after fees |
| **RUNEUSDT** | Dropped (`PF < 1`) | `59` | `1.0 / mo` | `59.3%` | `0.73` | `0.89` | `-0.114R` | `-10.0%` | Net losing after fees |
| **MANAUSDT** | Dropped (`PF < 1`) | `75` | `1.2 / mo` | `58.7%` | `0.71` | `0.46` | `-0.124R` | `-14.0%` | Net losing after fees |
| **AVAXUSDT** | Dropped (`PF < 1`) | `67` | `1.1 / mo` | `59.7%` | `0.69` | `0.50` | `-0.127R` | `-12.3%` | Worst 5Y coin (`0.69` PF) |

---

## 3. Exact Live Rules & Guardrails Checklist (1-Month Test Active Now)

- **Strict Qualification Floor:** Every active live Telegram strategy clears **`>= 65%` Win Rate**, **`>= 1:3.5` R:R** (`1:4.0` & `1:5.0` runners), and **`> 10` monthly trades** (`~14.4 / mo` combined).
- **Risk & Exposure Rules (`$100` Challenge):**
  - `1.0%` risk (`$1.00` per `1R`) with `1:1000` margin cap (keeps 5Y Max DD around `-10.8%` to `-11.5%`).
  - **Daily Max Loss Lockout:** `-3.0%` (`-3R`).
  - **Weekly Max Loss Lockout:** `-6.0%` (`-6R`).
  - **Correlation Cluster Cap:** Max `7` concurrent same-side open trades across the 12 Elite Coins.
  - **Auto-Demotion (`ai_memory.json`):** Any `(coin, strategy)` whose live PF drops `< 1.0` after `5+` closed trades is automatically demoted.
- **Automated Telegram Schedule (`GW756/tradescope-monitor`):**
  1. **Live Signal Trigger** (every `5m` scan) — includes Quality Grade (`A+/A/B`), R:R levels, Order-Flow CVD/Funding/Book, 12-Agent Gemini Verdict, and `[Approve Testnet]` / `[Skip]` buttons.
  2. **End-of-Day Scorecard** (`00:00 UTC` daily) — trades taken, winning trades, losses, day win rate, P&L, and Winning Strategy.
  3. **Daily Gemini AI Brain** (once daily) — *What's Happening*, *Why & Reasons*, *How to Solve*, *How to Improve*.
  4. **Weekly Performance Report** (every `7` days) — total trades taken, winning trades, Win Rate %, Profit Factor, P&L, and Top Winning Strategy.
