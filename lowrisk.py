#!/usr/bin/env python3
"""
Pokémon Center Low-Risk Monitor
DEPRECATED: This functionality is now integrated into main.py.
Run 'python main.py --watch' instead for the full system.

This file is kept for backward compatibility but delegates to the main system.
For standalone Pokémon Center monitoring, add it as a target in restock_config.yaml
with render_mode: js and a high scan_interval_seconds (e.g. 900).
"""

import sys
import os


def run():
    print("=" * 60)
    print("  HINWEIS: lowrisk.py ist jetzt in main.py integriert.")
    print("  Pokémon Center ist bereits als Target konfiguriert.")
    print("  Starte stattdessen: python main.py --watch")
    print("=" * 60)

    # Auto-redirect to main
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    from main import main
    sys.argv = ["main.py", "--config", "restock_config.yaml", "--watch"]
    main()


if __name__ == "__main__":
    run()
