#!/usr/bin/env python3
"""
IPO and Earnings Telegram Notification Bot
Scrapes upcoming IPOs and earnings data and sends Telegram notifications.
No paid APIs required - uses web scraping.
"""

import requests
from bs4 import BeautifulSoup
import time
from datetime import datetime, timedelta
import os
import logging

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv not installed, use system env vars

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# =============================================================================
# CONFIGURATION - Update these values
# =============================================================================
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', 'YOUR_BOT_TOKEN_HERE')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', 'YOUR_CHAT_ID_HERE')

# How often to check for updates (in seconds)
CHECK_INTERVAL = 3600 * 6  # Every 6 hours

# How many days ahead to look for events
DAYS_AHEAD = 7

# In-memory tracking for update offset
last_update_id = 0

# =============================================================================
# TELEGRAM FUNCTIONS
# =============================================================================

def send_telegram_message(message: str, chat_id: str = None) -> bool:
    """Send a message via Telegram Bot API."""
    if TELEGRAM_BOT_TOKEN == 'YOUR_BOT_TOKEN_HERE':
        logger.warning("Telegram bot token not configured!")
        print(f"[WOULD SEND]: {message}")
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        'chat_id': chat_id or TELEGRAM_CHAT_ID,
        'text': message,
        'parse_mode': 'HTML'
    }

    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code == 200:
            logger.info("Message sent successfully")
            return True
        else:
            logger.error(f"Failed to send message: {response.text}")
            return False
    except Exception as e:
        logger.error(f"Error sending Telegram message: {e}")
        return False


def get_telegram_updates(offset: int = None) -> list:
    """Get updates (incoming messages) from Telegram."""
    if TELEGRAM_BOT_TOKEN == 'YOUR_BOT_TOKEN_HERE':
        return []

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    params = {'timeout': 30}
    if offset:
        params['offset'] = offset

    try:
        response = requests.get(url, params=params, timeout=35)
        if response.status_code == 200:
            data = response.json()
            if data.get('ok'):
                return data.get('result', [])
    except Exception as e:
        logger.error(f"Error getting updates: {e}")

    return []


def handle_command(command: str, chat_id: str):
    """Handle incoming bot commands."""
    command = command.lower().strip()

    if command == '/ipo' or command == '/ipos':
        logger.info(f"Handling /ipo command from chat {chat_id}")
        send_telegram_message("Fetching IPO data...", chat_id)

        ipos = scrape_nasdaq_ipos() or scrape_stockanalysis_ipos()

        if ipos:
            message = format_ipo_message(ipos)
            send_telegram_message(message, chat_id)
        else:
            send_telegram_message("No upcoming IPOs found.", chat_id)

    elif command == '/earnings' or command == '/earning':
        logger.info(f"Handling /earnings command from chat {chat_id}")
        send_telegram_message("Fetching earnings data (this may take a moment)...", chat_id)

        earnings = scrape_yahoo_earnings() or scrape_investing_earnings()

        if earnings:
            message = format_earnings_message(earnings)
            send_telegram_message(message, chat_id)
        else:
            send_telegram_message("No upcoming earnings found.", chat_id)

    elif command == '/summary':
        logger.info(f"Handling /summary command from chat {chat_id}")
        send_telegram_message("Generating summary...", chat_id)

        ipos = scrape_nasdaq_ipos() or scrape_stockanalysis_ipos()
        earnings = scrape_yahoo_earnings()

        message = "<b>IPOs</b>\n"
        if ipos:
            for ipo in ipos[:10]:
                message += f"{ipo.get('symbol', 'TBD')} - {ipo.get('date', 'TBD')}\n"
        else:
            message += "None found\n"

        message += "\n<b>Earnings</b>\n"
        if earnings:
            for e in earnings[:10]:
                message += f"{e.get('symbol', 'N/A')} - {e.get('date', 'TBD')}\n"
        else:
            message += "None found\n"

        send_telegram_message(message, chat_id)

    elif command == '/help' or command == '/start':
        help_message = """<b>IPO & Earnings Bot Commands</b>

/ipo - Get upcoming IPOs
/earnings - Get upcoming earnings reports
/summary - Get a summary of both
/help - Show this help message"""
        send_telegram_message(help_message, chat_id)

    else:
        send_telegram_message("Unknown command. Use /help to see available commands.", chat_id)


def process_updates():
    """Process incoming Telegram updates."""
    global last_update_id
    updates = get_telegram_updates(offset=last_update_id + 1 if last_update_id else None)

    for update in updates:
        update_id = update.get('update_id', 0)

        # Process message
        message = update.get('message', {})
        text = message.get('text', '')
        chat_id = str(message.get('chat', {}).get('id', ''))

        if text and chat_id:
            # Check if it's a command
            if text.startswith('/'):
                handle_command(text.split()[0], chat_id)

        # Update the offset in memory
        if update_id > last_update_id:
            last_update_id = update_id

