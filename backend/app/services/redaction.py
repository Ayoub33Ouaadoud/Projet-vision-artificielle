"""Reviewer-supplied privacy redaction; this module does not auto-detect faces or plates."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, UnidentifiedImageError


def redact_sensitive_regions(source: Path, destination: Path, regions: list[dict[str, Any]]) -> Path:
    """Blur user-reviewed normalized rectangles and write metadata-free JPEG.

    The caller must supply at least one rectangle for every visible face/plate that
    needs protection. This is a manual mask workflow, not an automatic detector.
    """
    if not regions:
        raise ValueError("Au moins une zone sensible vérifiée manuellement est requise avant transfert d’image.")
    try:
        with Image.open(source) as image:
            image.verify()
        with Image.open(source) as image:
            output = image.convert("RGB")
    except (OSError, UnidentifiedImageError) as exc:
        raise ValueError("Image source illisible pour anonymisation.") from exc

    width, height = output.size
    if width < 16 or height < 16:
        raise ValueError("Image trop petite pour anonymisation.")
    for region in regions:
        x, y = float(region["x"]), float(region["y"])
        box_width, box_height = float(region["width"]), float(region["height"])
        if not (0 <= x < 1 and 0 <= y < 1 and 0 < box_width <= 1 and 0 < box_height <= 1 and x + box_width <= 1 and y + box_height <= 1):
            raise ValueError("Rectangle de masquage hors des limites normalisées de l’image.")
        left, top = int(x * width), int(y * height)
        right, bottom = min(width, int((x + box_width) * width)), min(height, int((y + box_height) * height))
        if right <= left or bottom <= top:
            raise ValueError("Rectangle de masquage vide après projection sur l’image.")
        crop = output.crop((left, top, right, bottom))
        radius = max(12, min(crop.size) // 5)
        output.paste(crop.filter(ImageFilter.GaussianBlur(radius=radius)), (left, top, right, bottom))

    destination.parent.mkdir(parents=True, exist_ok=True)
    output.save(destination, format="JPEG", quality=90, optimize=True)
    return destination
