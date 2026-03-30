"""Rocket League Accessibility Mod — Entry Point.

Uses Florence-2 (local AI vision model) for smart screen reading and ball detection.
Uses EasyOCR for bulk text reads. Everything runs locally — no cloud, no API key.
"""

import threading
import time

from auto_reader import AutoReader
from ball_tracker import BallTracker
from hotkeys import HotkeyListener
from ocr_reader import OCRReader
from rl_window import find_rl_window, make_borderless
from speech import NVDASpeech
from vision_ai import VisionAI


def _auto_borderless(speech):
    """Background thread: wait for RL to appear, then force borderless mode."""
    print("Waiting for Rocket League to open...")
    while True:
        hwnd = find_rl_window()
        if hwnd:
            print("Rocket League window found!")
            time.sleep(3)
            hwnd = find_rl_window()
            if hwnd and make_borderless(hwnd):
                print(">>> Forced Rocket League into borderless windowed mode <<<")
                speech.speak("Rocket League detected. Set to borderless windowed mode.")
            else:
                print("Could not force borderless — change it manually in RL settings:")
                print("  Settings > Video > Display Mode > Borderless Windowed")
                speech.speak(
                    "Rocket League detected but could not force borderless. "
                    "Please set borderless windowed in video settings."
                )
            return
        time.sleep(2)


def _run_diagnostics():
    """Check that prerequisites work."""
    errors = []
    try:
        import mss
        import numpy as np
        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[1])
            arr = np.frombuffer(shot.bgra, dtype=np.uint8)
            if arr.mean() < 3:
                errors.append("Screen capture returned all black — "
                              "make sure RL is in borderless windowed mode, not exclusive fullscreen")
    except Exception as e:
        errors.append(f"Screen capture failed: {e}")

    for err in errors:
        print(f"  [WARNING] {err}")
    return errors


def main():
    print("=== Rocket League Accessibility Mod ===")
    print("Powered by Florence-2 AI (local — no cloud, no API key)")
    print()

    # Pre-flight checks
    diag_errors = _run_diagnostics()

    speech = NVDASpeech()

    if diag_errors:
        for err in diag_errors:
            speech.speak(f"Warning: {err}")

    # Load the AI vision model (shared between OCR reader and ball tracker)
    speech.speak("Loading AI vision model. This may take a moment on first run.")
    vision = VisionAI()
    vision.load()
    speech.speak("AI model loaded. Ready.")

    ocr = OCRReader(vision)
    ball = BallTracker(vision)
    auto = AutoReader(speech, ocr)
    hotkeys = HotkeyListener(speech, ocr, ball, auto)

    hotkeys.start()
    auto.start()

    # Background: wait for RL and force borderless
    borderless_thread = threading.Thread(
        target=_auto_borderless, args=(speech,), daemon=True
    )
    borderless_thread.start()

    print()
    print("Mod is running. Auto-reader is ON.")
    print("Will auto-detect Rocket League and force borderless windowed mode.")
    print()
    print("  F1 = Score + Time  (AI vision)")
    print("  F2 = Boost         (AI vision)")
    print("  F3 = Read Menus    (EasyOCR)")
    print("  F4 = Full Screen   (EasyOCR)")
    print("  F5 = Audio Test Beep")
    print("  F6 = Toggle Ball Tracker")
    print("  F8 = Toggle Auto-Reader on/off")
    print("  F9 = Force Borderless (manual)")
    print()
    print("Press Ctrl+C to exit.")
    print()

    speech.speak("Accessibility mod started. Waiting for Rocket League.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down...")
        auto.stop()
        hotkeys.stop()


if __name__ == "__main__":
    main()
