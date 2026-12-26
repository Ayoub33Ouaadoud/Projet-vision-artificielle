"""Audit images and YOLO labels without modifying the source dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, UnidentifiedImageError
import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))

from dataset_utils import IMAGE_EXTENSIONS, load_class_names, parse_label_file  # noqa: E402


PALETTE = [(255, 70, 70), (50, 210, 120), (70, 150, 255), (255, 190, 40), (200, 90, 230), (30, 210, 220)]


def display_path(path: Path) -> str:
	"""Prefer portable workspace-relative paths in generated reports."""
	try:
		return path.resolve().relative_to(PROJECT_ROOT).as_posix()
	except ValueError:
		return str(path.resolve())


def sha256(path: Path) -> str:
	digest = hashlib.sha256()
	with path.open("rb") as stream:
		for chunk in iter(lambda: stream.read(1024 * 1024), b""):
			digest.update(chunk)
	return digest.hexdigest()


def find_counterparts(root: Path, images: list[Path], labels: list[Path]) -> tuple[dict[str, Path], dict[str, Path]]:
	images_root = root / "images"
	labels_root = root / "labels"
	image_index = {image.relative_to(images_root).with_suffix("").as_posix(): image for image in images}
	label_index = {label.relative_to(labels_root).with_suffix("").as_posix(): label for label in labels}
	return image_index, label_index


def check_image(path: Path) -> tuple[bool, tuple[int, int] | None, str | None]:
	try:
		with Image.open(path) as image:
			image.verify()
		with Image.open(path) as image:
			return True, image.size, None
	except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
		return False, None, str(exc)


def render_annotation(image_path: Path, label_path: Path, class_names: list[str], output_path: Path) -> None:
	with Image.open(image_path) as source:
		base = source.convert("RGBA")
	width, height = base.size
	overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
	draw = ImageDraw.Draw(overlay, "RGBA")
	parsed = parse_label_file(label_path, class_names)
	for obj in parsed.objects:
		color = PALETTE[obj["class_id"] % len(PALETTE)]
		if obj["format"] == "yolo_segmentation_polygon":
			points = [(round(x * width), round(y * height)) for x, y in obj["points"]]
			draw.polygon(points, fill=(*color, 75), outline=(*color, 255), width=max(2, width // 400))
			anchor = points[0]
		else:
			cx, cy, box_width, box_height = obj["coordinates"]
			left = round((cx - box_width / 2) * width)
			top = round((cy - box_height / 2) * height)
			right = round((cx + box_width / 2) * width)
			bottom = round((cy + box_height / 2) * height)
			draw.rectangle((left, top, right, bottom), outline=(*color, 255), width=max(2, width // 400))
			anchor = (left, top)
		label = obj["class_name"]
		text_box = draw.textbbox(anchor, label)
		draw.rectangle(text_box, fill=(*color, 225))
		draw.text(anchor, label, fill=(15, 15, 15, 255))
	result = Image.alpha_composite(base, overlay).convert("RGB")
	output_path.parent.mkdir(parents=True, exist_ok=True)
	result.save(output_path, quality=92)


def audit(dataset_root: Path, report_dir: Path, visual_dir: Path, max_visuals: int) -> dict[str, Any]:
	dataset_root = dataset_root.resolve()
	yaml_path = dataset_root / "data.yaml"
	images_root = dataset_root / "images"
	labels_root = dataset_root / "labels"
	if not yaml_path.is_file() or not images_root.is_dir() or not labels_root.is_dir():
		raise FileNotFoundError("Le dataset doit contenir data.yaml, images/ et labels/.")

	class_names = load_class_names(yaml_path)
	with yaml_path.open("r", encoding="utf-8") as stream:
		source_yaml = yaml.safe_load(stream) or {}
	declared_dataset_path = source_yaml.get("path")
	images = sorted(path for path in images_root.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS)
	labels = sorted(labels_root.rglob("*.txt"))
	image_index, label_index = find_counterparts(dataset_root, images, labels)

	image_errors: list[dict[str, str]] = []
	image_dimensions: Counter[str] = Counter()
	image_hashes: dict[str, list[str]] = defaultdict(list)
	valid_images: set[str] = set()
	for key, path in image_index.items():
		ok, dimensions, error = check_image(path)
		if not ok:
			image_errors.append({"file": path.relative_to(dataset_root).as_posix(), "error": error or "image illisible"})
			continue
		valid_images.add(key)
		image_dimensions[f"{dimensions[0]}x{dimensions[1]}"] += 1
		image_hashes[sha256(path)].append(path.relative_to(dataset_root).as_posix())

	missing_labels = sorted(set(image_index) - set(label_index))
	orphan_labels = sorted(set(label_index) - set(image_index))
	class_counts: Counter[str] = Counter()
	objects_per_image: Counter[int] = Counter()
	label_formats: Counter[str] = Counter()
	token_counts: Counter[int] = Counter()
	invalid_labels: list[dict[str, Any]] = []
	empty_labels: list[str] = []
	blank_label_lines = 0
	sample_records: list[dict[str, Any]] = []

	for key, label_path in label_index.items():
		parsed = parse_label_file(label_path, class_names)
		blank_label_lines += parsed.blank_lines
		for row in label_path.read_text(encoding="utf-8-sig").splitlines():
			if row.strip():
				token_counts[len(row.split())] += 1
		for kind in parsed.formats:
			label_formats[kind] += sum(obj["format"] == kind for obj in parsed.objects)
		if not parsed.objects and not parsed.issues:
			empty_labels.append(label_path.relative_to(dataset_root).as_posix())
		if parsed.issues:
			invalid_labels.append({"file": label_path.relative_to(dataset_root).as_posix(), "issues": parsed.issues})
		objects_per_image[len(parsed.objects)] += 1
		for obj in parsed.objects:
			class_counts[obj["class_name"]] += 1
		if key in image_index and key in valid_images and not parsed.issues:
			sample_records.append({"key": key, "image": image_index[key], "label": label_path, "objects": parsed.objects})

	exact_duplicates = [paths for paths in image_hashes.values() if len(paths) > 1]
	multi_object_images = sum(count for number, count in objects_per_image.items() if number > 1)
	formats_seen = sorted(label_formats)
	if formats_seen == ["yolo_segmentation_polygon"]:
		annotation_type = "YOLO segmentation par polygones"
	elif formats_seen == ["yolo_detection_bbox"]:
		annotation_type = "YOLO detection par bounding boxes"
	elif formats_seen:
		annotation_type = "Format mixte (bbox et/ou polygones)"
	else:
		annotation_type = "Indéterminé (aucune annotation exploitable)"

	visual_dir.mkdir(parents=True, exist_ok=True)
	selection: list[dict[str, Any]] = []
	selected_keys: set[str] = set()
	for class_name in class_names:
		for record in sample_records:
			if record["key"] not in selected_keys and any(obj["class_name"] == class_name for obj in record["objects"]):
				selection.append(record)
				selected_keys.add(record["key"])
				break
	for record in sample_records:
		if len(record["objects"]) > 1 and record["key"] not in selected_keys:
			selection.append(record)
			selected_keys.add(record["key"])
			if len(selection) >= max_visuals:
				break
	for record in selection[:max_visuals]:
		safe_name = record["key"].replace("/", "__")
		render_annotation(record["image"], record["label"], class_names, visual_dir / f"{safe_name}_annotated.jpg")

	source_splits = Counter(path.relative_to(images_root).parts[0] if len(path.relative_to(images_root).parts) > 1 else "(racine)" for path in images)
	class_table = "\n".join(f"| {index} | {name} | {class_counts[name]} |" for index, name in enumerate(class_names))
	invalid_lines = [f"- `{entry['file']}` : " + "; ".join(entry["issues"]) for entry in invalid_labels]
	duplicate_lines = ["- " + ", ".join(f"`{path}`" for path in group) for group in exact_duplicates]
	report = f"""# Rapport d’audit du dataset AutoInspect AI

