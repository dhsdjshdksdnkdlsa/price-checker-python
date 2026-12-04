# Price Checker Python

A completely independent Telegram price-checking and campaign-monitoring bot built with Python 3.12.

> This repository is separate from the existing Java Paper plugin and any previous bot project. No old source files are reused.

## Project status

The repository foundation is being built first. Market integrations and campaign trackers will be implemented and tested in stages. A module is not considered live until its data source, parsing, persistence, notifications, and recovery behavior have been tested.

## Requirements

- Python 3.12
- A Telegram bot token from BotFather
- Optional provider API keys (configured only in local environment variables)

## Local setup

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS/Codespaces:
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `TELEGRAM_BOT_TOKEN`. Never commit your real `.env`.

Run:

```bash
python -m app
```

## Planned modules

- Telegram commands: `/alpha`, `/coin`, `/prep`, `/alert`, `/airdrop`, `/TGE`, `/booster`, `/myid`, `/setwelcome`
- Spot and futures market data providers
- Persistent price alerts and notification deduplication
- Independent Binance and OKX announcement scanners
- Binance Alpha airdrop tracker
- Binance Alpha TGE tracker
- Binance Booster tracker
- Binance Wallet campaign tracker
- BSC RPC/WebSocket monitoring and PancakeSwap data adapters

## Safety and accuracy

- Secrets belong in environment variables, never source files.
- Campaign values must come from verified sources.
- Missing values must be shown as unavailable rather than fabricated.
- Reward calculations must use the actual campaign rules.
- Scanners must be isolated so one provider failure does not stop other scanners.
- Startup must establish scanner baselines to avoid replaying historical alerts.

## Development

Run tests with:

```bash
pytest -q
```
