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
import json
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

# File to track already notified events
NOTIFIED_FILE = 'notified_events.json'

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


# File to track last processed update
LAST_UPDATE_FILE = 'last_update_id.txt'


def get_last_update_id() -> int:
    """Get the last processed update ID."""
    if os.path.exists(LAST_UPDATE_FILE):
        try:
            with open(LAST_UPDATE_FILE, 'r') as f:
                return int(f.read().strip())
        except Exception:
            pass
    return 0


def save_last_update_id(update_id: int):
    """Save the last processed update ID."""
    try:
        with open(LAST_UPDATE_FILE, 'w') as f:
            f.write(str(update_id))
    except Exception as e:
        logger.error(f"Error saving update ID: {e}")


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

        message = f"<b>Market Events Summary</b>\n"
        message += f"<i>{datetime.now().strftime('%B %d, %Y')}</i>\n\n"

        if ipos:
            message += f"<b>Upcoming IPOs ({len(ipos)})</b>\n"
            for ipo in ipos[:10]:
                message += f"  • {ipo.get('symbol', 'TBD')}: {ipo['company'][:25]} - {ipo.get('date', 'TBD')}\n"
            message += "\n"
        else:
            message += "<b>IPOs:</b> None found\n\n"

        if earnings:
            message += f"<b>Upcoming Earnings ({len(earnings)})</b>\n"
            shown = set()
            for e in earnings[:10]:
                key = e.get('symbol', e['company'])
                if key not in shown:
                    message += f"  • {e.get('symbol', 'N/A')}: {e.get('date', 'TBD')}\n"
                    shown.add(key)
        else:
            message += "<b>Earnings:</b> None found\n"

        send_telegram_message(message, chat_id)

    elif command == '/help' or command == '/start':
        help_message = """<b>IPO & Earnings Bot Commands</b>

/ipo - Get upcoming IPOs
/earnings - Get upcoming earnings reports
/summary - Get a summary of both
/help - Show this help message

The bot also sends automatic notifications for new IPOs and earnings."""
        send_telegram_message(help_message, chat_id)

    else:
        send_telegram_message("Unknown command. Use /help to see available commands.", chat_id)


def process_updates():
    """Process incoming Telegram updates."""
    last_update_id = get_last_update_id()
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

        # Save the update ID
        if update_id > last_update_id:
            last_update_id = update_id
            save_last_update_id(update_id)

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
    """
    Scrape upcoming IPOs from Nasdaq IPO calendar.
    Returns list of IPO dictionaries with company, symbol, date, price, shares.
    """
    ipos = []
    url = "https://www.nasdaq.com/market-activity/ipos"

    try:
        logger.info("Scraping Nasdaq IPO calendar...")
        response = requests.get(url, headers=get_headers(), timeout=15)

        if response.status_code != 200:
            logger.error(f"Failed to fetch Nasdaq IPO page: {response.status_code}")
            return ipos

        soup = BeautifulSoup(response.text, 'html.parser')

        # Look for IPO data in tables
        tables = soup.find_all('table')
        for table in tables:
            rows = table.find_all('tr')
            for row in rows[1:]:  # Skip header row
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
                                'type': 'IPO'
                            })
                    except Exception as e:
                        logger.debug(f"Error parsing IPO row: {e}")
                        continue

        logger.info(f"Found {len(ipos)} IPOs from Nasdaq")

    except Exception as e:
        logger.error(f"Error scraping Nasdaq IPOs: {e}")

    return ipos

def scrape_stockanalysis_ipos() -> list[dict]:
    """
    Scrape upcoming IPOs from StockAnalysis.com as backup source.
    """
    ipos = []
    url = "https://stockanalysis.com/ipos/calendar/"

    try:
        logger.info("Scraping StockAnalysis IPO calendar...")
        response = requests.get(url, headers=get_headers(), timeout=15)

        if response.status_code != 200:
            logger.error(f"Failed to fetch StockAnalysis page: {response.status_code}")
            return ipos

        soup = BeautifulSoup(response.text, 'html.parser')

        # Find the IPO table
        table = soup.find('table')
        if table:
            rows = table.find_all('tr')
            for row in rows[1:]:  # Skip header
                cols = row.find_all('td')
                if len(cols) >= 3:
                    try:
                        date_str = cols[0].get_text(strip=True)
                        company = cols[1].get_text(strip=True)
                        symbol = cols[2].get_text(strip=True) if len(cols) > 2 else 'N/A'

                        if company:
                            ipos.append({
                                'company': company,
                                'symbol': symbol,
                                'date': date_str,
                                'price': 'TBD',
                                'type': 'IPO'
                            })
                    except Exception as e:
                        logger.debug(f"Error parsing row: {e}")
                        continue

        logger.info(f"Found {len(ipos)} IPOs from StockAnalysis")

    except Exception as e:
        logger.error(f"Error scraping StockAnalysis IPOs: {e}")

    return ipos