> Généré automatiquement. Les données sous `datasets/raw/` n’ont pas été modifiées.

## Résumé

- Racine auditée : `{display_path(dataset_root)}`
- Chemin `path` déclaré dans le YAML source : `{declared_dataset_path or 'non renseigné'}` (le YAML préparé remplace ce chemin par le dossier local de sortie)
- Images trouvées : **{len(images)}** ({len(valid_images)} lisibles, {len(image_errors)} corrompues/illisibles)
- Annotations texte : **{len(labels)}**
- Images sans label correspondant : **{len(missing_labels)}**
- Labels sans image correspondante : **{len(orphan_labels)}**
- Type d’annotation observé : **{annotation_type}**
- Objets annotés : **{sum(class_counts.values())}**
- Images avec plusieurs objets : **{multi_object_images}**
- Images avec label vide : **{len(empty_labels)}**
- Répartition de dossiers source : {dict(source_splits)}

## Images

- Extensions : {dict(Counter(path.suffix.lower() for path in images))}
- Dimensions : {dict(image_dimensions)}
- Images corrompues : {image_errors if image_errors else 'aucune détectée'}
- Doublons binaires SHA-256 : {exact_duplicates if exact_duplicates else 'aucun détecté'}

Le contrôle de doublons porte sur les fichiers strictement identiques. Il ne détecte pas les images visuellement similaires ré-encodées.

