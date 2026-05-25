# Pokémon Restock Intelligence System

A **legal, ethical, defensive** monitoring system that helps you find Pokémon products at retail price by scanning public product pages, detecting stock changes, and sending fast alerts. **No checkout automation, no CAPTCHA bypass, no unethical practices.**

## 🎯 Features

- ✅ **Product Scanner**: Monitor multiple Pokémon product pages from retailers (Smyths, Rossmann, Müller, Galeria, MediaMarkt, Saturn, Thalia, local TCG stores)
- ✅ **Stock Detection**: Automatically detect status changes (out-of-stock → in-stock, unavailable → available)
- ✅ **Fast Alerts**: Telegram + Discord notifications with shop name, product, status, detected text, product link, and Google Maps directions
- ✅ **Store Tracking**: Track specific store addresses, prioritize visits, generate route suggestions
- ✅ **History Database**: SQLite database recording every scan with timestamps, status, detected text, content hash for pattern analysis
- ✅ **Keyword Configuration**: Define custom keywords for stock detection in YAML
- ✅ **Defensive Monitoring**: Automatic rate limiting, block detection, random delays, graceful error handling
- ✅ **Parallel Scanning**: Scan multiple products concurrently for speed
- ✅ **No Code Hardcoding**: Everything configured via `restock_config.yaml`

## 📋 Requirements

- Python 3.8+
- Windows/Mac/Linux

## 🚀 Quick Start

### 1. Installation

```bash
# Clone/download the repository
cd pokebot

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Telegram Alerts (Required for Alerts)

1. Open Telegram and search for **`@BotFather`**
2. Send `/newbot` and follow instructions
3. Copy the bot token
4. Add it to `restock_config.yaml`:
   ```yaml
   alerts:
     telegram_bot_token: "YOUR_TOKEN_HERE"
     telegram_chat_id: ""
   ```
5. Message your bot on Telegram to create the chat
6. Get your chat ID by opening in browser:
   ```
   https://api.telegram.org/botYOUR_TOKEN/getUpdates
   ```
   Look for `"id": 1234567890` in the JSON response
7. Add chat ID to `restock_config.yaml`:
   ```yaml
   alerts:
     telegram_chat_id: "1234567890"
   ```

### 3. Add Products to Monitor

Edit `restock_config.yaml` and add product URLs under `targets:`:

```yaml
targets:
  - name: "Elite Trainer Box XYZ"
    shop: "Smyths Toys"
    url: "https://www.smythstoys.com/de/de-de/..."
    address: "Smyths Toys, München"
    priority: 2
    in_stock_terms:
      - "In den Warenkorb"
      - "verfügbar"
    out_of_stock_terms:
      - "Ausverkauft"
      - "Nicht verfügbar"
```

### 4. Run Scanner

```bash
# Single scan
python main.py --config restock_config.yaml --once

# Continuous monitoring (will keep running)
python main.py --config restock_config.yaml --watch

# Show current status
python main.py --config restock_config.yaml --status

# Test alert system
python main.py --config restock_config.yaml --test-alerts
```

## 📖 Usage Examples

### Monitor for 1 hour
```bash
python main.py --watch --duration 60
```

### Use custom database
```bash
python main.py --db my_database.db --once
```

### View help
```bash
python main.py --help
```

## 🎯 Configuration Guide

### `restock_config.yaml` Sections

#### Scanning Configuration
```yaml
scan_config:
  scan_interval_seconds: 300        # Check every 5 minutes
  delay_between_requests_seconds: 7 # Pause between requests
  min_delay_seconds: 3              # Random delay range
  max_delay_seconds: 12
  timeout_seconds: 20               # HTTP timeout
  block_pause_seconds: 21600        # 6-hour pause if blocked
  alert_on_unknown_change: false    # Alert on unknown status
```

#### Alert Channels
```yaml
alerts:
  telegram_bot_token: "YOUR_BOT_TOKEN"
  telegram_chat_id: "YOUR_CHAT_ID"
  discord_webhook_url: "YOUR_WEBHOOK_URL"  # Optional
```

#### Product Targets
```yaml
targets:
  - name: "Product Display Name"
    shop: "Store Name"
    url: "https://..."
    address: "Physical Store Address"
    priority: 3                    # 1=highest, 5=lowest
    in_stock_terms:
      - "In den Warenkorb"        # German: "Add to Cart"
      - "verfügbar"               # "Available"
    out_of_stock_terms:
      - "Ausverkauft"             # "Sold Out"
      - "Nicht verfügbar"         # "Not Available"
