"""Run one-image segmentation inference and export truthful artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import cv2
from PIL import Image

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def main() -> None:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("image", type=Path)
	parser.add_argument("--weights", type=Path, default=Path(__file__).resolve().parents[2] / "models/best.pt")
	parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[2] / "storage/annotated")
	parser.add_argument("--confidence", type=float, default=0.25)
	parser.add_argument("--iou", type=float, default=0.45)
	parser.add_argument("--imgsz", type=int, default=416)
	parser.add_argument("--device", default="cpu")
	args = parser.parse_args()
	if not args.image.is_file() or args.image.suffix.lower() not in IMAGE_EXTENSIONS:
		parser.error("Fichier image absent ou extension non prise en charge.")
	if not args.weights.is_file():
		parser.error(f"Poids IA absents : {args.weights.resolve()}. Aucune prédiction ne sera simulée.")
	if not 0 <= args.confidence <= 1 or not 0 <= args.iou <= 1:
		parser.error("Les seuils confidence et IoU doivent appartenir à [0, 1].")
	try:
		from ultralytics import YOLO
	except ImportError:
		parser.error("Ultralytics n’est pas installé.")

	with Image.open(args.image) as image:
		image.verify()
	model = YOLO(str(args.weights.resolve()))
	results = model.predict(
		source=str(args.image.resolve()), conf=args.confidence, iou=args.iou,
		imgsz=args.imgsz, device=args.device, verbose=False,
	)
	result = results[0]
	args.output.mkdir(parents=True, exist_ok=True)
	annotated_path = args.output / f"{args.image.stem}_annotated.jpg"
	if not cv2.imwrite(str(annotated_path), result.plot()):
		raise OSError(f"Écriture de l’image annotée impossible : {annotated_path}")

	boxes = result.boxes
	polygons = result.masks.xyn if result.masks is not None else []
	names: Any = result.names
	damages = []
	if boxes is not None:
		for index, box in enumerate(boxes):
			class_id = int(box.cls.item())
			polygon = polygons[index].tolist() if index < len(polygons) else None
			damages.append({
				"class_id": class_id,
				"class_name": names.get(class_id, str(class_id)) if isinstance(names, dict) else str(names[class_id]),
				"confidence": float(box.conf.item()),
				"bbox_xyxy_pixels": [float(value) for value in box.xyxy[0].tolist()],
				"mask_polygon_normalized": polygon,
			})
	payload = {
		"image": str(args.image.resolve()), "annotated_image": str(annotated_path.resolve()),
		"weights": str(args.weights.resolve()), "confidence_threshold": args.confidence,
		"iou_threshold": args.iou, "damage_count": len(damages), "damages": damages,
	}
	output_json = args.output / f"{args.image.stem}_predictions.json"
	output_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
	print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
	main()
