"""Conservative inspection matching; image coordinates require explicit alignment."""

from __future__ import annotations

from typing import Any


def _bbox_iou(first: list[float] | None, second: list[float] | None) -> float:
    if not first or not second or len(first) != 4 or len(second) != 4:
        return 0.0
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    area_a = max(0.0, first[2] - first[0]) * max(0.0, first[3] - first[1])
    area_b = max(0.0, second[2] - second[0]) * max(0.0, second[3] - second[1])
    union = area_a + area_b - intersection
    return intersection / union if union else 0.0


def compare_damages(
    before: list[dict[str, Any]],
    after: list[dict[str, Any]],
    *,
    views_comparable: bool = False,
    images_aligned: bool = False,
    alignment_human_confirmed: bool = False,
) -> dict[str, Any]:
    """Classify possible matches. No output is evidence of user/driver liability."""
    allow_coordinates = views_comparable and images_aligned and alignment_human_confirmed
    used_after: set[int] = set()
    matches: list[dict[str, Any]] = []
    for old in before:
        old_category = old.get("corrected_class") or old.get("predicted_class")
        candidates: list[tuple[float, int, dict[str, Any]]] = []
        for index, new in enumerate(after):
            if index in used_after:
                continue
            new_category = new.get("corrected_class") or new.get("predicted_class")
            if old_category != new_category:
                continue
            old_part, new_part = old.get("component"), new.get("component")
            old_zone, new_zone = old.get("zone"), new.get("zone")
            if old_part and new_part and old_part == new_part:
                candidates.append((1.0, index, new))
            elif old_zone and new_zone and old_zone == new_zone:
                candidates.append((0.9, index, new))
            elif allow_coordinates:
                score = _bbox_iou(old.get("bbox_xyxy_pixels"), new.get("bbox_xyxy_pixels"))
                if score >= 0.25:
                    candidates.append((score, index, new))
        if not candidates:
            matches.append({
                "before_damage_id": old.get("id"), "after_damage_id": None,
                "status": "uncertain", "confidence": None, "human_review_required": True,
                "explanation": "Aucune correspondance fiable; un dommage non observé au retour n’est pas réputé réparé ou absent.",
            })
            continue
        score, index, new = max(candidates, key=lambda item: item[0])
        used_after.add(index)
        old_area, new_area = old.get("area_ratio"), new.get("area_ratio")
        aggravated = bool(allow_coordinates and old_area and new_area and new_area >= old_area * 1.5)
        status = "potentially_aggravated" if aggravated else "pre-existing"
        matches.append({
            "before_damage_id": old.get("id"), "after_damage_id": new.get("id"),
            "status": status, "confidence": round(score, 4), "human_review_required": True,
            "explanation": "Même catégorie et pièce/zone indiquée; aggravation visuelle potentielle." if aggravated else "Correspondance possible par pièce/zone; à valider par un expert.",
        })

    for index, new in enumerate(after):
        if index in used_after:
            continue
        can_call_potential = allow_coordinates and bool(new.get("bbox_xyxy_pixels"))
        matches.append({
            "before_damage_id": None, "after_damage_id": new.get("id"),
            "status": "potential_new" if can_call_potential else "uncertain",
            "confidence": None,
            "human_review_required": True,
            "explanation": (
                "Aucune correspondance géométrique trouvée dans des vues déclarées comparables et alignées; ce n’est pas une preuve de responsabilité."
                if can_call_potential else
                "Vue/alignement insuffisant pour distinguer un nouveau dommage d’un changement de prise de vue; expertise requise."
            ),
        })
    return {
        "matches": matches,
        "views_comparable": views_comparable,
        "images_aligned_and_human_confirmed": allow_coordinates,
        "human_review_required": True,
        "liability_statement": "Un dommage potentiel nouveau/aggravé ne constitue jamais une preuve automatique de responsabilité.",
    }
