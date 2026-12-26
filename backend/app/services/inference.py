"""Lazy model loader and real YOLO inference; never synthesize predictions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2

from app.config import CONFIDENCE_THRESHOLD, IOU_THRESHOLD, MODEL_WEIGHTS
from app.services.severity import classify_severity, polygon_area_ratio


class ModelUnavailable(RuntimeError):
    pass


def load_model(weights_path: Path = MODEL_WEIGHTS) -> tuple[Any | None, str]:
    if not weights_path.is_file():
        return None, "weights_missing"
    try:
        from ultralytics import YOLO

        return YOLO(str(weights_path)), "ready"
    except Exception as exc:  # include broken torch/custom model environments in health state
        return None, f"model_unavailable: {type(exc).__name__}"


def infer_image(
    image_path: Path,
    annotated_path: Path,
    model: Any | None,
    confidence: float = CONFIDENCE_THRESHOLD,
    iou: float = IOU_THRESHOLD,
    device: str = "cpu",
) -> list[dict[str, Any]]:
    if model is None:
        raise ModelUnavailable("Poids d’inférence absents ou modèle IA indisponible.")
    result = model.predict(source=str(image_path), conf=confidence, iou=iou, device=device, verbose=False)[0]
    annotated_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(annotated_path), result.plot()):
        raise OSError("Impossible d’écrire l’image annotée.")

    boxes = result.boxes
    polygons = result.masks.xyn if result.masks is not None else []
    image_height, image_width = result.orig_shape
    damages: list[dict[str, Any]] = []
    if boxes is None:
        return damages
    for index, box in enumerate(boxes):
        class_id = int(box.cls.item())
        name = result.names.get(class_id, str(class_id)) if isinstance(result.names, dict) else result.names[class_id]
        polygon = polygons[index].tolist() if index < len(polygons) else None
        area_ratio = polygon_area_ratio(polygon)
        if area_ratio is None:
            x1, y1, x2, y2 = [float(value) for value in box.xyxy[0].tolist()]
            area_ratio = max(0.0, x2 - x1) * max(0.0, y2 - y1) / max(1, image_width * image_height)
        severity = classify_severity(name, area_ratio)
        damages.append({
            "predicted_class": str(name), "confidence": float(box.conf.item()),
            "bbox_xyxy_pixels": [float(value) for value in box.xyxy[0].tolist()],
            "mask_polygon_normalized": polygon, "area_ratio": area_ratio,
            "predicted_severity": severity["severity"], "severity_basis": severity["basis"],
            "human_review_required": severity["human_review_required"],
        })
    return damages
