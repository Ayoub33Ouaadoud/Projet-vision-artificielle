"""Helpers for safe handling and summaries of instance mask predictions."""

from __future__ import annotations

from collections import Counter
from typing import Any


def validate_normalized_polygon(points: list[list[float]] | None) -> list[list[float]] | None:
    if points is None or len(points) < 3:
        return None
    normalized = [[float(point[0]), float(point[1])] for point in points]
    if any(not 0 <= coordinate <= 1 for point in normalized for coordinate in point):
        raise ValueError("Polygone de masque hors de l’image.")
    if len({tuple(point) for point in normalized}) < 3:
        raise ValueError("Polygone de masque invalide : moins de trois sommets distincts.")
    return normalized


def summarize_damages(damages: list[dict[str, Any]]) -> dict[str, Any]:
    categories = Counter(item.get("corrected_class") or item.get("predicted_class", "unknown") for item in damages)
    severities = Counter(item.get("corrected_severity") or item.get("predicted_severity", "unknown") for item in damages)
    return {"damage_count": len(damages), "by_category": dict(categories), "by_severity": dict(severities)}
