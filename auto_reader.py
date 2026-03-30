"""Auto-reader: monitors RL menus and speaks the selected item when it changes.

Only runs OCR when:
1. Rocket League is the foreground window
2. We detect a menu screen (not gameplay)
Speaks via NVDA only when the selected item changes.
"""

import threading
import time

from ocr_reader import OCRReader
from rl_window import is_rl_foreground
from speech import NVDASpeech


class AutoReader:
    """Background thread that auto-reads the selected menu item and speaks on change."""

    SCAN_INTERVAL = 0.8         # seconds between scans (fast enough to catch navigation)
    MENU_CHECK_INTERVAL = 2.0   # seconds between menu-vs-gameplay checks

    def __init__(self, speech: NVDASpeech, ocr: OCRReader):
        self._speech = speech
        self._ocr = ocr
        self._running = False
        self._thread = None
        self._last_text = ""
        self._in_menu = False
        self._last_menu_check = 0.0

    @property
    def active(self):
        return self._running

    def start(self):
        if self._running:
            return
        self._running = True
        self._last_text = ""
        self._in_menu = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        print("Auto-reader started")

    def stop(self):
        self._running = False
        print("Auto-reader stopped")

    def toggle(self):
        if self._running:
            self.stop()
            return False
        else:
            self.start()
            return True

    def _loop(self):
        while self._running:
            try:
                if not is_rl_foreground():
                    self._last_text = ""
                    self._in_menu = False
                    time.sleep(1.0)
                    continue

                # Periodically check if we're in a menu or in gameplay
                now = time.time()
                if now - self._last_menu_check > self.MENU_CHECK_INTERVAL:
                    self._in_menu = self._ocr.is_in_menu()
                    self._last_menu_check = now
                    if not self._in_menu:
                        self._last_text = ""

                # Only OCR when in a menu
                if not self._in_menu:
                    time.sleep(0.5)
                    continue

                # Read the currently selected/highlighted menu item
                text = self._ocr.read_selected_item()

                # Only speak if the selected item changed
                if text and text != self._last_text:
                    print(f"  [auto] selected: {text[:100]}")
                    self._speech.speak(text)
                    self._last_text = text

                time.sleep(self.SCAN_INTERVAL)

            except Exception as e:
                print(f"Auto-reader error: {e}")
                time.sleep(1.0)
