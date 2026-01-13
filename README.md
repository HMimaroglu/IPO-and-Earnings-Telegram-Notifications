# IPO and Earnings Telegram Bot

A Telegram bot that provides upcoming IPO and earnings data on demand. Uses web scraping (no paid APIs).

## Features

- `/ipo` - Get upcoming IPOs
- `/earnings` - Get upcoming earnings reports
- `/summary` - Get both IPOs and earnings
- `/help` - Show available commands

## Setup

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Create a Telegram bot:**
   - Message [@BotFather](https://t.me/botfather) on Telegram
   - Send `/newbot` and follow the prompts
   - Copy the bot token

3. **Get your Chat ID:**
   - Message your new bot
   - Visit `https://api.telegram.org/bot<TOKEN>/getUpdates`
   - Find your `chat_id` in the response

4. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env with your bot token and chat ID
   ```

## Usage

```bash
# Run the bot (listens for commands)
python ipo_earnings_bot.py

# Test scraping without Telegram
python ipo_earnings_bot.py test

# Send a summary once
python ipo_earnings_bot.py summary
```

## Data Sources

- **IPOs:** Nasdaq, StockAnalysis
- **Earnings:** Yahoo Finance, Investing.com