```

### Keyword Tips

**Use definitive keywords:**
- ✅ "In den Warenkorb" (Add to Cart - strong indicator)
- ✅ "Verfügbar" (Available)
- ✅ "Ausverkauft" (Sold Out)
- ✅ "Click & Collect"

**Avoid generic keywords:**
- ❌ "Pokemon" (too common, appears in out-of-stock pages)
- ❌ "Preis" (Price - not relevant to stock)

**Test your keywords:**
1. Visit the store page manually
2. Look at the HTML source (Ctrl+U)
3. Search for distinctive text when product IS in stock
4. Search for distinctive text when product is OUT of stock

## 📊 Database

Scan history is stored in `restock_monitor.db` (SQLite). This includes:
- **Timestamp**: When scan was performed
- **Shop**: Store name
- **Product**: Product name
- **Status**: available / unavailable / out_of_stock / unknown
- **Detected Text**: Matching keyword snippet
- **Content Hash**: SHA256 of page content (detects changes)
- **HTTP Status**: Server response code
- **Error**: Any error message

### Analyze History

```bash
# View all scans (most recent first)
sqlite3 restock_monitor.db "SELECT * FROM scan_history ORDER BY timestamp DESC LIMIT 10;"

# Show products
sqlite3 restock_monitor.db "SELECT * FROM products;"

# Count scans per product
sqlite3 restock_monitor.db "SELECT product_id, COUNT(*) as scans FROM scan_history GROUP BY product_id;"
```

## 🔒 Legal & Ethical Guidelines

### ✅ What's Allowed

- Scanning public product pages
- Respecting `robots.txt` and rate limits
- Storing scan results for personal use
- Sending yourself alerts
- Manual checkout when product is found

### ❌ What's NOT Allowed

- ❌ Checking out automatically
- ❌ Bypassing CAPTCHA
- ❌ Credential compromise
- ❌ Excessive requests (use configured delays)
- ❌ Violating shop ToS
- ❌ Reselling data or alerts
- ❌ DDoS or intentional server abuse

### Our Defensive Approach

- **Random delays** between requests (3-12 seconds)
- **Block detection** with automatic long pauses (6 hours)
- **Low frequency** default (5-minute intervals)
- **NO proxies** or IP rotation
- **NO Playwright** rendering (just HTTP)
- **NO checkout automation**
- **Transparent logging** of all activity

## 🛠️ Troubleshooting

### "Config file not found"
```bash
# Make sure you're in the right directory
cd c:\Users\yolom\Desktop\pokebot
python main.py --config restock_config.yaml --once
```

### "No alert channels configured"
⚠️ Warning appears if you haven't set Telegram or Discord tokens. Scans will still run but alerts won't send.
- Add Telegram bot token and chat ID to `restock_config.yaml`
- OR set Discord webhook URL
- Run `python main.py --test-alerts` to verify

### "Server blocked request"
If you see `BlockDetected` messages, the system will:
1. Log the block
2. Wait 6 hours (configurable)
3. Try again automatically

**How to avoid:**
- Increase `scan_interval_seconds` (default 300s)
- Increase `delay_between_requests_seconds` (default 7s)
- Start with fewer products

### Database errors
```bash
# Reset database (WARNING: loses history)
rm restock_monitor.db
python main.py --once
```

### Alerts not sending

**Telegram:**
```bash
# Test Telegram connection
python main.py --test-alerts
```

- Verify token is correct: `https://api.telegram.org/botTOKEN/getMe`
- Verify chat_id is correct: `https://api.telegram.org/botTOKEN/getUpdates`
- Make sure you've messaged the bot at least once

**Discord:**
- Verify webhook URL is valid
- Check server settings → webhooks for the URL

### Incorrect stock detection

1. Check the HTML source of the store page (Ctrl+U)
2. Find the exact text when product IS/is NOT available
3. Update `in_stock_terms` and `out_of_stock_terms` in config
4. Test with `--once` flag

## 📚 File Structure

```
pokebot/
├── main.py                      # Main orchestrator & CLI
├── config.py                    # Configuration loader
├── database.py                  # SQLite database operations
├── scanner.py                   # HTTP scanner & content extraction
├── detector.py                  # Stock status detection
├── alerts.py                    # Telegram & Discord alerts
├── routes.py                    # Google Maps & store routing
├── restock_config.yaml          # User configuration
├── restock_monitor.db           # SQLite history database
├── requirements.txt             # Python dependencies
└── README.md                    # This file
```

## 🔄 Monitoring Loop

1. **Load Config** from `restock_config.yaml`
2. **Scan Products** in parallel:
   - Fetch each product page
   - Extract text content
   - Detect stock status (keyword matching)
   - Record result in database
3. **Detect Changes**:
   - Compare current status vs. last scan
   - Identify alert-worthy transitions
4. **Send Alerts** (if configured):
   - Telegram: Rich formatted message
   - Discord: Embed with all details
5. **Wait** for next interval
6. **Repeat** continuously

## 💡 Tips & Best Practices

1. **Start with --once** to test before continuous monitoring
2. **Use specific product URLs** instead of category pages
3. **Test keywords manually** on the store website first
4. **Set realistic priorities** (1-2 for high-value products)
5. **Monitor logs** to see what's being detected
6. **Clean old history** periodically (>90 days)
7. **Be patient** - stores restock at different times

## 📞 Support

For issues:
1. Check the logs (displayed on console)
2. Verify config file syntax (use YAML validator)
3. Test with `--once` flag
4. Check database: `sqlite3 restock_monitor.db ".tables"`

## 📜 License

This tool is designed for personal, legal use only. Always respect store ToS and fair use principles.

---

**Built with ❤️ for Pokémon collectors who value speed and fairness.**

