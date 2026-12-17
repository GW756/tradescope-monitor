# TradeScope Pro — World-Class Live Execution & Non-US VPS Upgrade Guide

Your **v9.0 Chandelier Engine** is currently live 24/7 on GitHub Actions (`GW756/tradescope-monitor`). When your 1-month forward test confirms live performance and you want **`< 300ms` WebSocket execution** + **auto-trading on Binance Futures Testnet / Live**, follow these steps:

---

## Step 1 — Connect Binance Futures Testnet (Zero Money Risk)
1. Sign up free at **https://testnet.binancefuture.com/** and generate an API Key + Secret.
2. In your GitHub repo (`GW756/tradescope-monitor`) -> **Settings -> Secrets and variables -> Actions -> New repository secret**, add:
   - `BINANCE_TESTNET_API_KEY`
   - `BINANCE_TESTNET_SECRET`
3. Whenever a live Telegram signal arrives, tap **`✅ Approve $X.XX Testnet`** on your phone — `live_telegram_monitor.py` automatically places a Market entry + **native exchange `STOP_MARKET` SL** on Binance Testnet and logs your actual fill price & `slippage_bps`!

---

## Step 2 — Graduate to a Non-US `$5/mo` Linux VPS (Optional, After 20+ Forward Trades)
Why a non-US VPS (Singapore, Tokyo, or Frankfurt) is the final upgrade for **#1 latency & full futures order flow**:
1. **Zero Geo-Block (`HTTP 200` on All Futures APIs):** Unlocks real-time `fapi.binance.com` **Funding Rate, Open Interest `ΔOI%`, Long/Short Ratio, and `aggTrades` CVD** on all 13 coins without US Azure IP blocks.
2. **Continuous `< 300ms` Execution:** Run `python3 live_telegram_monitor.py --loop --interval 60` via `systemd` or `tmux` 24/7 so signals fire right at candle close instead of waiting on 5-minute cron queues.
3. **Never Enable Withdrawals:** When graduating from Testnet to live `$100` capital, restrict Exchange API keys strictly to **Futures Trading ONLY** (`Enable Withdrawals` **UNCHECKED**) and IP-whitelist your VPS IP!
