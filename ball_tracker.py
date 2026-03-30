"""Ball position tracker using Florence-2 AI vision + spatial audio.

Fully automatic — no calibration needed. Florence-2 finds the ball,
color verification rejects false positives, outlier rejection smooths tracking.
Spatial audio beeps indicate ball position (stereo pan + pitch).
"""

import collections
import os
import threading
import time

import mss
import numpy as np
import sounddevice as sd
from PIL import Image

from rl_window import is_rl_foreground
from vision_ai import VisionAI

_DEBUG_ROOT = os.path.join(os.environ.get("USERPROFILE", "."), "Desktop", "rl_debug")
_DEBUG_BALL_DIR = os.path.join(_DEBUG_ROOT, "ball")


class BallTracker:
    """Tracks the Rocket League ball using AI vision — fully automatic."""

    FREQ_LOW = 300
    FREQ_HIGH = 1500

    def __init__(self, vision: VisionAI = None):
        self._vision = vision

        with mss.mss() as sct:
            monitor = sct.monitors[1]
        self._monitor = monitor
        self._screen_w = monitor["width"]
        self._screen_h = monitor["height"]
        self._running = False
        self._thread = None
        self._sample_rate = 44100

        # Viewport
        self._vp_left = 0
        self._vp_top = 0
        self._w = self._screen_w
        self._h = self._screen_h
        self._viewport_detected = False

        self._region = {
            "left": monitor["left"],
            "top": monitor["top"],
            "width": self._screen_w,
            "height": self._screen_h,
        }

        # Recent positions for outlier rejection (normalized 0-1)
        self._pos_history = collections.deque(maxlen=6)

    def _detect_viewport(self, frame_bgr):
        """Auto-detect RL viewport by scanning each edge."""
        if self._viewport_detected:
            return
        self._viewport_detected = True

        gray = np.mean(frame_bgr, axis=2).astype(np.uint8)
        h, w = gray.shape
        col_max = gray.max(axis=0)
        row_max = gray.max(axis=1)

        left = 0
        for i in range(w):
            if col_max[i] > 10:
                left = i
                break
        right = w
        for i in range(w - 1, -1, -1):
            if col_max[i] > 10:
                right = i + 1
                break
        top = 0
        for i in range(h):
            if row_max[i] > 10:
                top = i
                break
        bottom = h
        for i in range(h - 1, -1, -1):
            if row_max[i] > 10:
                bottom = i + 1
                break

        game_w = right - left
        game_h = bottom - top
        if game_w < w - 20 or game_h < h - 20:
            self._vp_left = left
            self._vp_top = top
            self._w = game_w
            self._h = game_h
            print(f"Ball tracker: viewport ({left},{top}) to ({right},{bottom}) = {game_w}x{game_h}")
        else:
            print(f"Ball tracker: no black bars, using full {self._w}x{self._h}")

    def start(self):
        self._running = True
        self._pos_history.clear()
        self._thread = threading.Thread(target=self._track_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    @property
    def active(self):
        return self._running

    def toggle(self):
        if self._running:
            self.stop()
            return False
        else:
            self.start()
            return True

    def _play_spatial_beep(self, norm_x, norm_y):
        """Play a stereo-panned beep based on ball position."""
        freq = self.FREQ_LOW + (norm_y * (self.FREQ_HIGH - self.FREQ_LOW))
        duration = 0.10
        volume = 0.45

        n_samples = int(self._sample_rate * duration)
        t = np.linspace(0, duration, n_samples, endpoint=False)
        tone = np.sin(2 * np.pi * freq * t).astype(np.float32) * volume

        fade = min(n_samples // 6, 300)
        if fade > 0:
            tone[:fade] *= np.linspace(0, 1, fade)
            tone[-fade:] *= np.linspace(1, 0, fade)

        left_vol = 1.0 - norm_x
        right_vol = norm_x
        stereo = np.column_stack([tone * left_vol, tone * right_vol])

        try:
            sd.play(stereo, samplerate=self._sample_rate)
        except Exception as e:
            print(f"Sound error: {e}")

    def _is_outlier(self, cx, cy):
        """Check if a detection is an outlier compared to recent positions."""
        valid = [(x, y) for (x, y) in self._pos_history if x is not None]
        if len(valid) < 2:
            return False  # Not enough history — accept everything at first

        avg_x = np.mean([p[0] for p in valid[-3:]])
        avg_y = np.mean([p[1] for p in valid[-3:]])

        # If the new position jumps more than 35% of the screen from recent average,
        # it's likely a false positive
        dist = ((cx - avg_x) ** 2 + (cy - avg_y) ** 2) ** 0.5
        return dist > 0.35

    def _verify_color(self, field_np, x1, y1, x2, y2, fw, fh):
        """Check if a detected region looks like the ball (grey/silver, not colorful)."""
        px1 = max(0, int(x1 / 999 * fw))
        py1 = max(0, int(y1 / 999 * fh))
        px2 = min(fw, int(x2 / 999 * fw))
        py2 = min(fh, int(y2 / 999 * fh))

        if px2 <= px1 or py2 <= py1:
            return False, "empty"

        region = field_np[py1:py2, px1:px2]
        if region.size == 0:
            return False, "empty"

        # Check saturation — ball is grey/silver (low saturation)
        r = region[:, :, 0].astype(float)
        g = region[:, :, 1].astype(float)
        b = region[:, :, 2].astype(float)
        max_c = np.maximum(np.maximum(r, g), b)
        min_c = np.minimum(np.minimum(r, g), b)
        diff = max_c - min_c
        sat = np.divide(diff, max_c, out=np.zeros_like(diff), where=(max_c > 0))
        mean_sat = float(np.mean(sat))
        mean_bright = float(np.mean(max_c))

        # Reject vivid colors (green field, blue/orange boost)
        if mean_sat > 0.50:
            return False, f"sat={mean_sat:.2f}"
        if mean_bright < 50:
            return False, f"dark={mean_bright:.0f}"

        # Reject if region is too big (entire field detection)
        box_w = px2 - px1
        box_h = py2 - py1
        if box_w > fw * 0.4 or box_h > fh * 0.4:
            return False, f"big={box_w}x{box_h}"

        return True, f"ok sat={mean_sat:.2f} bright={mean_bright:.0f}"

    def _track_loop(self):
        debug_count = 0

        try:
            dev = sd.query_devices(sd.default.device[1], "output")
            print(f"Audio output: {dev['name']}, channels: {dev['max_output_channels']}")
        except Exception as e:
            print(f"Could not query audio device: {e}")

        print("Ball tracker running (AI vision — fully automatic)...")
        os.makedirs(_DEBUG_BALL_DIR, exist_ok=True)

        with mss.mss() as sct:
            while self._running:
                try:
                    if not is_rl_foreground():
                        self._pos_history.clear()
                        time.sleep(1.0)
                        continue

                    # Capture screen
                    screenshot = sct.grab(self._region)
                    frame = np.frombuffer(screenshot.bgra, dtype=np.uint8).reshape(
                        screenshot.height, screenshot.width, 4
                    )
                    frame_bgr = frame[:, :, :3]

                    if not self._viewport_detected:
                        self._detect_viewport(frame_bgr)

                    # Crop to viewport
                    if self._vp_top > 0 or self._vp_left > 0:
                        frame_bgr = frame_bgr[
                            self._vp_top:self._vp_top + self._h,
                            self._vp_left:self._vp_left + self._w
                        ]

                    # Crop out HUD — only scan game field
                    field_top = int(self._h * 0.12)
                    field_bottom = int(self._h * 0.88)
                    field_img = frame_bgr[field_top:field_bottom, :, :]

                    # Convert BGR to RGB for Florence-2
                    pil_img = Image.fromarray(field_img[:, :, ::-1])
                    field_np = np.array(pil_img)
                    fw, fh = pil_img.size

                    # Save debug frames
                    if debug_count < 3:
                        pil_img.save(os.path.join(_DEBUG_BALL_DIR, f"frame_{debug_count}.png"))
                        debug_count += 1

                    # Ask Florence-2 to find the ball
                    if self._vision is not None:
                        boxes = self._vision.find_object(pil_img, "a small grey metallic ball")
                        if not boxes:
                            boxes = self._vision.find_object(pil_img, "the game ball")

                        found = False
                        for (x1, y1, x2, y2) in (boxes or []):
                            # Color verification
                            ok, reason = self._verify_color(field_np, x1, y1, x2, y2, fw, fh)
                            if not ok:
                                print(f"  reject: {reason}")
                                continue

                            # Convert to normalized viewport coordinates
                            cx = (x1 + x2) / 2.0 / 999.0
                            field_h_ratio = (field_bottom - field_top) / self._h
                            cy_field = (y1 + y2) / 2.0 / 999.0
                            cy = 0.12 + cy_field * field_h_ratio
                            norm_y = 1.0 - cy  # invert so higher = higher pitch

                            # Outlier rejection
                            if self._is_outlier(cx, norm_y):
                                print(f"  outlier: ({cx:.2f}, {norm_y:.2f}) — skipped")
                                continue

                            # Valid detection — beep!
                            self._pos_history.append((cx, norm_y))
                            print(f"  BALL at ({cx:.2f}, {norm_y:.2f})")
                            self._play_spatial_beep(cx, norm_y)
                            found = True
                            break

                        if not found:
                            self._pos_history.append((None, None))

                    # No extra sleep — AI takes ~3s per frame naturally

                except Exception as e:
                    print(f"Ball tracker error: {e}")
                    time.sleep(1.0)

        print("Ball tracker stopped")