def scrape_yahoo_earnings() -> list[dict]:
    """
    Scrape upcoming earnings from Yahoo Finance.
    Returns list of earnings dictionaries.
    """
    earnings = []

    # Get earnings for the next 7 days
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

            # Find earnings table
            table = soup.find('table')
            if table:
                rows = table.find_all('tr')
                for row in rows[1:]:  # Skip header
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
                                    'type': 'EARNINGS'
                                })
                        except Exception as e:
                            logger.debug(f"Error parsing earnings row: {e}")
                            continue

            # Small delay between requests
            time.sleep(1)

        except Exception as e:
            logger.error(f"Error scraping Yahoo earnings for {date_str}: {e}")

    logger.info(f"Found {len(earnings)} earnings events")
    return earnings

def scrape_investing_earnings() -> list[dict]:
    """
    Backup: Scrape earnings from Investing.com
    """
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

        # Find earnings table rows
        table = soup.find('table', {'id': 'earningsCalendarData'})
        if table:
            rows = table.find_all('tr')
            for row in rows:
                cols = row.find_all('td')
                if len(cols) >= 4:
                    try:
                        company = cols[1].get_text(strip=True)
                        _ = cols[2].get_text(strip=True) if len(cols) > 2 else 'N/A'  # EPS actual
                        forecast = cols[3].get_text(strip=True) if len(cols) > 3 else 'N/A'

                        # Get date from row attribute or nearby elements
                        date_elem = row.get('data-date', 'TBD')

                        if company:
                            earnings.append({
                                'company': company,
                                'symbol': 'N/A',
                                'date': date_elem,
                                'eps_estimate': forecast,
                                'type': 'EARNINGS'
                            })
                    except Exception as e:
                        continue

        logger.info(f"Found {len(earnings)} earnings from Investing.com")

    except Exception as e:
        logger.error(f"Error scraping Investing.com: {e}")

    return earnings

# =============================================================================
# NOTIFICATION MANAGEMENT
# =============================================================================

def load_notified_events() -> set:
    """Load previously notified events from file."""
    if os.path.exists(NOTIFIED_FILE):
        try:
            with open(NOTIFIED_FILE, 'r') as f:
                return set(json.load(f))
        except Exception as e:
            logger.error(f"Error loading notified events: {e}")
    return set()

def save_notified_events(events: set):
    """Save notified events to file."""
    try:
        with open(NOTIFIED_FILE, 'w') as f:
            json.dump(list(events), f)
    except Exception as e:
        logger.error(f"Error saving notified events: {e}")

def create_event_id(event: dict) -> str:
    """Create a unique ID for an event."""
    return f"{event['type']}_{event.get('symbol', 'NA')}_{event.get('company', 'NA')}_{event.get('date', 'NA')}"

def format_ipo_message(ipos: list[dict]) -> str:
    """Format IPO data into a Telegram message."""
    if not ipos:
        return ""

    message = "<b>Upcoming IPOs</b>\n"
    message += "=" * 30 + "\n\n"

    for ipo in ipos[:15]:  # Limit to 15 to avoid message too long
        message += f"<b>{ipo['company']}</b>\n"
        message += f"   Symbol: {ipo.get('symbol', 'TBD')}\n"
        message += f"   Date: {ipo.get('date', 'TBD')}\n"
        message += f"   Price: {ipo.get('price', 'TBD')}\n\n"

    return message

def format_earnings_message(earnings: list[dict]) -> str:
    """Format earnings data into a Telegram message."""
    if not earnings:
        return ""

    message = "<b>Upcoming Earnings</b>\n"
    message += "=" * 30 + "\n\n"

    # Group by date
    by_date = {}
    for e in earnings:
        date = e.get('date', 'Unknown')
        if date not in by_date:
            by_date[date] = []
        by_date[date].append(e)

    for date, events in list(by_date.items())[:5]:  # Limit to 5 days
        message += f"<b>{date}</b>\n"
        for e in events[:10]:  # Limit to 10 per day
            symbol = e.get('symbol', 'N/A')
            company = e.get('company', 'Unknown')[:30]  # Truncate long names
            time_str = e.get('time', '')
            message += f"   {symbol}: {company}"
            if time_str:
                message += f" ({time_str})"
            message += "\n"
        message += "\n"

    return message

# =============================================================================
# MAIN BOT LOGIC
# =============================================================================

