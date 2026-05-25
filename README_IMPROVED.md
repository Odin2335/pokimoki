# 🚀 Pokémon TCG Restock Monitor - Quality Edition

Ein **legales, professionelles Monitoring-System** für Pokémon TCG-Produkte. Findet Restocks bei Retailers, sendet Alerts und reduziert False Positives durch **Confidence Scoring & Produkttyp-Erkennung** massiv.

**Neu in dieser Version:**
- ✅ **Sicherheit gehärtet**: Secrets nur in `.env`, nicht im Code
- ✅ **Status-Bug gefixt**: Vorherigen Scanstatus korrekt vor Speichern abgefragt
- ✅ **Confidence Score (0-100)**: Jeder Treffer wird bewertet
- ✅ **Produkttyp-Erkennung**: ETB, Booster, Tin, UPC, etc.
- ✅ **False-Positive-Filter**: Sleeves, Zubehör, Shampoo automatisch rausgefiltert
- ✅ **URL Health Check**: Überwacht Erreichbarkeit & Probleme
- ✅ **Besseres Dashboard**: Filter, Tabs, Qualität sichtbar

---

## 🏗️ Installation

### Voraussetzungen
- Python 3.8+
- pip
- Telegram Bot Token (optional, für Alerts)
- Discord Webhook (optional, für Alerts)

### Schritt-für-Schritt

```bash
# 1. Repository klonen
git clone <repo-url>
cd pokebot

# 2. Abhängigkeiten installieren
pip install -r requirements.txt

# 3. .env konfigurieren
cp .env.example .env
# Bearbeite .env und trage deine Secrets ein:
# - TELEGRAM_BOT_TOKEN
# - TELEGRAM_CHAT_ID
# - DISCORD_WEBHOOK_URL (optional)
```

### .env Beispiel

```env
# Telegram Bot Credentials
TELEGRAM_BOT_TOKEN=1234567890:ABCDefGHIjklmNOpqrSTUvwxYZ1234567
TELEGRAM_CHAT_ID=9876543210

# Discord (optional)
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/123/xyz

# Flask Settings (optional)
FLASK_DEBUG=False
FLASK_HOST=127.0.0.1
FLASK_PORT=5000
```

### ⚠️ SICHERHEIT

- **NIEMALS** Secrets in `restock_config.yaml` oder Python-Code schreiben!
- `.env` wird automatisch by `.gitignore` ignoriert
- Commits prüfen: `git status` vor `git push`

---

## 🚀 Quick Start

### 1. Scanner starten (Produkte überwachen)
```bash
python main.py --watch
```

Output sollte ähnlich aussehen:
```
2024-01-15 10:30:45 │ main     │ INFO    │ Starting scan #1...
2024-01-15 10:30:46 │ scanner  │ INFO    │ [1] Scanning: MediaMarkt/Pokémon Karten
2024-01-15 10:30:47 │ quality  │ INFO    │ 🎯 Quality Score: 85/100 | Type: ETB / Top-Trainer-Box
2024-01-15 10:30:48 │ alerts   │ INFO    │ ✓ Telegram alert sent
```

### 2. Dashboard öffnen (in neuem Terminal)
```bash
python web.py
```

Dann öffnen: **http://127.0.0.1:5000**

### 3. Logs überwachen (in neuem Terminal)
```bash
tail -f pokebot.log
```

---

## 📊 Confidence Score Erklärung

Jeder erkannte Treffer bekommt einen **Score von 0-100**:

| Score | Bedeutung | Alert |
|-------|-----------|-------|
| 90-100 | 🟢 Sehr wahrscheinlich echt | Ja |
| 75-89 | 🟢 Wahrscheinlich echt | Ja |
| 50-74 | 🟡 Unsicher, prüfen | Nein |
| 0-49 | 🔴 Wahrscheinlich False Positive | Nein |

### Scoring-Regeln

Der Score wird berechnet aus:
- ✓ Titel enthält "Pokémon" oder "Pokemon" → +15
- ✓ Titel enthält "TCG" oder "Sammelkarten" → +15
- ✓ Produkttyp erkannt (ETB, Booster, etc.) → +20
- ✓ Preis in realistischem Bereich → +15
- ✓ "In den Warenkorb" Button aktiv → +15
- ✗ Blacklisted Wort (Sleeves, Shampoo) → -50
- ✗ Nur Suchseite ohne Produktkarte → -35
- ✗ Preis unrealistisch → -25
- ✗ Kein Produkttitel erkannt → -20

---

## 🎯 Produkttyp-Erkennung

Der Bot erkennt automatisch:

