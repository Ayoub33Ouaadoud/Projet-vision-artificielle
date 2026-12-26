"""Train YOLOv8-seg with explicit, lightweight local defaults."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
import sys

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dataset_utils import load_class_names, parse_label_file  # noqa: E402


def detect_annotation_task(data_path: Path, config: dict) -> str:
	names = load_class_names(data_path)
	dataset_root = Path(config.get("path", data_path.parent))
	if not dataset_root.is_absolute():
		dataset_root = data_path.parent / dataset_root
	train_images = Path(config.get("train", "images/train"))
	if not train_images.is_absolute():
		train_images = dataset_root / train_images
	train_labels = train_images.parent.parent / "labels" / train_images.name
	if not train_labels.is_dir():
		raise ValueError(f"Dossier d’annotations train absent : {train_labels}")
	formats: set[str] = set()
	issues: list[str] = []
	for label_path in train_labels.rglob("*.txt"):
		parsed = parse_label_file(label_path, names)
		formats.update(parsed.formats)
		if parsed.issues:
			issues.extend(f"{label_path}: {issue}" for issue in parsed.issues)
	if issues:
		raise ValueError(f"Annotations invalides ({len(issues)} erreurs) : " + " | ".join(issues[:5]))
	if formats == {"yolo_segmentation_polygon"}:
		return "segment"
	if formats == {"yolo_detection_bbox"}:
		return "detect"
	if len(formats) > 1:
		raise ValueError("Labels bbox et polygones mélangés : harmoniser les annotations avant apprentissage.")
	raise ValueError("Aucune annotation non vide ne permet de choisir automatiquement détection ou segmentation.")


def main() -> None:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--data", type=Path, default=PROJECT_ROOT / "datasets/processed/car_damage_yolo_seg_ready/data.yaml")
	parser.add_argument("--weights", help="Poids initiaux Ultralytics ou chemin local; sélection automatique selon la tâche")
	parser.add_argument("--task", choices=("auto", "detect", "segment"), default="auto")
	parser.add_argument("--epochs", type=int, default=20)
	parser.add_argument("--imgsz", type=int, default=416)
	parser.add_argument("--batch", type=int, default=2)
	parser.add_argument("--device", default="cpu", help="cpu ou index GPU, par ex. 0")
	parser.add_argument("--workers", type=int, default=0)
	parser.add_argument("--seed", type=int, default=42)
	parser.add_argument("--project", type=Path, default=PROJECT_ROOT / "ai_engine/runs/train")
	parser.add_argument("--name", default="autoinspect_yolov8n_seg")
	parser.add_argument("--weights-output", type=Path, default=PROJECT_ROOT / "models/best.pt")
	args = parser.parse_args()
	if args.epochs < 1 or args.imgsz < 32 or args.batch < 1 or args.workers < 0:
		parser.error("epochs, batch et imgsz doivent être positifs; workers doit être >= 0")
	data_path = args.data.resolve()
	if not data_path.is_file():
		parser.error(f"YAML dataset absent : {data_path}. Exécuter prepare_dataset.py et valider la représentativité des images.")
	with data_path.open("r", encoding="utf-8") as stream:
		config = yaml.safe_load(stream) or {}
	if not config.get("names"):
		parser.error("Le YAML doit déclarer au moins une classe dans names.")
	try:
		observed_task = detect_annotation_task(data_path, config)
	except ValueError as exc:
		parser.error(str(exc))
	task = observed_task if args.task == "auto" else args.task
	if task != observed_task:
		parser.error(f"La tâche demandée ({task}) ne correspond pas aux annotations observées ({observed_task}); aucune conversion artificielle n’est faite.")
	try:
		from ultralytics import YOLO
	except ImportError:
		parser.error("Ultralytics n’est pas installé. Installez les dépendances IA dans l’environnement choisi.")

	initial_weights = args.weights or ("yolov8n-seg.pt" if task == "segment" else "yolov8n.pt")
	parameters = {
		"data": str(data_path), "weights": initial_weights, "task": task, "epochs": args.epochs,
		"imgsz": args.imgsz, "batch": args.batch, "device": args.device,
		"workers": args.workers, "seed": args.seed, "weights_output": str(args.weights_output.resolve()),
	}
	model = YOLO(initial_weights)
	if getattr(model, "task", task) != task:
		parser.error(f"Les poids {initial_weights} sont de tâche {model.task}, mais les annotations demandent {task}.")
	results = model.train(
		data=str(data_path), epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
		device=args.device, workers=args.workers, seed=args.seed, deterministic=True,
		cache=False, pretrained=True, project=str(args.project), name=args.name,
		exist_ok=False, plots=True, save=True,
	)
	save_dir = Path(results.save_dir)
	(save_dir / "autoinspect_parameters.json").write_text(json.dumps(parameters, indent=2), encoding="utf-8")
	best = save_dir / "weights" / "best.pt"
	if not best.is_file():
		parser.error(f"L’entraînement s’est terminé sans best.pt : {best}")
	args.weights_output.parent.mkdir(parents=True, exist_ok=True)
	shutil.copy2(best, args.weights_output)
	print(f"Entraînement terminé. Poids optimaux : {best}")
	print(f"Poids copiés pour le backend : {args.weights_output.resolve()}")
	print(f"Courbes et métriques Ultralytics : {save_dir}")


if __name__ == "__main__":
	main()