def check_and_notify():
    """Main function to check for events and send notifications."""
    logger.info("Starting check for IPOs and earnings...")

    notified = load_notified_events()

    # Scrape IPOs from multiple sources
    ipos = scrape_nasdaq_ipos()
    if not ipos:
        ipos = scrape_stockanalysis_ipos()

    # Scrape earnings
    earnings = scrape_yahoo_earnings()
    if not earnings:
        earnings = scrape_investing_earnings()

    # Filter for new events only
    new_ipos = []
    for ipo in ipos:
        event_id = create_event_id(ipo)
        if event_id not in notified:
            new_ipos.append(ipo)
            notified.add(event_id)

    new_earnings = []
    for earning in earnings:
        event_id = create_event_id(earning)
        if event_id not in notified:
            new_earnings.append(earning)
            notified.add(event_id)

    # Send notifications
    if new_ipos:
        ipo_message = format_ipo_message(new_ipos)
        if ipo_message:
            send_telegram_message(ipo_message)
            logger.info(f"Sent notification for {len(new_ipos)} new IPOs")

    if new_earnings:
        earnings_message = format_earnings_message(new_earnings)
        if earnings_message:
            send_telegram_message(earnings_message)
            logger.info(f"Sent notification for {len(new_earnings)} new earnings")

    if not new_ipos and not new_earnings:
        logger.info("No new events to notify")

    # Save updated notified set
    save_notified_events(notified)

    # Clean old entries (keep last 1000)
    if len(notified) > 1000:
        notified = set(list(notified)[-500:])
        save_notified_events(notified)

def send_daily_summary():
    """Send a daily summary of all upcoming events."""
    logger.info("Generating daily summary...")

    # Scrape fresh data
    ipos = scrape_nasdaq_ipos() or scrape_stockanalysis_ipos()
    earnings = scrape_yahoo_earnings()

    message = f"<b>Daily Market Events Summary</b>\n"
    message += f"<i>{datetime.now().strftime('%B %d, %Y')}</i>\n\n"

    if ipos:
        message += f"<b>Upcoming IPOs ({len(ipos)} found)</b>\n"
        for ipo in ipos[:10]:
            message += f"   {ipo.get('symbol', 'TBD')}: {ipo['company'][:25]} - {ipo.get('date', 'TBD')}\n"
        message += "\n"
    else:
        message += "<b>IPOs:</b> No upcoming IPOs found\n\n"

    if earnings:
        message += f"<b>Earnings This Week ({len(earnings)} reports)</b>\n"
        # Show top earnings by grouping
        shown = set()
        for e in earnings[:15]:
            key = e.get('symbol', e['company'])
            if key not in shown:
                message += f"   {e.get('symbol', 'N/A')}: {e.get('date', 'TBD')}\n"
                shown.add(key)
        message += "\n"
    else:
        message += "<b>Earnings:</b> No earnings data found\n\n"

    send_telegram_message(message)

def run_bot():
    """Main loop to run the bot continuously."""
    logger.info("=" * 50)
    logger.info("IPO & Earnings Telegram Bot Started")
    logger.info("=" * 50)

    if TELEGRAM_BOT_TOKEN == 'YOUR_BOT_TOKEN_HERE':
        logger.warning("=" * 50)
        logger.warning("TELEGRAM BOT NOT CONFIGURED!")
        logger.warning("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")
        logger.warning("Either via environment variables or in the script")
        logger.warning("=" * 50)

    # Send startup message
    startup_msg = f"IPO & Earnings Bot Started\nCommands: /ipo /earnings /summary /help"
    send_telegram_message(startup_msg)

    # Initial check
    check_and_notify()

    last_daily_summary = None
    last_scheduled_check = time.time()

    while True:
        try:
            current_time = datetime.now()

            # Send daily summary at 8 AM
            if current_time.hour == 8 and last_daily_summary != current_time.date():
                send_daily_summary()
                last_daily_summary = current_time.date()

            # Process incoming commands (polls every ~30 seconds due to long polling)
            process_updates()

            # Check if it's time for scheduled notification check
            if time.time() - last_scheduled_check >= CHECK_INTERVAL:
                logger.info("Running scheduled check...")
                check_and_notify()
                last_scheduled_check = time.time()

        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
            send_telegram_message("IPO & Earnings Bot Stopped")
            break
        except Exception as e:
            logger.error(f"Error in main loop: {e}")
            time.sleep(10)  # Wait before retrying

# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        command = sys.argv[1].lower()

        if command == 'test':
            # Test mode - run once and show results
            print("Running in test mode...")
            print("\n--- IPO Data ---")
            ipos = scrape_nasdaq_ipos() or scrape_stockanalysis_ipos()
            for ipo in ipos[:5]:
                print(f"  {ipo}")

            print("\n--- Earnings Data ---")
            earnings = scrape_yahoo_earnings()
            for e in earnings[:5]:
                print(f"  {e}")

            print("\n--- Test Message ---")
            check_and_notify()

        elif command == 'summary':
            # Just send a summary
            send_daily_summary()

        elif command == 'once':
            # Run check once
            check_and_notify()

        else:
            print("Usage: python ipo_earnings_bot.py [test|summary|once]")
            print("  test    - Test scraping without notifications")
            print("  summary - Send daily summary immediately")
            print("  once    - Run check once and exit")
            print("  (no arg) - Run continuously")
    else:
        # Run continuously
        run_bot()
