"""NVDA speech wrapper with SAPI fallback."""

import ctypes
import os
import threading


class NVDASpeech:
    """Speaks text via NVDA Controller Client, falls back to Windows SAPI."""

    def __init__(self):
        self._nvda = None
        self._sapi_engine = None
        self._lock = threading.Lock()
        self._init_nvda()

    def _init_nvda(self):
        """Try to load the NVDA Controller Client DLL."""
        docs = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents")
        search_paths = [
            os.path.join(os.path.dirname(__file__), "nvdaControllerClient64.dll"),
            os.path.join(docs, "fc26mod", "nvda.dll"),
            os.path.join(docs, "fc26mod", "nvdaControllerClient64.dll"),
            os.path.join(
                os.environ.get("APPDATA", ""),
                "nvda", "nvdaControllerClient64.dll",
            ),
            os.path.join(
                os.environ.get("PROGRAMFILES", ""),
                "NVDA", "lib", "nvdaControllerClient64.dll",
            ),
        ]

        for path in search_paths:
            if os.path.isfile(path):
                try:
                    self._nvda = ctypes.windll.LoadLibrary(path)
                    if self._nvda.nvdaController_testIfRunning() == 0:
                        print(f"NVDA connected via {path}")
                        return
                    else:
                        print("NVDA DLL loaded but NVDA is not running")
                        return
                except OSError:
                    continue

        print("NVDA Controller Client DLL not found, will use SAPI fallback")

    def _get_sapi(self):
        """Lazy-init Windows SAPI engine."""
        if self._sapi_engine is None:
            try:
                import pyttsx3
                self._sapi_engine = pyttsx3.init()
                self._sapi_engine.setProperty("rate", 200)
                print("SAPI speech engine initialized as fallback")
            except Exception as e:
                print(f"Failed to init SAPI fallback: {e}")
        return self._sapi_engine

    def speak(self, text: str):
        """Speak text via NVDA, or SAPI if NVDA unavailable."""
        threading.Thread(target=self._speak_impl, args=(text,), daemon=True).start()

    def _speak_impl(self, text: str):
        with self._lock:
            if self._nvda is not None:
                try:
                    if self._nvda.nvdaController_testIfRunning() == 0:
                        self._nvda.nvdaController_cancelSpeech()
                        self._nvda.nvdaController_speakText(text)
                        return
                except Exception:
                    pass

            engine = self._get_sapi()
            if engine:
                try:
                    engine.stop()
                    engine.say(text)
                    engine.runAndWait()
                except Exception as e:
                    print(f"Speech error: {e}")

    def cancel(self):
        """Cancel current speech."""
        if self._nvda is not None:
            try:
                self._nvda.nvdaController_cancelSpeech()
            except Exception:
                pass
