"""Local AI vision model (Florence-2) for Rocket League screen reading.

Florence-2-base (230M params) runs fully on CPU. No cloud, no API key.
Handles: OCR (boost/score), object detection (ball), and region understanding.
Model downloads ~460MB on first run, cached after that.
"""

import re
import torch
from PIL import Image
from transformers import AutoProcessor, AutoModelForCausalLM


class VisionAI:
    """Wraps Florence-2 for game screen understanding."""

    def __init__(self):
        self._model = None
        self._processor = None
        self._loaded = False

    def load(self):
        """Load the model. Call once at startup."""
        if self._loaded:
            return
        print("Loading Florence-2 vision AI model (~460MB download on first run)...")
        self._processor = AutoProcessor.from_pretrained(
            "microsoft/Florence-2-base", trust_remote_code=True
        )
        self._model = AutoModelForCausalLM.from_pretrained(
            "microsoft/Florence-2-base",
            trust_remote_code=True,
            torch_dtype=torch.float32,
        )
        self._model.eval()
        self._loaded = True
        print("Florence-2 vision AI model loaded!")

    def _run(self, task: str, img: Image.Image, max_tokens: int = 100) -> str:
        """Run a Florence-2 task on an image."""
        if not self._loaded:
            self.load()

        inputs = self._processor(text=task, images=img, return_tensors="pt")
        with torch.no_grad():
            gen = self._model.generate(**inputs, max_new_tokens=max_tokens)
        result = self._processor.batch_decode(gen, skip_special_tokens=False)[0]

        # Parse result between <s> tags
        match = re.search(r"<s>(.*?)</s>", result)
        return match.group(1).strip() if match else ""

    def read_text(self, img: Image.Image) -> str:
        """OCR — read all text in an image."""
        return self._run("<OCR>", img)

    def read_text_with_regions(self, img: Image.Image) -> list:
        """OCR with bounding boxes. Returns list of (text, x1, y1, x2, y2) normalized 0-999."""
        raw = self._run("<OCR_WITH_REGION>", img, max_tokens=200)
        results = []
        # Parse format: text<loc_x1><loc_y1><loc_x2><loc_y2>
        pattern = r"([^<]+)<loc_(\d+)><loc_(\d+)><loc_(\d+)><loc_(\d+)>"
        for m in re.finditer(pattern, raw):
            text = m.group(1).strip()
            x1, y1, x2, y2 = int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
            # Clean any leftover loc tags from the text
            text = re.sub(r"</?loc_?\d*>?", "", text).strip()
            text = re.sub(r"loc_\d+>", "", text).strip()
            if text and len(text) > 1:
                results.append((text, x1, y1, x2, y2))
        return results

    def find_object(self, img: Image.Image, description: str) -> list:
        """Find objects matching a description. Returns list of (x1, y1, x2, y2) normalized 0-999."""
        raw = self._run(f"<CAPTION_TO_PHRASE_GROUNDING> {description}", img, max_tokens=100)
        results = []
        pattern = r"<loc_(\d+)><loc_(\d+)><loc_(\d+)><loc_(\d+)>"
        for m in re.finditer(pattern, raw):
            x1, y1, x2, y2 = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
            results.append((x1, y1, x2, y2))
        return results

    def detect_objects(self, img: Image.Image) -> list:
        """General object detection. Returns list of (label, x1, y1, x2, y2) normalized 0-999."""
        raw = self._run("<OD>", img, max_tokens=200)
        results = []
        pattern = r"([^<]+)<loc_(\d+)><loc_(\d+)><loc_(\d+)><loc_(\d+)>"
        for m in re.finditer(pattern, raw):
            label = m.group(1).strip()
            x1, y1, x2, y2 = int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
            if label:
                results.append((label, x1, y1, x2, y2))
        return results

    def caption(self, img: Image.Image) -> str:
        """Get a brief caption of the image."""
        return self._run("<CAPTION>", img, max_tokens=50)
