"""Utility to find and configure the Rocket League window.

Can force the RL window into borderless windowed mode via Win32 API,
so screen capture (mss) can see the game content.
"""

import ctypes
import ctypes.wintypes
import time

# Win32 constants
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_BORDER = 0x00800000
WS_DLGFRAME = 0x00400000
WS_EX_DLGMODALFRAME = 0x00000001
WS_EX_WINDOWEDGE = 0x00000100
WS_EX_CLIENTEDGE = 0x00000200
WS_EX_STATICEDGE = 0x00020000

SWP_FRAMECHANGED = 0x0020
SWP_NOZORDER = 0x0004
SWP_NOOWNERZORDER = 0x0200
HWND_TOP = 0

user32 = ctypes.windll.user32


def find_rl_window():
    """Find the Rocket League window handle."""
    hwnd = user32.FindWindowW(None, "Rocket League")
    if hwnd:
        return hwnd

    # Also try common variants
    for title in ["Rocket League (64-bit, DX11, Cooked)",
                  "Rocket League (64-bit, DX11)",
                  "Rocket League (DX11)"]:
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            return hwnd

    # Enumerate all windows and find one starting with "Rocket League"
    result = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    def enum_callback(hwnd, _):
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value.startswith("Rocket League"):
                result.append(hwnd)
        return True

    user32.EnumWindows(enum_callback, 0)
    return result[0] if result else None


def make_borderless(hwnd=None):
    """Force the Rocket League window into borderless windowed mode.

    Removes window borders/titlebar and resizes to fill the primary monitor.
    Returns True if successful.
    """
    if hwnd is None:
        hwnd = find_rl_window()
    if not hwnd:
        return False

    # Get primary monitor dimensions
    screen_w = user32.GetSystemMetrics(0)
    screen_h = user32.GetSystemMetrics(1)

    # Remove window border styles
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    style &= ~(WS_CAPTION | WS_THICKFRAME | WS_BORDER | WS_DLGFRAME)
    style |= WS_POPUP | WS_VISIBLE
    user32.SetWindowLongW(hwnd, GWL_STYLE, style)

    # Remove extended border styles
    ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ex_style &= ~(WS_EX_DLGMODALFRAME | WS_EX_WINDOWEDGE |
                   WS_EX_CLIENTEDGE | WS_EX_STATICEDGE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)

    # Resize to fill screen
    user32.SetWindowPos(
        hwnd, HWND_TOP, 0, 0, screen_w, screen_h,
        SWP_FRAMECHANGED | SWP_NOZORDER | SWP_NOOWNERZORDER
    )

    return True


def is_rl_foreground():
    """Check if the actual Rocket League game is the foreground window."""
    try:
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        return title.startswith("Rocket League")
    except Exception:
        return False


def wait_for_rl(timeout=60):
    """Wait for Rocket League window to appear, up to timeout seconds.

    Returns the hwnd if found, None if timeout.
    """
    print(f"Waiting for Rocket League window (up to {timeout}s)...")
    start = time.time()
    while time.time() - start < timeout:
        hwnd = find_rl_window()
        if hwnd:
            return hwnd
        time.sleep(2)
    return None
