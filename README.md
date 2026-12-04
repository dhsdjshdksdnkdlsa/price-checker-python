# Price Checker Python

Independent Telegram market-data and campaign-monitoring bot built for Python 3.12.

This repository is separate from the existing Java Paper plugin and previous bot files. Those projects are not modified.

## Current implementation

- Telegram commands: /coin, /alpha, /prep, /alert, /airdrop, /TGE, /booster, /myid, and admin-only /setwelcome.
- Spot adapters: Binance Alpha, Binance, OKX, Bitget, Bybit, MEXC, Gate.io, KuCoin, CoinGecko, CoinMarketCap (API key), and CoinPaprika.
- Binance USDⓈ-M perpetual futures adapter.
- Global market-rank enrichment through CoinGecko, CoinMarketCap, or CoinPaprika.
- SQLite persistence for alerts, scanner state, announcement destinations, BSC events, and verified campaign records.
- Persistent price-alert polling.
- Independent Binance and OKX announcement scanners with five-second polling, baseline protection, deduplication, and PKT timestamps.
- Telegram groups and channels automatically register when the bot is added; destinations deactivate when the bot is removed.
- Admin-configured group welcome messages.
- BSC address-history ingestion for the separately configured Alpha airdrop, TGE, and Booster addresses.
- Campaign calculation and message-formatting modules for Alpha airdrops, TGE, and Booster.

## Important integration status

This is not yet a production-ready release. The following work still needs implementation and live validation before the campaign commands can report real campaigns:

- Complete exchange coverage for every configured spot and futures priority.
- Verify current Binance Alpha token-list response fields and exchange behavior against live responses.
- Verify announcement API parsing and delivery in real Telegram groups/channels.
- Parse and correlate captured PancakeSwap frontend responses with Binance Wallet campaign lifecycle data; the monitor currently records the actual frontend XHR/fetch JSON responses but does not yet convert them into verified campaign records.\n- Add the remaining campaign-specific source adapters and correlation logic for Alpha airdrops, Alpha TGE, and Booster.
- Decode and reconcile BSC events with official campaign records; raw transfers are never treated as campaign proof.
- Test live lifecycle transitions, reminder editing, claim progress, and recovery after restarts.
- Complete Codespaces integration tests using the user's Telegram token and provider credentials.

Commands intentionally show no active campaign when no verified campaign record exists. They do not invent campaign details or display unverified candidates.

## Requirements

- Python 3.12
- Telegram bot token from BotFather
- BSC RPC URL and BscScan API key for address-history monitoring
- Optional CoinMarketCap API key

## Setup

Create a virtual environment, install requirements.txt, and copy .env.example to .env.

On Windows PowerShell:
    python -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    copy .env.example .env

On Linux/macOS/Codespaces:
    python -m venv .venv
    source .venv/bin/activate
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    cp .env.example .env

Install the browser used for PancakeSwap frontend network monitoring:\n\n    playwright install chromium\n\nOn a fresh Linux host, install Playwright's required system libraries as well.\n\nSet the required values in .env:
- TELEGRAM_BOT_TOKEN
- TELEGRAM_ADMIN_IDS (comma-separated Telegram numeric IDs)
- BSC_RPC_URL
- BSCSCAN_API_KEY

Optional:
- COINMARKETCAP_API_KEY

Never commit the real .env file or any API credentials.

## Run

    python -m app

## Tests

    pytest -q
    ruff check app tests --select E9,F63,F7,F82

GitHub Actions runs the same checks on pushes to main and pull requests.
