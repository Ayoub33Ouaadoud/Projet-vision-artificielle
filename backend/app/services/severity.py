"""Transparent visual severity heuristics; they never infer depth or hidden damage."""

from __future__ import annotations

from typing import Any


def polygon_area_ratio(points: list[list[float]] | list[tuple[float, float]] | None) -> float | None:
    if not points or len(points) < 3:
        return None
    area = 0.0
    for index, point in enumerate(points):
        next_point = points[(index + 1) % len(points)]
        area += float(point[0]) * float(next_point[1]) - float(next_point[0]) * float(point[1])
    return min(1.0, abs(area) / 2.0)


def classify_severity(category: str, area_ratio: float | None, expert_critical: bool = False) -> dict[str, Any]:
    """Return a severity and explicit evidence; confidence is deliberately separate."""
    if expert_critical:
        return {"severity": "critical", "basis": "validation critique explicite par un expert", "human_review_required": True}
    normalized = category.strip().lower()
    if area_ratio is None or not 0 <= area_ratio <= 1:
        return {"severity": "moderate", "basis": "surface indisponible; estimation prudente", "human_review_required": True}
    if normalized not in {"scratch", "dent", "crack_glass", "lamp_broken"}:
        return {"severity": "moderate", "basis": "catégorie inconnue; expertise nécessaire", "human_review_required": True}
    if normalized in {"crack_glass", "lamp_broken"} and area_ratio >= 0.08:
        severity = "important"
    elif area_ratio >= 0.04:
        severity = "important"
    elif area_ratio >= 0.01:
        severity = "moderate"
    else:
        severity = "light"
    return {
        "severity": severity,
        "basis": f"heuristique de surface image ({area_ratio:.4f}); aucune profondeur ni taille physique déduite",
        "human_review_required": True,
    }
