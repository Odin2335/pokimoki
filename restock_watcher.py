#!/usr/bin/env python3
"""
Pokemon Restock Watcher
DEPRECATED: This entire module is superseded by main.py + scanner.py + scanner_js.py.
Run 'python main.py --watch' for the full system with all features.

This file is kept only for reference. All functionality has been integrated into:
  - main.py (orchestrator)
  - scanner.py (HTTP scanning + retry + rate limiting)
  - scanner_js.py (Playwright JS scanning)
  - detector.py (status + price detection)
  - alerts.py (Telegram/Discord with cooldown + daily digest)
  - config.py (YAML config + .env credentials)
  - database.py (SQLite with price tracking)
"""

import sys
import os


def main():
    print("=" * 60)
    print("  HINWEIS: restock_watcher.py ist veraltet.")
    print("  Bitte nutze: python main.py --watch")
    print("=" * 60)
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    from main import main as run_main
    sys.argv = ["main.py", "--config", "restock_config.yaml", "--watch"]
    run_main()


if __name__ == "__main__":
    main()
