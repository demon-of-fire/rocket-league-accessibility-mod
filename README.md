# Rocket League Accessibility Mod

Accessibility mod for visually impaired Rocket League players. Uses local AI (Florence-2 + EasyOCR) to read the game screen and provide audio feedback — no cloud, no API key, fully private.

## Features

- **Score & Time** (F1) — AI reads the scoreboard
- **Boost** (F2) — AI reads your boost percentage
- **Menu Reading** (F3) — Reads all menu text aloud
- **Full Screen Read** (F4) — Reads everything on screen
- **Ball Tracker** (F6) — Spatial audio beeps show ball position (stereo pan + pitch)
- **Auto-Reader** (F8) — Automatically reads the selected menu item as you navigate
- **Borderless Mode** (F9) — Forces Rocket League into borderless windowed mode

## Hotkeys

| Key | Action |
|-----|--------|
| F1  | Score and time remaining |
| F2  | Boost amount |
| F3  | Read menus |
| F4  | Read full screen |
| F5  | Audio test beep |
| F6  | Toggle ball tracker |
| F8  | Toggle auto-reader |
| F9  | Force borderless windowed mode |

## How It Works

- **Florence-2** (230M param vision AI) runs locally on CPU for smart reads: boost, score, ball detection
- **EasyOCR** (local neural OCR) handles bulk text reads: menus, full screen
- **Spatial audio** beeps indicate ball position — stereo panning for left/right, pitch for height
- **NVDA** screen reader integration for speech output (falls back to Windows SAPI if NVDA not running)
- **Viewport auto-detection** — works on any monitor resolution, handles black bars automatically

## Requirements

- **Python 3.10+** (64-bit)
- **NVDA** screen reader (optional, falls back to Windows SAPI) — https://nvaccess.org

## Setup

```bash
# Install Python packages
pip install -r requirements.txt

# Run the mod
python main.py
```

First run downloads the AI models (~500MB total). They are cached locally after that.

### Building the exe

```bash
pip install pyinstaller
python -m PyInstaller RLAccessibilityMod.spec --noconfirm
```

The exe will be in the `dist/` folder.

## NVDA Controller Client DLL

The mod needs `nvdaControllerClient64.dll` to talk to NVDA. It searches for it in:
- The mod folder (same directory as `main.py`)
- `%APPDATA%\nvda\`
- `%PROGRAMFILES%\NVDA\lib\`

If NVDA is not detected, speech falls back to Windows SAPI (built-in text-to-speech).
