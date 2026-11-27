"""Double-click to start MatScreen Studio (runs without a console window)."""
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from matscreen.app import main
    main()
except Exception:
    log = Path.home() / ".matscreen" / "startup_error.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(traceback.format_exc(), encoding="utf-8")
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, f"MatScreen Studio could not start.\n\nDetails: {log}", "MatScreen Studio", 0x10)
    raise
