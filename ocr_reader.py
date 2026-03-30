"""Screen capture + AI for reading Rocket League HUD and menus.

Uses Florence-2 (local vision AI) for smart reads: boost, score, selected item.
Uses EasyOCR (local neural OCR) for bulk text: full menu reads, full screen.
Zones are percentage-based within the RL viewport (accounting for letterboxing).
"""

import os
import re

import easyocr
import mss
import numpy as np
from PIL import Image, ImageOps

from vision_ai import VisionAI

# ---------------------------------------------------------------------------
# Zone definitions as (left%, top%, width%, height%)
# Relative to the RL VIEWPORT, not the full screen.
# ---------------------------------------------------------------------------

HUD_ZONES = {
    "score":     (0.35, 0.00, 0.20, 0.10),
    "time":      (0.38, 0.06, 0.18, 0.06),
    "boost":     (0.80, 0.68, 0.20, 0.26),
    "boost_num": (0.84, 0.72, 0.14, 0.16),
}

MENU_ZONES = {
    "menu_top":    (0.10, 0.02, 0.80, 0.08),
    "menu_left":   (0.02, 0.10, 0.22, 0.75),
    "menu_center": (0.25, 0.15, 0.55, 0.65),
    "menu_bottom": (0.10, 0.88, 0.80, 0.10),
}

FULL_ZONE = (0.0, 0.0, 1.0, 1.0)


