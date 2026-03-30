"""Global hotkey listener for Rocket League accessibility.

Hotkeys:
  F1 = Score and time
  F2 = Boost amount
  F3 = Read menus
  F4 = Full screen read
  F5 = Test beep
  F6 = Toggle ball tracker
  F8 = Toggle auto-reader on/off
  F9 = Force borderless windowed mode
"""

from pynput import keyboard

from auto_reader import AutoReader
from ball_tracker import BallTracker
from ocr_reader import OCRReader
from rl_window import find_rl_window, is_rl_foreground, make_borderless
from speech import NVDASpeech


class HotkeyListener:
    """Listens for global hotkeys and triggers announcements."""

    def __init__(self, speech: NVDASpeech, ocr: OCRReader, ball: BallTracker,
                 auto: AutoReader):
        self._speech = speech
        self._ocr = ocr
        self._ball = ball
        self._auto = auto
        self._listener = None

    def start(self):
        """Start listening for hotkeys."""
        self._listener = keyboard.Listener(on_press=self._on_press)
        self._listener.daemon = True
        self._listener.start()
        print("Hotkeys active:")
        print("  F1 = Score + Time")
        print("  F2 = Boost")
        print("  F3 = Read Menus")
        print("  F4 = Full Screen Read")
        print("  F5 = Audio Test Beep")
        print("  F6 = Toggle Ball Tracker")
        print("  F8 = Toggle Auto-Reader")
        print("  F9 = Force Borderless Mode")

    def _on_press(self, key):
        """Handle key presses."""
        try:
            # OCR hotkeys only work when RL is the foreground window
            if key in (keyboard.Key.f1, keyboard.Key.f2, keyboard.Key.f3,
                       keyboard.Key.f4) and not is_rl_foreground():
                self._speech.speak("Rocket League is not in the foreground")
                return

            if key == keyboard.Key.f1:
                text = self._ocr.read_score_and_time()
                print(f"  [F1] {text}")
                self._speech.speak(text)

            elif key == keyboard.Key.f2:
                text = self._ocr.read_boost()
                print(f"  [F2] {text}")
                self._speech.speak(text)

            elif key == keyboard.Key.f3:
                self._speech.speak("Reading menus")
                text = self._ocr.read_menus()
                print(f"  [F3] {text}")
                self._speech.speak(text)

            elif key == keyboard.Key.f4:
                self._speech.speak("Reading screen")
                text = self._ocr.read_full_screen()
                print(f"  [F4] {text[:100]}")
                self._speech.speak(text)

            elif key == keyboard.Key.f5:
                import winsound
                winsound.Beep(600, 150)
                self._speech.speak("Beep test")

            elif key == keyboard.Key.f6:
                is_on = self._ball.toggle()
                if is_on:
                    self._speech.speak("Ball tracker on")
                else:
                    self._speech.speak("Ball tracker off")

            elif key == keyboard.Key.f8:
                is_on = self._auto.toggle()
                if is_on:
                    self._speech.speak("Auto reader on")
                else:
                    self._speech.speak("Auto reader off")

            elif key == keyboard.Key.f9:
                self._force_borderless()

        except Exception as e:
            print(f"Hotkey handler error: {e}")
            try:
                self._speech.speak(f"Error: {e}")
            except Exception:
                pass

    def _force_borderless(self):
        """Force RL into borderless windowed mode."""
        hwnd = find_rl_window()
        if not hwnd:
            self._speech.speak("Rocket League window not found")
            print("  [F9] RL window not found")
            return

        if make_borderless(hwnd):
            self._speech.speak("Rocket League set to borderless windowed")
            print("  [F9] Forced borderless mode")
        else:
            self._speech.speak("Could not change window mode")
            print("  [F9] Failed to force borderless")

    def stop(self):
        """Stop listening."""
        self._ball.stop()
        self._auto.stop()
        if self._listener:
            self._listener.stop()