# =============================================================================
# WEB SCRAPING FUNCTIONS
# =============================================================================

def get_headers() -> dict:
    """Return headers to mimic a browser request."""
    return {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Connection': 'keep-alive',
    }

def scrape_nasdaq_ipos() -> list[dict]:
    """Scrape upcoming IPOs from Nasdaq IPO calendar."""
    ipos = []
    url = "https://www.nasdaq.com/market-activity/ipos"

    try:
        logger.info("Scraping Nasdaq IPO calendar...")
        response = requests.get(url, headers=get_headers(), timeout=15)

        if response.status_code != 200:
            logger.error(f"Failed to fetch Nasdaq IPO page: {response.status_code}")
            return ipos

        soup = BeautifulSoup(response.text, 'html.parser')

        tables = soup.find_all('table')
        for table in tables:
            rows = table.find_all('tr')
            for row in rows[1:]:
                cols = row.find_all('td')
                if len(cols) >= 4:
                    try:
                        company = cols[0].get_text(strip=True)
                        symbol = cols[1].get_text(strip=True) if len(cols) > 1 else 'N/A'
                        date_str = cols[2].get_text(strip=True) if len(cols) > 2 else 'TBD'
                        price = cols[3].get_text(strip=True) if len(cols) > 3 else 'N/A'

                        if company and company != 'Company':
                            ipos.append({
                                'company': company,
                                'symbol': symbol,
                                'date': date_str,
                                'price': price,
                            })
                    except Exception as e:
                        logger.debug(f"Error parsing IPO row: {e}")
                        continue

        logger.info(f"Found {len(ipos)} IPOs from Nasdaq")

    except Exception as e:
        logger.error(f"Error scraping Nasdaq IPOs: {e}")

    return ipos

def scrape_stockanalysis_ipos() -> list[dict]:
    """Scrape upcoming IPOs from StockAnalysis.com as backup source."""
    ipos = []
    url = "https://stockanalysis.com/ipos/calendar/"

    try:
        logger.info("Scraping StockAnalysis IPO calendar...")
        response = requests.get(url, headers=get_headers(), timeout=15)

        if response.status_code != 200:
            logger.error(f"Failed to fetch StockAnalysis page: {response.status_code}")
            return ipos

        soup = BeautifulSoup(response.text, 'html.parser')

        table = soup.find('table')
        if table:
            rows = table.find_all('tr')
            for row in rows[1:]:
                cols = row.find_all('td')
                if len(cols) >= 3:
                    try:
                        date_str = cols[0].get_text(strip=True)
                        symbol = cols[1].get_text(strip=True)
                        company = cols[2].get_text(strip=True) if len(cols) > 2 else 'N/A'

                        if symbol:
                            ipos.append({
                                'company': company,
                                'symbol': symbol,
                                'date': date_str,
                                'price': 'TBD',
                            })
                    except Exception as e:
                        logger.debug(f"Error parsing row: {e}")
                        continue

        logger.info(f"Found {len(ipos)} IPOs from StockAnalysis")

    except Exception as e:
        logger.error(f"Error scraping StockAnalysis IPOs: {e}")

    return ipos

def scrape_yahoo_earnings() -> list[dict]:
    """Scrape upcoming earnings from Yahoo Finance."""
    earnings = []
    today = datetime.now()

    for day_offset in range(DAYS_AHEAD):
        date = today + timedelta(days=day_offset)
        date_str = date.strftime('%Y-%m-%d')
        url = f"https://finance.yahoo.com/calendar/earnings?day={date_str}"

        try:
            logger.info(f"Scraping Yahoo earnings for {date_str}...")
            response = requests.get(url, headers=get_headers(), timeout=15)

            if response.status_code != 200:
                continue

            soup = BeautifulSoup(response.text, 'html.parser')

            table = soup.find('table')
            if table:
                rows = table.find_all('tr')
                for row in rows[1:]:
                    cols = row.find_all('td')
                    if len(cols) >= 3:
                        try:
                            symbol = cols[0].get_text(strip=True)
                            company = cols[1].get_text(strip=True)
                            call_time = cols[2].get_text(strip=True) if len(cols) > 2 else 'N/A'
                            eps_estimate = cols[3].get_text(strip=True) if len(cols) > 3 else 'N/A'

                            if symbol and symbol != 'Symbol':
                                earnings.append({
                                    'company': company,
                                    'symbol': symbol,
                                    'date': date.strftime('%b %d, %Y'),
                                    'time': call_time,
                                    'eps_estimate': eps_estimate,
                                })
                        except Exception as e:
                            logger.debug(f"Error parsing earnings row: {e}")
                            continue

            time.sleep(1)

        except Exception as e:
            logger.error(f"Error scraping Yahoo earnings for {date_str}: {e}")

    logger.info(f"Found {len(earnings)} earnings events")
    return earnings

