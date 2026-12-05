# Price Checker Python

[![Deploy to FadeHost](https://fadehost.com/deploy-button.svg)](https://laplace.fadehost.com/register?intent=bot&repo=https://github.com/fahdi756/price-checker-python)

Independent Python 3.12 Telegram bot. This repository is separate from the existing Java Paper plugin and does not modify that project.

## Implemented modules

- Telegram bot startup, /myid, /status, /setwelcome, calculator messages and automatic group/channel registration.
- /coin regular spot market lookup in this order: Binance, OKX, Bitget, Bybit, MEXC, Gate.io, KuCoin, Kraken, BingX, Coinbase, HTX, Upbit, WEEX, then CoinGecko, CoinMarketCap and CoinPaprika.
- /alpha Binance Alpha-only market lookup; Alpha is never used as a fallback for /coin.
- /alpha Binance Alpha-only market lookup and /prep perpetual futures lookup. Futures priority includes Binance, OKX, Bitget, Bybit, MEXC, Gate.io, KuCoin, Kraken and BingX.
- Global market-rank enrichment, quantity calculations and persistent price alerts. Alerts check the nine configured regular spot exchanges concurrently.
- Independent Binance and OKX announcement scanners, with five-second polling, per-chat deduplication and PKT timestamps.
- Binance Alpha airdrop article extraction, strict required-field verification, five-minute reminders, editable aggregate claim progress and completion handling. Claim progress is derived from distinct outgoing token-transfer recipients; no individual claim alerts are sent.
- Alpha TGE lifecycle, automatic allocation/refund/oversubscription calculations and /TGE live display. PancakeSwap Pre-Access frontend responses are parsed when the required campaign fields are present.
- Binance Booster article extraction, with a New Booster Campaign notification only after the campaign is verified as live/active (including Deduct, dynamic tasks, fixed quotas, lucky draws, tiers, eligibility, reward calculations and UTC timestamps). /booster shows active campaigns only. No individual Booster claim notifications or separate Booster Live notification are sent. Incoming token deposits at the dedicated Booster deposit address remain a separate early-signal monitor.
- Read-only Playwright monitoring of the official PancakeSwap Pre-Access portal at pi.pancakeswap.finance. It captures real frontend XHR/fetch JSON responses, stores them in SQLite and extracts Binance Wallet-associated campaign candidates separately from Alpha TGE records.
- BSC address history monitoring for the configured Alpha airdrop, Alpha TGE/Binance Wallet and Booster addresses. An optional new-block WebSocket wakeup accelerates scans; BscScan polling remains the fallback.
- SQLite persistence, restart-safe scanner cursors, per-chat notification deduplication, independent supervised tracker tasks and GitHub Actions tests.

## Setup

Requirements: Python 3.12.

1. Copy .env.example to .env.
2. Add the Telegram bot token and any API credentials you intend to use.
3. Install dependencies:

       pip install -r requirements.txt

4. Install the Chromium browser used for PancakeSwap frontend monitoring:

       playwright install chromium

   On a fresh Linux host, install Playwright's system dependencies as well.

5. Start the bot:

       python -m app

Never commit .env, Telegram tokens, RPC credentials or API keys.

## Commands

- /coin BTC or /coin 5 BTC
- /alpha BTC or /alpha 5 BTC
- /prep BTC
- /alert BTC 100000
- /airdrop
- /TGE
- /booster
- /myid
- /setwelcome Your welcome message

Calculator expressions can be sent as ordinary messages. There is no /calc, /lastairdrop or /lasttge command, and no announcement-history dump command.

## FadeHost deployment

This repository can be deployed as a Python Telegram bot from FadeHost. Connect the private GitHub repository when prompted. Set the start command to `python -m app`. Select Python 3.12 (the project targets Python 3.12). FadeHost supplies the Telegram bot token to bot deployments as `BOT_TOKEN`; the application accepts that name as well as `TELEGRAM_BOT_TOKEN`, `TELEGRAM_TOKEN` and `TOKEN`. The BNB Chain public RPC endpoint is built into the application, so no RPC URL needs to be entered. An explorer API key is only needed to enable indexed transaction-history scanning; keep it in the host secret settings rather than committing it to GitHub. `BSC_WSS_URL` is optional and can remain empty. Never put credentials in GitHub files or chat.

The PancakeSwap browser monitor uses Playwright Chromium. If Chromium is not present in the runtime image, set the FadeHost build command to `playwright install chromium`. Do not use `--with-deps` on hosts where the build process cannot install operating-system packages with root privileges; install the required system libraries through the host image/support instead. The bot also runs blockchain and market scanners, so choose a plan with enough memory for these background tasks; the smallest free tier may be too constrained for the full workload.

## Configuration

- TELEGRAM_BOT_TOKEN (or FadeHost-provided BOT_TOKEN) is required.
- TELEGRAM_ADMIN_IDS controls admin-only welcome configuration.
- The built-in public BNB Chain RPC is used by default. `BSCSCAN_API_KEY` enables indexed BSC history and deposit monitoring; `BSC_WSS_URL` is optional and enables new-block WebSocket wakeups.
- COINMARKETCAP_API_KEY is optional; CoinGecko and CoinPaprika are fallback global data sources.
- DATABASE_PATH controls the SQLite database file.
- Playwright Chromium is required for live PancakeSwap frontend request capture.

## Verification status

GitHub Actions runs the offline test suite and critical Ruff checks on every push. These tests validate parsing, calculations, persistence, deduplication and lifecycle behavior using local or mocked data.

**Live production readiness is not yet confirmed.** Before deployment, the current public exchange endpoints, Binance/OKX announcement schemas, Binance article layouts, PancakeSwap Pre-Access network payloads and BSC event semantics must be exercised in Codespaces with real credentials and live responses. Strict parsers intentionally withhold notifications when required values cannot be verified.

The Binance Wallet parser stores verified campaign candidates separately and correlates eligible Pre-Access TGE records with the Alpha TGE lifecycle. Its campaign-specific public notification layouts remain disabled until those exact formats are defined. The Booster and Alpha airdrop article parsers also need live-page validation; any source-layout mismatch should result in no alert rather than an incomplete alert.
