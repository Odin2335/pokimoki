# Pokémon Restock Intelligence System - Quick Start

## ⚡ 5-Minute Setup

### Step 1: Install Dependencies
```cmd
cd c:\Users\yolom\Desktop\pokebot
pip install -r requirements.txt
```

### Step 2: Set Up Telegram (Optional but Recommended)

If you want to receive alerts:

1. Open Telegram app
2. Search for `@BotFather` and chat with it
3. Send `/newbot`
4. Choose a name like "MyPokemonBot"
5. BotFather gives you a TOKEN (copy it)

6. In `restock_config.yaml`, find this section:
   ```yaml
   alerts:
     telegram_bot_token: "PASTE_TOKEN_HERE"
     telegram_chat_id: ""
   ```

7. Message your new bot once
8. Open browser: `https://api.telegram.org/botTOKEN/getUpdates` (replace TOKEN)
9. Find `"id": 1234567890` in the JSON
10. Paste that number as `telegram_chat_id`

### Step 3: Test the System

```cmd
# Check if everything loads correctly
python main.py --help

# Show current status
python main.py --config restock_config.yaml --status

# Test alerts (if configured)
python main.py --config restock_config.yaml --test-alerts
```

### Step 4: Add Your Products

Edit `restock_config.yaml` and add product URLs. For example:

```yaml
targets:
  - name: "Elite Trainer Box"
    shop: "Smyths"
    url: "https://www.smythstoys.com/path/to/product"
    address: "Smyths Toys München"
    priority: 2
    in_stock_terms:
      - "In den Warenkorb"
    out_of_stock_terms:
      - "Ausverkauft"
```

### Step 5: Run

**Single scan to test:**
```cmd
python main.py --config restock_config.yaml --once
```

**Continuous monitoring:**
```cmd
python main.py --config restock_config.yaml --watch
```

**Run for 1 hour only:**
```cmd
python main.py --watch --duration 60
```

## 🎯 Common Commands

| Command | Purpose |
|---------|---------|
| `python main.py --once` | Scan all products once |
| `python main.py --watch` | Run continuous monitoring |
| `python main.py --status` | Show current database status |
| `python main.py --test-alerts` | Test Telegram/Discord alerts |
| `python main.py --help` | Show all options |
| `python main.py --watch --duration 60` | Monitor for 60 minutes |

## 📋 Understanding the Config

### `in_stock_terms` vs `out_of_stock_terms`

These are keywords the system looks for in the HTML page.

**Good examples:**
- ✅ `"In den Warenkorb"` - Add to Cart (Germany)
- ✅ `"Add to cart"` - Add to Cart (English)
- ✅ `"Verfügbar"` - Available
- ✅ `"Ausverkauft"` - Sold Out

**How to find the right keywords:**
1. Visit the store page manually
2. Right-click → "View Page Source" (Ctrl+U)
3. Search for text that appears when product IS in stock
4. Add those terms to `in_stock_terms`
5. Go back later when product IS out of stock
6. Find the distinctive text
7. Add to `out_of_stock_terms`

### Priority Levels

- `priority: 1` = Critical (check first)
- `priority: 3` = Normal (default)
- `priority: 5` = Low (check last)

## 🚨 What Happens When It Runs

1. **Loads config** from `restock_config.yaml`
2. **Scans each URL** (checking HTML for keywords)
3. **Detects status** (available/out of stock)
4. **Saves to database** (history in `restock_monitor.db`)
5. **Sends alert** if status changed (e.g., unavailable → available)
6. **Waits** for next scan interval (default: 5 minutes)
7. **Repeats** indefinitely

## ⚠️ Important Notes

- ✅ This is **100% legal** - only scanning public pages
- ✅ **Defensive**: Random delays, rate limiting, block detection
- ❌ **NO checkout automation** - you must buy manually
- ❌ **NO CAPTCHA bypass** - if shop blocks, we pause
- 🏪 Works with: Smyths, Rossmann, Müller, Galeria, MediaMarkt, Saturn, Thalia, TCG stores

## 🆘 Troubleshooting

### "No module named 'requests'"
```cmd
pip install -r requirements.txt
```

### "Config file not found"
Make sure you're in the right folder:
```cmd
cd c:\Users\yolom\Desktop\pokebot
dir  # Should show main.py, config.py, etc.
```

### "No alert channels configured"
This is just a warning. Scans still work, but you won't get notifications.
Add Telegram token and chat_id to enable alerts.

### "Server blocked request"
Normal protection measure. System waits 6 hours then tries again.
To prevent: increase `scan_interval_seconds` in config (e.g., from 300 to 600).

## 💡 Pro Tips

1. **Test with one product first**, then add more
2. **Use realistic keywords** - too generic keywords = false positives
3. **Start with 5-minute intervals**, extend if needed
4. **Monitor the console output** to see what's being detected
5. **Keep database clean** - old scans are stored indefinitely
6. **Use priority levels** - visit priority 1 stores first when multiple are available

## 📊 Viewing Scan History

```cmd
# Show last 10 scans
sqlite3 restock_monitor.db "SELECT * FROM scan_history ORDER BY timestamp DESC LIMIT 10;"

# Show all products
sqlite3 restock_monitor.db "SELECT * FROM products;"

# Count by shop
sqlite3 restock_monitor.db "SELECT shop, COUNT(*) FROM scan_history GROUP BY shop;"
```

## 🚀 Next Steps

1. ✅ Install dependencies
2. ✅ Set up Telegram alerts
3. ✅ Add your first product
4. ✅ Run `--once` to test
5. ✅ Start monitoring with `--watch`

**Happy hunting! 🎯**