def scrape_investing_earnings() -> list[dict]:
    """Backup: Scrape earnings from Investing.com"""
    earnings = []
    url = "https://www.investing.com/earnings-calendar/"

    try:
        logger.info("Scraping Investing.com earnings calendar...")
        headers = get_headers()
        headers['Referer'] = 'https://www.investing.com/'

        response = requests.get(url, headers=headers, timeout=15)

        if response.status_code != 200:
            return earnings

        soup = BeautifulSoup(response.text, 'html.parser')

        table = soup.find('table', {'id': 'earningsCalendarData'})
        if table:
            rows = table.find_all('tr')
            for row in rows:
                cols = row.find_all('td')
                if len(cols) >= 4:
                    try:
                        company = cols[1].get_text(strip=True)
                        forecast = cols[3].get_text(strip=True) if len(cols) > 3 else 'N/A'
                        date_elem = row.get('data-date', 'TBD')

                        if company:
                            earnings.append({
                                'company': company,
                                'symbol': 'N/A',
                                'date': date_elem,
                                'eps_estimate': forecast,
                            })
                    except Exception:
                        continue

        logger.info(f"Found {len(earnings)} earnings from Investing.com")

    except Exception as e:
        logger.error(f"Error scraping Investing.com: {e}")

    return earnings

# =============================================================================
# MESSAGE FORMATTING
# =============================================================================

def format_ipo_message(ipos: list[dict]) -> str:
    """Format IPO data into a Telegram message."""
    if not ipos:
        return ""

    message = "<b>Upcoming IPOs</b>\n\n"
    for ipo in ipos[:20]:
        symbol = ipo.get('symbol', 'TBD')
        date = ipo.get('date', 'TBD')
        message += f"{symbol} - {date}\n"

    return message

def format_earnings_message(earnings: list[dict]) -> str:
    """Format earnings data into a Telegram message."""
    if not earnings:
        return ""

    message = "<b>Upcoming Earnings</b>\n\n"
    for e in earnings[:30]:
        symbol = e.get('symbol', 'N/A')
        date = e.get('date', 'TBD')
        message += f"{symbol} - {date}\n"

    return message

# =============================================================================
# MAIN BOT LOGIC
# =============================================================================

def send_daily_summary():
    """Send a daily summary of all upcoming events."""
    logger.info("Generating daily summary...")

    ipos = scrape_nasdaq_ipos() or scrape_stockanalysis_ipos()
    earnings = scrape_yahoo_earnings()

    message = "<b>IPOs</b>\n"
    if ipos:
        for ipo in ipos[:15]:
            message += f"{ipo.get('symbol', 'TBD')} - {ipo.get('date', 'TBD')}\n"
    else:
        message += "None found\n"

    message += "\n<b>Earnings</b>\n"
    if earnings:
        for e in earnings[:15]:
            message += f"{e.get('symbol', 'N/A')} - {e.get('date', 'TBD')}\n"
    else:
        message += "None found\n"

    send_telegram_message(message)

def run_bot():
    """Main loop to run the bot continuously. Only responds to commands."""
    logger.info("=" * 50)
    logger.info("IPO & Earnings Telegram Bot Started")
    logger.info("Listening for commands...")
    logger.info("=" * 50)

    if TELEGRAM_BOT_TOKEN == 'YOUR_BOT_TOKEN_HERE':
        logger.warning("=" * 50)
        logger.warning("TELEGRAM BOT NOT CONFIGURED!")
        logger.warning("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")
        logger.warning("Either via environment variables or in the script")
        logger.warning("=" * 50)

    while True:
        try:
            process_updates()
        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
            break
        except Exception as e:
            logger.error(f"Error in main loop: {e}")
            time.sleep(10)

# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        command = sys.argv[1].lower()

        if command == 'test':
            print("Running in test mode...")
            print("\n--- IPO Data ---")
            ipos = scrape_nasdaq_ipos() or scrape_stockanalysis_ipos()
            for ipo in ipos[:5]:
                print(f"  {ipo}")

            print("\n--- Earnings Data ---")
            earnings = scrape_yahoo_earnings()
            for e in earnings[:5]:
                print(f"  {e}")

        elif command == 'summary':
            send_daily_summary()

        elif command == 'once':
            send_daily_summary()

        else:
            print("Usage: python ipo_earnings_bot.py [test|summary|once]")
            print("  test    - Test scraping without notifications")
            print("  summary - Send daily summary immediately")
            print("  once    - Run check once and exit")
            print("  (no arg) - Run continuously")
    else:
        run_bot()