- **ETB / Top-Trainer-Box** – ~60€
- **Booster Bundle** – ~30€
- **Booster Display** – ~150€
- **Einzelbooster** – ~5€
- **Tin** – ~20€
- **Mini Tin** – ~12€
- **UPC / Ultra Premium Collection** – ~120€
- **Kollektion / Collection** – variabel
- **Blister** – ~10€
- **Build & Battle** – ~20€
- **Starter Deck** – ~15€

Jeder Typ hat UVP-Bereiche. Abweichungen (z.B. Tin für 2€) senken den Score.

---

## ⛔ Automatische Filter (Blacklist)

Diese Produkte werden **automatisch ignoriert**:

- Sleeves / Schutzhüllen
- Deck Boxes
- Binder
- Poster
- Plüschfiguren
- Funko Pop
- Shampoo / Kosmetik
- Kleidung (Shirts, Kappen)
- Puzzle
- Poster
- Kalender
- Zubehör (allgemein)

Falls ein Produkt diese Wörter enthält → Score sinkt um -50 → Alert unterdrückt.

---

## 📍 URL Health Check

Überwacht, ob die Shops erreichbar sind:

```
✅ 200 OK       - Seite funktioniert normal
⚠️  403 Blocked  - Shop sperrt Bots
❌ 404 Not Found - URL existiert nicht mehr
⏱️  Timeout      - Seite antwortet nicht
🤖 Captcha       - Bot-Protection erkannt
```

Die URL Health wird im Dashboard angezeigt.

---

## 🔐 Sicherheit & Best Practices

### 1. Secrets NIEMALS im Code
```python
# ❌ FALSCH
alerts = AlertRouter(
    telegram_token="1234567890:ABCDEF",  # Niemals!
)
```

```python
# ✅ RICHTIG
import os
token = os.environ.get('TELEGRAM_BOT_TOKEN')
alerts = AlertRouter(telegram_token=token)
```

### 2. .env Sicherheit
```bash
# Prüfe VOR dem Commit
git diff  # Darf keine Secrets zeigen!
grep -r "TELEGRAM_BOT_TOKEN" *.py  # Darf nichts finden!
```

### 3. Flask in Produktion
```python
# ❌ Niemals auf 0.0.0.0 mit debug=True
app.run(host="0.0.0.0", debug=True)  # Unsicher!

# ✅ Local nur, oder mit Reverse Proxy
app.run(host="127.0.0.1", debug=False)  # Sicher
# Oder mit nginx/Apache in Produktion
```

---

## 🧪 Tests ausführen

Quality Module testen:
```bash
python test_quality.py
```

Beispiel-Output:
```
TEST 1: Product Type Detection
✓ 'Pokémon TCG Elite Trainer Box' → ETB / Top-Trainer-Box (0.95)
✓ 'Pokémon Sleeves 100er' → Accessory (0.87)

TEST 2: Blacklist Filtering
✓ 'Pokémon TCG Sleeves' → Blacklisted: True (sleeves)
✓ 'Pokémon Shampoo' → Blacklisted: True (shampoo)

TEST 3: Confidence Scoring
✓ 'Good hit: ETB with cart' → 92/100 (alert)
✗ 'Search page' → 35/100 (ignore)
✗ 'Accessories' → 18/100 (ignore) ⛔ BLACKLISTED
```

---

## 📋 Konfiguration

### restock_config.yaml

```yaml
# Scan-Verhalten
scan_config:
  scan_interval_seconds: 60
  high_priority_interval_seconds: 30
  timeout_seconds: 15
  max_retries: 3

# Standort-Filter (optional)
location:
  enabled: true
  home_address: München, Deutschland
  radius_km: 125.0

# Alert-Konfiguration (Secrets aus .env!)
alerts:
  telegram_bot_token: null  # Aus TELEGRAM_BOT_TOKEN env var
  telegram_chat_id: null
  discord_webhook_url: null

# Zu überwachende Produkte
targets:
  - name: "Pokémon Center EU - TCG"
    shop: Pokemon Center
    priority: 1
    url: https://www.pokemoncenter.com/en-gb/category/trading-card-game
    render_mode: js
    in_stock_terms:
      - Add to Cart
      - In Stock
    out_of_stock_terms:
      - Out of Stock
      - Sold Out
```

---

## 📊 Dashboard Features

### Statuskarten
- **Aktive Produkte** - Wie viele überwacht
- **Verfügbare Treffer (24h)** - Counts in letzer 24h
- **Hochwertige Treffer (80+)** - Nur gute Scores
- **Fehler/Blocks** - Problematische URLs

### Filter
- **Shop** - Nach Einzelhändler filtern
- **Produkttyp** - ETB, Booster, Tin, etc.
- **Status** - Available/Unavailable/Error
- **Min. Confidence** - Slider
- **Preisbereich** - Min-Max