## Format et classes

Les lignes non vides contiennent **{sorted(token_counts)} champs** (identifiant de classe suivi de coordonnées normalisées). Le comptage des champs est {dict(token_counts)}. Des lignes avec 5 champs correspondent à `classe cx cy largeur hauteur` ; des lignes plus longues avec un nombre pair de coordonnées après la classe correspondent à des sommets de polygone.

| ID | Classe déclarée dans data.yaml | Instances valides |
|---:|---|---:|
{class_table}

Formats parsés : {dict(label_formats)}. Les champs de coordonnées ont été testés comme finis et dans `[0, 1]`; les bbox sont aussi vérifiées pour taille positive et limites image, les polygones pour au moins trois sommets distincts.

## Anomalies et correspondances

- Labels manquants : {missing_labels if missing_labels else 'aucun'}
- Labels orphelins : {orphan_labels if orphan_labels else 'aucun'}
- Lignes vides dans les fichiers label : {blank_label_lines}
- Fichiers label vides (images négatives possibles) : {empty_labels if empty_labels else 'aucun'}
- Annotations invalides : {invalid_lines if invalid_lines else 'aucune'}

## Visualisations

Les exemples rendus sont enregistrés dans `{display_path(visual_dir)}`. Ils superposent les polygones présents dans les annotations ; les rectangles n’apparaissent que si des bbox sont réellement présentes.

## Décision technique

""" + (
		"Les polygones fournissent une supervision de segmentation d’instances ; YOLOv8-seg peut être entraîné après validation de la provenance et de la qualité sémantique des labels."
		if annotation_type == "YOLO segmentation par polygones"
		else "La supervision observée ne justifie pas un entraînement de segmentation précis ; employer un détecteur bbox ou annoter manuellement les contours avant d’entraîner un modèle de segmentation."
	) + "\n\n" + (
		"Le mapping source conserve les quatre classes telles que déclarées. `crack_glass` et `lamp_broken` ne sont pas renommées en classes métier différentes sans preuve dans le dataset."
		if len(class_names) == 4
		else "Le mapping des classes est conservé tel que déclaré, sans ajout de catégories absentes."
	) + "\n\nLes noms observés n’identifient pas de groupe véhicule/session fiable. Un split aléatoire reproductible ne peut donc pas garantir l’absence de fuite entre véhicules ; fournir une métadonnée de groupe si elle existe.\n"

	report_dir.mkdir(parents=True, exist_ok=True)
	report_path = report_dir / "dataset_audit.md"
	report_path.write_text(report, encoding="utf-8")
	details = {
		"dataset_root": display_path(dataset_root), "declared_dataset_path": declared_dataset_path,
		"class_names": class_names, "annotation_type": annotation_type,
		"images": len(images), "valid_images": len(valid_images), "labels": len(labels),
		"missing_labels": missing_labels, "orphan_labels": orphan_labels, "image_errors": image_errors,
		"invalid_labels": invalid_labels, "empty_labels": empty_labels, "class_counts": dict(class_counts),
		"objects_per_image": dict(objects_per_image), "image_dimensions": dict(image_dimensions),
		"source_splits": dict(source_splits), "exact_duplicates": exact_duplicates,
		"token_counts": dict(token_counts), "label_formats": dict(label_formats),
	}
	(report_dir / "dataset_audit.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
	return details


def main() -> None:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--dataset-root", type=Path, default=PROJECT_ROOT / "datasets" / "raw" / "car_damage_yolo_seg_ready")
	parser.add_argument("--report-dir", type=Path, default=PROJECT_ROOT / "docs")
	parser.add_argument("--visual-dir", type=Path, default=PROJECT_ROOT / "datasets" / "processed" / "audit" / "visualizations")
	parser.add_argument("--max-visuals", type=int, default=12)
	args = parser.parse_args()
	if args.max_visuals < 1:
		parser.error("--max-visuals doit être supérieur ou égal à 1")
	details = audit(args.dataset_root, args.report_dir, args.visual_dir, args.max_visuals)
	print(json.dumps({key: details[key] for key in ("annotation_type", "images", "valid_images", "labels", "class_counts", "invalid_labels", "missing_labels", "orphan_labels")}, ensure_ascii=False, indent=2))
	print(f"Rapport Markdown : {(args.report_dir / 'dataset_audit.md').resolve()}")


if __name__ == "__main__":
	main()