class OCRReader:
    """Reads Rocket League HUD elements and menus via local AI."""

    def __init__(self, vision: VisionAI):
        self._vision = vision

        with mss.mss() as sct:
            self._monitor = sct.monitors[1]
        self._w = self._monitor["width"]
        self._h = self._monitor["height"]

        # Viewport (auto-detected on first capture)
        self._rl_left = 0
        self._rl_top = 0
        self._rl_w = self._w
        self._rl_h = self._h
        self._viewport_detected = False

        # EasyOCR reader (lazy init for bulk text reads)
        self._reader = None

        print(f"OCR initialized: {self._w}x{self._h}")

    def _get_reader(self):
        """Lazy-init EasyOCR reader for bulk text reads."""
        if self._reader is None:
            print("Loading EasyOCR model...")
            self._reader = easyocr.Reader(['en'], gpu=False, verbose=False)
            print("EasyOCR loaded!")
        return self._reader

    def _detect_viewport(self):
        """Auto-detect the RL viewport by scanning each edge for black bars."""
        if self._viewport_detected:
            return
        self._viewport_detected = True

        try:
            with mss.mss() as sct:
                shot = sct.grab(self._monitor)
                frame = np.frombuffer(shot.bgra, dtype=np.uint8).reshape(
                    shot.height, shot.width, 4
                )
                gray = frame[:, :, :3].max(axis=2)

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

            if game_w < self._w - 20 or game_h < self._h - 20:
                self._rl_left = left
                self._rl_top = top
                self._rl_w = game_w
                self._rl_h = game_h
                print(f"Detected game viewport: ({left},{top}) to ({right},{bottom}) = {game_w}x{game_h}")
            else:
                print(f"No black bars detected — RL fills {self._w}x{self._h}")

        except Exception as e:
            print(f"Viewport detection failed (using full screen): {e}")

    def _grab_zone(self, zone_tuple):
        """Grab a screen region defined as (left%, top%, width%, height%)."""
        if not self._viewport_detected:
            self._detect_viewport()
        left_pct, top_pct, width_pct, height_pct = zone_tuple
        region = {
            "left": self._monitor["left"] + self._rl_left + int(self._rl_w * left_pct),
            "top": self._monitor["top"] + self._rl_top + int(self._rl_h * top_pct),
            "width": max(1, int(self._rl_w * width_pct)),
            "height": max(1, int(self._rl_h * height_pct)),
        }
        with mss.mss() as sct:
            screenshot = sct.grab(region)
            return Image.frombytes(
                "RGB", screenshot.size, screenshot.bgra, "raw", "BGRX"
            )

    def _debug_save(self, img, filename):
        debug_dir = os.path.join(
            os.environ.get("USERPROFILE", "."), "Desktop", "rl_debug"
        )
        os.makedirs(debug_dir, exist_ok=True)
        try:
            if isinstance(img, np.ndarray):
                Image.fromarray(img).save(os.path.join(debug_dir, filename))
            else:
                img.save(os.path.join(debug_dir, filename))
        except Exception:
            pass

    # --- In-Game HUD (Florence-2 AI) ---

    def read_score_and_time(self) -> str:
        """Read score and time using Florence-2 AI vision."""
        # Grab wide top area that includes both score and time
        wide_top = self._grab_zone((0.25, 0.00, 0.50, 0.14))
        self._debug_save(wide_top, "score_time_zone.png")

        # Use AI to read all text in the scoreboard area
        text = self._vision.read_text(wide_top)
        print(f"  [AI score/time] raw: '{text}'")

        if not text:
            return "Could not read score or time"

        # Parse numbers from the AI response
        nums = re.findall(r"\d+", text)
        result = []

        if len(nums) >= 3:
            # Likely: score1, score2, time components
            result.append(f"Blue {nums[0]}, Orange {nums[1]}")
            remaining = nums[2:]
            if len(remaining) >= 2:
                result.append(f"{remaining[0]} minutes {remaining[1]} seconds remaining")
            elif remaining:
                val = int(remaining[0])
                if val > 59:
                    result.append(f"{val // 60} minutes {val % 60} seconds remaining")
                else:
                    result.append(f"{val} seconds remaining")
        elif len(nums) == 2:
            # Could be two scores or time
            if int(nums[0]) <= 20 and int(nums[1]) <= 20:
                result.append(f"Blue {nums[0]}, Orange {nums[1]}")
            else:
                result.append(f"{nums[0]} minutes {nums[1]} seconds remaining")
        elif len(nums) == 1:
            result.append(f"Number on screen: {nums[0]}")

        if result:
            return ". ".join(result)

        # If AI found text but no numbers, speak whatever it found
        return f"Top of screen: {text}"

    def read_boost(self) -> str:
        """Read boost percentage using Florence-2 AI vision."""
        # Try primary zone first, then wider fallbacks
        zones = [
            ("primary", HUD_ZONES["boost_num"]),
            ("wide", HUD_ZONES["boost"]),
            ("wider", (0.78, 0.66, 0.22, 0.24)),
        ]

        for zone_name, zone in zones:
            img = self._grab_zone(zone)
            self._debug_save(img, f"boost_{zone_name}.png")

            text = self._vision.read_text(img)
            print(f"  [AI boost {zone_name}] raw: '{text}'")

            if text:
                nums = re.findall(r"\d+", text)
                for n in nums:
                    val = int(n)
                    if 0 <= val <= 100:
                        return f"Boost: {val} percent"

        return "Could not read boost"

    # --- Menus (EasyOCR for bulk text, Florence-2 for selected item) ---

    def read_menus(self) -> str:
        """Read all menu zones using EasyOCR (fast bulk text)."""
        reader = self._get_reader()
        parts = []

        for zone_name, zone_tuple in MENU_ZONES.items():
            img = self._grab_zone(zone_tuple)
            img_np = np.array(img)

            # Upscale small images
            h, w = img_np.shape[:2]
            if w < 200 or h < 50:
                scale = max(3, 200 // max(w, 1))
                img_np = np.array(Image.fromarray(img_np).resize(
                    (w * scale, h * scale), Image.LANCZOS
                ))

            try:
                results = reader.readtext(img_np, detail=1, paragraph=False)
                texts = [text for (_, text, conf) in results if conf > 0.3 and len(text.strip()) > 0]
            except Exception:
                texts = []

            if texts:
                label = {
                    "menu_top": "Title",
                    "menu_left": "Sidebar",
                    "menu_center": "Center",
                    "menu_bottom": "Bottom",
                }.get(zone_name, zone_name)
                combined = ", ".join(texts)
                parts.append(f"{label}: {combined}")
                print(f"  [menu] {zone_name}: {combined[:80]}")

        if parts:
            return ". ".join(parts)
        return ""

    def read_selected_item(self) -> str:
        """Read the currently highlighted/selected menu item.

        Uses EasyOCR to find all text with bounding boxes, then checks
        which text region has the brightest background (= highlighted/selected).
        EasyOCR is more reliable than Florence-2 for region-based text detection.
        """
        reader = self._get_reader()

        # Check center and sidebar areas
        for zone_name, zone_tuple in [
            ("center", MENU_ZONES["menu_center"]),
            ("left", MENU_ZONES["menu_left"]),
        ]:
            img = self._grab_zone(zone_tuple)
            img_np = np.array(img)
            gray = np.array(ImageOps.grayscale(img))

            # Upscale small images
            h_orig, w_orig = img_np.shape[:2]
            scale = 1
            if w_orig < 200 or h_orig < 50:
                scale = max(3, 200 // max(w_orig, 1))
                img_np = np.array(Image.fromarray(img_np).resize(
                    (w_orig * scale, h_orig * scale), Image.LANCZOS
                ))

            try:
                results = reader.readtext(img_np, detail=1, paragraph=False)
            except Exception:
                continue

            if not results:
                continue

            best_text = ""
            best_brightness = -1

            for (bbox, text, conf) in results:
                if conf < 0.4 or len(text.strip()) < 3:
                    continue

                # Get bounding box in original image coordinates
                pts = np.array(bbox, dtype=np.int32)
                y_min = max(0, pts[:, 1].min() // scale)
                y_max = min(gray.shape[0], pts[:, 1].max() // scale)
                x_min = max(0, pts[:, 0].min() // scale)
                x_max = min(gray.shape[1], pts[:, 0].max() // scale)

                if y_max <= y_min or x_max <= x_min:
                    continue

                region_brightness = float(np.mean(gray[y_min:y_max, x_min:x_max]))

                if region_brightness > best_brightness:
                    best_brightness = region_brightness
                    best_text = text.strip()

            if best_text and best_brightness > 60:
                print(f"  [selected] '{best_text}' (brightness={best_brightness:.0f})")
                return best_text

        return ""

    def read_full_screen(self) -> str:
        """Read entire screen with EasyOCR (comprehensive text read)."""
        reader = self._get_reader()
        full_img = self._grab_zone(FULL_ZONE)
        self._debug_save(full_img, "fullscreen.png")

        img_np = np.array(full_img)

        try:
            results = reader.readtext(img_np, detail=1, paragraph=False)
            texts = [text for (_, text, conf) in results if conf > 0.3 and len(text.strip()) > 0]
        except Exception:
            texts = []

        if texts:
            return ". ".join(texts)
        return "No text detected on screen"

    def is_in_menu(self) -> bool:
        """Detect menu vs gameplay using brightness analysis (no AI needed)."""
        center_img = self._grab_zone((0.25, 0.25, 0.50, 0.50))
        center_arr = np.array(ImageOps.grayscale(center_img))
        center_mean = float(np.mean(center_arr))
        center_very_dark = float(np.sum(center_arr < 30)) / max(center_arr.size, 1)

        left_img = self._grab_zone((0.02, 0.15, 0.15, 0.60))
        left_arr = np.array(ImageOps.grayscale(left_img))
        left_dark = float(np.sum(left_arr < 30)) / max(left_arr.size, 1)

        is_menu = center_mean < 45 and center_very_dark > 0.70 and left_dark > 0.60
        return is_menu

    def get_screen_brightness(self) -> float:
        """Get average brightness of center screen."""
        img = self._grab_zone((0.20, 0.20, 0.60, 0.60))
        return float(np.mean(np.array(ImageOps.grayscale(img))))