### Tabs
- **Available Hits** - Verfügbare & hochwertig
- **Suspicious** - Mittlere Confidence (zum Review)
- **Errors** - Probleme & Blocks
- **All** - Alles

### Tabelle
| Spalte | Info |
|--------|------|
| Product | Produktname |
| Shop | Einzelhändler |
| Type | Erkannter Produkttyp |
| Status | Available/Unavailable/Error |
| Price | €-Betrag (falls erkannt) |
| Confidence | 0-100 Score mit Balken |
| Last Scan | Zeitstempel |
| Action | Link zur Seite |

---

## 🐛 Troubleshooting

### "ModuleNotFoundError: No module named 'quality'"
```bash
# Stelle sicher, dass quality.py im gleichen Verzeichnis ist
ls -la *.py | grep quality
# Sollte zeigen: quality.py

# Oder: Zu main.py gehen
cd /path/to/pokebot
python main.py --watch
```

### "TELEGRAM_BOT_TOKEN not found"
```bash
# Prüfe .env
cat .env | grep TELEGRAM

# Sollte zeigen:
# TELEGRAM_BOT_TOKEN=1234567890:ABCDEF...

# Falls nicht, editiere .env
nano .env
```

### "Dashboard shows 0 products"
```bash
# Prüfe restock_config.yaml
head -30 restock_config.yaml | grep -A 10 targets:

# Sollte targets haben

# Starte dann Scanner neu
python main.py --watch
```

### "Too many HTTP 403 errors"
- Shop blockiert Bot-Traffic
- Verringere `scan_interval_seconds` in config
- Nutze `delay_between_requests_seconds`
- Erwäge Proxies (in config: `proxy.enabled: true`)

---

## 📝 Logs verstehen

Wichtige Log-Kategorien:

```
[SCAN]    - Neuer Scan gestartet
[ALERT]   - Alert wurde gesendet
[QUALITY] - Quality Score berechnet
[CART]    - Warenkorb-Button Check
[ERROR]   - Fehler aufgetreten
[BLOCK]   - Shop hat Bot blockiert
```

Beispiel-Log:
```
2024-01-15 10:30:46 │ scanner  │ INFO │ [1] Scanning: MediaMarkt/Pokémon Karten
2024-01-15 10:30:47 │ detector │ INFO │ Status: available
2024-01-15 10:30:47 │ quality  │ INFO │ 🎯 Quality Score: 87/100 | Type: ETB
2024-01-15 10:30:48 │ alerts   │ INFO │ 🚨 ALERT: MediaMarkt/Pokémon Center EU
```

---

## 🔄 Workflow

```
1. Starte Scanner:          python main.py --watch
2. Öffne Dashboard:         http://127.0.0.1:5000
3. Filter & beobachte:      Verfügbare Treffer in Echtzeit
4. Erhalte Alerts:          Telegram/Discord bei neuen Hits
5. Prüfe Verdächtige:       "Suspicious" Tab für Review
6. Monitor Probleme:        "URL Health" Tab
```

---

## 📌 Wichtige Dateien

```
pokebot/
├── main.py                 ← Hauptprogramm (Scanner)
├── web.py                  ← Dashboard
├── quality.py              ← Confidence Scoring & Filterung (NEU)
├── url_health_check.py     ← URL Health Monitoring (NEU)
├── database.py             ← SQLite mit neuen Spalten
├── config.py               ← Lädt aus .env + YAML
├── alerts.py               ← Telegram/Discord Alerts
├── detector.py             ← Status-Erkennung
├── scanner.py              ← HTTP + Retry-Logik
├── restock_config.yaml     ← Produkte & Shops (Secrets entfernt!)
├── .env.example            ← Template (kopiere zu .env!)
├── requirements.txt        ← Python Dependencies
└── templates/
    ├── dashboard.html      ← Alt
    └── dashboard_new.html  ← Neu mit Filter & Quality
```

---

## 🤝 Support & Feedback

**Bugs melden:**
```bash
git issue new "Confidence Score berechnet falsch"
```

**Features anfragen:**
```bash
git issue new "Mehr Filter im Dashboard"
```

---

## 📜 Lizenz

MIT License - frei nutzbar, siehe LICENSE.md

---

## ⚡ Quick Command Reference

```bash
# Scanner starten
python main.py --watch

# Dashboard starten (neues Terminal)
python web.py

# Logs anschauen
tail -f pokebot.log

# Quality Tests
python test_quality.py

# URL Health Tests
python url_health_check.py

# Scanner + Dashboard
python main.py --watch & python web.py

# Datenbank zurücksetzen (⚠️ Vorsicht!)
rm restock_monitor.db
python main.py --watch
```

---

**Viel Erfolg beim Pokémon TCG Restock Monitoring! 🔥**
