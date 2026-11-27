from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageOps
import pytesseract

logger = logging.getLogger("radar_afp.ocr")


class LocalOCREngine:
    """Local OCR wrapper around Tesseract (pytesseract) with image preprocessing."""

    def __init__(self, lang: str = "spa+eng", tesseract_cmd: Optional[str] = None) -> None:
        self.lang = lang
        self.tesseract_cmd = tesseract_cmd or shutil.which("tesseract")
        if self.tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = self.tesseract_cmd

    @property
    def is_available(self) -> bool:
        return bool(self.tesseract_cmd)

    def _preprocess(self, image_path: Path) -> Image.Image:
        img = Image.open(image_path)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        gray = ImageOps.grayscale(img)
        contrasted = ImageOps.autocontrast(gray)
        # Upscale small banners/modals so Tesseract reads smaller fonts more reliably
        if contrasted.width < 1000:
            scale = 2
            contrasted = contrasted.resize(
                (contrasted.width * scale, contrasted.height * scale),
                Image.Resampling.LANCZOS,
            )
        return contrasted

    def extract_text(self, image_path: Path | str) -> Tuple[str, Optional[str]]:
        """Return (extracted_text, engine_used_or_error_note)."""
        path = Path(image_path)
        if not path.exists():
            logger.warning("Archivo de imagen no encontrado para OCR: %s", path)
            return "", "image_not_found"

        if not self.is_available:
            logger.warning(
                "Binario local 'tesseract' no encontrado en PATH. "
                "OCR omitido para %s (instalar con: brew install tesseract tesseract-lang).",
                path.name,
            )
            return "", "tesseract_not_installed"

        try:
            processed = self._preprocess(path)
            try:
                text = pytesseract.image_to_string(processed, lang=self.lang)
            except pytesseract.TesseractError:
                # Fallback to English/default traineddata if Spanish pack is not installed
                text = pytesseract.image_to_string(processed, lang="eng")
            cleaned = " ".join(text.split())
            return cleaned, "tesseract"
        except Exception as exc:  # pragma: no cover - defensive guard
            logger.exception("Error aplicando OCR en %s: %s", path, exc)
            return "", f"ocr_error:{type(exc).__name__}"
