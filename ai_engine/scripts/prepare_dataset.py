"""Validate and reproducibly split a YOLO dataset into train/val/test copies."""

from __future__ import annotations

import argparse
import csv
import random
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

import yaml
from PIL import Image, UnidentifiedImageError

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))

from dataset_utils import IMAGE_EXTENSIONS, load_class_names, parse_label_file  # noqa: E402


def allocate_groups(groups: dict[str, list[str]], targets: dict[str, int], seed: int) -> dict[str, str]:
    """Assign complete groups to partitions, keeping image counts near targets."""
    if len(groups) < 3:
        raise ValueError("Il faut au moins trois groupes indépendants pour créer train, val et test.")
    rng = random.Random(seed)
    items = list(groups.items())
    rng.shuffle(items)
    items.sort(key=lambda item: len(item[1]), reverse=True)
    assigned: dict[str, str] = {}
    totals = {name: 0 for name in targets}
    for group_id, paths in items:
        available = [name for name, target in targets.items() if totals[name] < target]
        if not available:
            available = list(targets)
        partition = max(available, key=lambda name: (targets[name] - totals[name], -list(targets).index(name)))
        assigned[group_id] = partition
        totals[partition] += len(paths)
    return assigned


def prepare(
    dataset_root: Path,
    output_root: Path,
    seed: int = 42,
    train_ratio: float = 0.7,
    val_ratio: float = 0.2,
    group_regex: str | None = None,
) -> dict[str, int]:
    dataset_root = dataset_root.resolve()
    output_root = output_root.resolve()
    if output_root == dataset_root or dataset_root in output_root.parents:
        raise ValueError("La sortie doit être distincte du dataset source et ne pas être placée dedans.")
    if output_root.exists() and any(output_root.iterdir()):
        raise FileExistsError(f"Le dossier de sortie n’est pas vide : {output_root}. Choisir une autre sortie.")
    images_root, labels_root = dataset_root / "images", dataset_root / "labels"
    data_yaml = dataset_root / "data.yaml"
    if not images_root.is_dir() or not labels_root.is_dir() or not data_yaml.is_file():
        raise FileNotFoundError("Le dataset doit contenir images/, labels/ et data.yaml.")
    class_names = load_class_names(data_yaml)
    images = sorted(path for path in images_root.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS)
    label_by_key = {path.relative_to(labels_root).with_suffix("").as_posix(): path for path in labels_root.rglob("*.txt")}
    image_by_key = {path.relative_to(images_root).with_suffix("").as_posix(): path for path in images}
    missing = sorted(set(image_by_key) - set(label_by_key))
    orphan = sorted(set(label_by_key) - set(image_by_key))
    if missing or orphan:
        raise ValueError(f"Paires image/label incohérentes. Labels absents={missing[:10]}, labels orphelins={orphan[:10]}")
    if not images:
        raise ValueError("Aucune image prise en charge n’a été trouvée.")

    valid_records: dict[str, tuple[Path, Path, str]] = {}
    errors: list[str] = []
    group_pattern = re.compile(group_regex) if group_regex else None
    groups: dict[str, list[str]] = defaultdict(list)
    for key, image_path in image_by_key.items():
        label_path = label_by_key[key]
        parsed = parse_label_file(label_path, class_names)
        if parsed.issues:
            errors.append(f"{label_path}: {'; '.join(parsed.issues)}")
        try:
            with Image.open(image_path) as image:
                image.verify()
        except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
            errors.append(f"{image_path}: image illisible ({exc})")
        if group_pattern:
            match = group_pattern.search(key)
            if not match:
                errors.append(f"{image_path}: aucun groupe trouvé avec --group-regex")
                group_id = key
            else:
                group_id = match.group(0)
        else:
            group_id = key
        valid_records[key] = (image_path, label_path, group_id)
        groups[group_id].append(key)
    if errors:
        details = "\n".join(f"- {error}" for error in errors[:30])
        raise ValueError(f"Le dataset contient {len(errors)} erreur(s); aucune copie créée.\n{details}")

    if not (0 < train_ratio < 1 and 0 < val_ratio < 1 and train_ratio + val_ratio < 1):
        raise ValueError("Les ratios doivent être positifs et train + val doit être inférieur à 1.")
    total = len(valid_records)
    train_target = round(total * train_ratio)
    val_target = round(total * val_ratio)
    targets = {"train": train_target, "val": val_target, "test": total - train_target - val_target}
    group_assignments = allocate_groups(groups, targets, seed)
    output_counts = {name: 0 for name in targets}
    manifest_path = output_root / "split_manifest.csv"
    manifest_rows: list[dict[str, str]] = []

    for key, (image_path, label_path, group_id) in valid_records.items():
        partition = group_assignments[group_id]
        image_relative = image_path.relative_to(images_root)
        label_relative = label_path.relative_to(labels_root)
        destination_image = output_root / "images" / partition / image_relative
        destination_label = output_root / "labels" / partition / label_relative
        destination_image.parent.mkdir(parents=True, exist_ok=True)
        destination_label.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(image_path, destination_image)
        shutil.copy2(label_path, destination_label)
        output_counts[partition] += 1
        manifest_rows.append({"source_image": image_path.relative_to(dataset_root).as_posix(), "partition": partition, "group_id": group_id})

    output_root.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=["source_image", "partition", "group_id"])
        writer.writeheader()
        writer.writerows(manifest_rows)
    yaml_content = {
        "path": output_root.as_posix(),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": class_names,
    }
    with (output_root / "data.yaml").open("w", encoding="utf-8") as stream:
        yaml.safe_dump(yaml_content, stream, allow_unicode=True, sort_keys=False)
    return output_counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-root", type=Path, default=PROJECT_ROOT / "datasets" / "raw" / "car_damage_yolo_seg_ready")
    parser.add_argument("--output-root", type=Path, default=PROJECT_ROOT / "datasets" / "processed" / "car_damage_yolo_seg_ready")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-ratio", type=float, default=0.7)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--group-regex", help="Expression régulière qui extrait un identifiant de véhicule/session du chemin relatif image.")
    args = parser.parse_args()
    counts = prepare(args.dataset_root, args.output_root, args.seed, args.train_ratio, args.val_ratio, args.group_regex)
    print(f"Dataset préparé (copies, source inchangée) : {args.output_root.resolve()}")
    print(f"Répartition : {counts}")
    print("Note : sans identifiant de véhicule/session fourni, les images sont traitées comme groupes individuels.")


if __name__ == "__main__":
    main()