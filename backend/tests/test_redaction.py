from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageStat

from app.services.redaction import redact_sensitive_regions


def test_redaction_blurs_reviewer_marked_region_and_preserves_source(tmp_path: Path) -> None:
    source = tmp_path / "private.png"
    destination = tmp_path / "anonymized.jpg"
    image = Image.new("RGB", (128, 64), "white")
    draw = ImageDraw.Draw(image)
    for y in range(0, 32, 4):
        for x in range(0, 64, 4):
            if (x // 4 + y // 4) % 2:
                draw.rectangle((x, y, x + 3, y + 3), fill="black")
    exif = Image.Exif()
    exif[271] = "test camera metadata"
    image.save(source, exif=exif)
    original_bytes = source.read_bytes()
    before_variance = ImageStat.Stat(image.crop((0, 0, 64, 32))).stddev[0]

    redact_sensitive_regions(source, destination, [{"kind": "license_plate", "x": 0, "y": 0, "width": 0.5, "height": 0.5}])

    with Image.open(destination) as anonymized:
        after_variance = ImageStat.Stat(anonymized.crop((0, 0, 64, 32))).stddev[0]
        assert anonymized.getpixel((120, 60)) == (255, 255, 255)
        assert not anonymized.getexif()
    assert after_variance < before_variance
    assert source.read_bytes() == original_bytes
    assert destination.read_bytes() != original_bytes


def test_redaction_rejects_no_regions_and_out_of_bounds(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (32, 32), "white").save(source)
    with pytest.raises(ValueError, match="zone sensible"):
        redact_sensitive_regions(source, tmp_path / "none.jpg", [])
    with pytest.raises(ValueError, match="limites normalisées"):
        redact_sensitive_regions(source, tmp_path / "bad.jpg", [{"x": 0.8, "y": 0.8, "width": 0.3, "height": 0.3}])
