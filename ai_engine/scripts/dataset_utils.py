"""Shared parsing and validation helpers for YOLO detection/segmentation data."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


@dataclass
class LabelData:
    objects: list[dict[str, Any]]
    issues: list[str]
    formats: set[str]
    blank_lines: int = 0


def load_class_names(dataset_yaml: Path) -> list[str]:
    """Read the YOLO class list from a data YAML file."""
    with dataset_yaml.open("r", encoding="utf-8") as stream:
        config = yaml.safe_load(stream) or {}
    names = config.get("names")
    if isinstance(names, dict):
        indexed = {int(key): str(value) for key, value in names.items()}
        if not indexed or sorted(indexed) != list(range(len(indexed))):
            raise ValueError("Les identifiants de classes de data.yaml doivent commencer à 0 sans trou.")
        return [indexed[index] for index in range(len(indexed))]
    if isinstance(names, list) and names:
        return [str(value) for value in names]
    raise ValueError(f"Aucune liste de classes 'names' valide dans {dataset_yaml}.")


def parse_label_file(label_path: Path, class_names: list[str]) -> LabelData:
    """Parse YOLO detection rows (5 tokens) or segmentation polygons."""
    objects: list[dict[str, Any]] = []
    issues: list[str] = []
    formats: set[str] = set()
    blank_lines = 0

    try:
        lines = label_path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError) as exc:
        return LabelData([], [f"lecture impossible: {exc}"], set())

    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line:
            blank_lines += 1
            continue

        tokens = line.split()
        try:
            class_value = float(tokens[0])
            if not class_value.is_integer():
                raise ValueError("l’identifiant de classe n’est pas entier")
            class_id = int(class_value)
        except (ValueError, IndexError):
            issues.append(f"ligne {line_number}: identifiant de classe invalide")
            continue

        if class_id < 0 or class_id >= len(class_names):
            issues.append(f"ligne {line_number}: classe {class_id} hors plage 0..{len(class_names) - 1}")
            continue

        try:
            values = [float(value) for value in tokens[1:]]
        except ValueError:
            issues.append(f"ligne {line_number}: coordonnée non numérique")
            continue

        if not all(value == value and abs(value) != float("inf") for value in values):
            issues.append(f"ligne {line_number}: coordonnée non finie")
            continue

        if len(tokens) == 5:
            row_format = "yolo_detection_bbox"
            if len(values) != 4:
                issues.append(f"ligne {line_number}: bbox YOLO attend 4 coordonnées")
                continue
            if not all(0.0 <= value <= 1.0 for value in values):
                issues.append(f"ligne {line_number}: coordonnées de bbox hors de [0, 1]")
                continue
            cx, cy, width, height = values
            if width <= 0 or height <= 0 or cx - width / 2 < 0 or cy - height / 2 < 0 or cx + width / 2 > 1 or cy + height / 2 > 1:
                issues.append(f"ligne {line_number}: bbox de taille invalide ou débordant de l’image")
                continue
            obj = {"class_id": class_id, "class_name": class_names[class_id], "format": row_format, "coordinates": values}
        elif len(tokens) >= 7 and len(values) % 2 == 0:
            row_format = "yolo_segmentation_polygon"
            points = list(zip(values[0::2], values[1::2]))
            if len(points) < 3:
                issues.append(f"ligne {line_number}: polygone avec moins de 3 sommets")
                continue
            if not all(0.0 <= coordinate <= 1.0 for coordinate in values):
                issues.append(f"ligne {line_number}: coordonnées du polygone hors de [0, 1]")
                continue
            if len(set(points)) < 3:
                issues.append(f"ligne {line_number}: polygone avec moins de 3 sommets distincts")
                continue
            obj = {"class_id": class_id, "class_name": class_names[class_id], "format": row_format, "coordinates": values, "points": points}
        else:
            issues.append(f"ligne {line_number}: structure inconnue ({len(tokens)} champs)")
            continue

        formats.add(row_format)
        objects.append(obj)

    return LabelData(objects, issues, formats, blank_lines)