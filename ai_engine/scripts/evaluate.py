"""Evaluate a trained segmentation model on the independent test split."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def f1(precision: float, recall: float) -> float:
	return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def metric_block(metrics: Any, task: str) -> dict[str, Any]:
	result = getattr(metrics, task, None)
	if result is None:
		return {}
	precision = float(getattr(result, "mp", 0.0))
	recall = float(getattr(result, "mr", 0.0))
	per_class_ap = getattr(result, "maps", [])
	return {
		"precision": precision,
		"recall": recall,
		"f1": f1(precision, recall),
		"map50": float(getattr(result, "map50", 0.0)),
		"map50_95": float(getattr(result, "map", 0.0)),
		"per_class_map50_95": [float(value) for value in per_class_ap],
	}


def main() -> None:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--weights", type=Path, required=True)
	parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[2] / "datasets/processed/car_damage_yolo_seg_ready/data.yaml")
	parser.add_argument("--imgsz", type=int, default=416)
	parser.add_argument("--batch", type=int, default=2)
	parser.add_argument("--device", default="cpu")
	parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[2] / "ai_engine/runs/evaluate")
	parser.add_argument("--name", default="autoinspect_test")
	args = parser.parse_args()
	weights, data = args.weights.resolve(), args.data.resolve()
	if not weights.is_file():
		parser.error(f"Poids absents : {weights}")
	if not data.is_file():
		parser.error(f"YAML dataset absent : {data}")
	try:
		from ultralytics import YOLO
	except ImportError:
		parser.error("Ultralytics n’est pas installé.")

	model = YOLO(str(weights))
	result = model.val(
		data=str(data), split="test", imgsz=args.imgsz, batch=args.batch,
		device=args.device, project=str(args.project), name=args.name,
		exist_ok=False, plots=True, save_json=True,
	)
	speed = {key: float(value) for key, value in getattr(result, "speed", {}).items()}
	names = getattr(model, "names", {})
	class_names = [names[index] for index in sorted(names)] if isinstance(names, dict) else list(names)
	save_dir = Path(result.save_dir)
	confusion_path = save_dir / "confusion_matrix.png"
	metrics = {
		"weights": str(weights), "data": str(data), "split": "test",
		"classes": class_names,
		"boxes": metric_block(result, "box"),
		"masks": metric_block(result, "seg"),
		"speed_ms_per_image": speed,
		"confusion_matrix_path": str(confusion_path) if confusion_path.is_file() else None,
		"curves_and_examples_directory": str(save_dir),
	}
	(save_dir / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
	print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
	main()
