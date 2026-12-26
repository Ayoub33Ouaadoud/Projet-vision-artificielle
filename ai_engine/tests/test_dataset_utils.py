from pathlib import Path
import sys
import csv

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from dataset_utils import load_class_names, parse_label_file
from prepare_dataset import prepare
from train import detect_annotation_task


def test_loads_classes_from_yolo_mapping(tmp_path: Path) -> None:
    data_yaml = tmp_path / "data.yaml"
    data_yaml.write_text("names:\n  0: scratch\n  1: dent\n", encoding="utf-8")
    assert load_class_names(data_yaml) == ["scratch", "dent"]


def test_recognizes_normalized_segmentation_polygon(tmp_path: Path) -> None:
    label = tmp_path / "polygon.txt"
    label.write_text("0 0.1 0.1 0.8 0.1 0.8 0.8 0.1 0.8\n", encoding="utf-8")
    result = parse_label_file(label, ["scratch"])
    assert result.issues == []
    assert result.objects[0]["format"] == "yolo_segmentation_polygon"
    assert len(result.objects[0]["points"]) == 4


def test_recognizes_yolo_detection_bbox_without_claiming_segmentation(tmp_path: Path) -> None:
    label = tmp_path / "bbox.txt"
    label.write_text("0 0.5 0.5 0.2 0.4\n", encoding="utf-8")
    result = parse_label_file(label, ["scratch"])
    assert result.issues == []
    assert result.objects[0]["format"] == "yolo_detection_bbox"


def test_rejects_out_of_range_polygon_coordinates(tmp_path: Path) -> None:
    label = tmp_path / "invalid.txt"
    label.write_text("0 0.1 0.1 0.8 0.1 1.2 0.8\n", encoding="utf-8")
    result = parse_label_file(label, ["scratch"])
    assert result.objects == []
    assert "hors de [0, 1]" in result.issues[0]


def test_empty_label_file_is_an_empty_annotation_not_a_parse_error(tmp_path: Path) -> None:
    label = tmp_path / "empty.txt"
    label.write_text("", encoding="utf-8")
    result = parse_label_file(label, ["scratch"])
    assert result.objects == []
    assert result.issues == []


def test_prepare_splits_groups_and_preserves_the_source(tmp_path: Path) -> None:
    source = tmp_path / "source"
    output = tmp_path / "prepared"
    (source / "images" / "train").mkdir(parents=True)
    (source / "labels" / "train").mkdir(parents=True)
    (source / "data.yaml").write_text("names:\n  0: scratch\n", encoding="utf-8")
    source_bytes: dict[str, bytes] = {}
    for index in range(10):
        filename = f"group{index:02d}_frame.jpg"
        image_path = source / "images" / "train" / filename
        Image.new("RGB", (8, 8), color=(index, index, index)).save(image_path)
        label_path = source / "labels" / "train" / f"{Path(filename).stem}.txt"
        label_path.write_text("0 0.2 0.2 0.8 0.2 0.8 0.8\n", encoding="utf-8")
        source_bytes[filename] = image_path.read_bytes()

    counts = prepare(source, output, seed=31, group_regex=r"group\d+")
    assert counts == {"train": 7, "val": 2, "test": 1}
    assert all((output / "images" / split).is_dir() for split in ("train", "val", "test"))
    with (output / "split_manifest.csv").open(encoding="utf-8-sig", newline="") as stream:
        manifest = list(csv.DictReader(stream))
    assert len({row["group_id"] for row in manifest}) == len(manifest)
    assert all((source / "images" / "train" / name).read_bytes() == content for name, content in source_bytes.items())


def test_training_task_is_selected_from_actual_annotation_format(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    labels = root / "labels" / "train"
    labels.mkdir(parents=True)
    data_yaml = root / "data.yaml"
    config = {"path": str(root), "train": "images/train", "names": ["scratch"]}
    data_yaml.write_text(f"path: {root.as_posix()}\ntrain: images/train\nnames:\n  0: scratch\n", encoding="utf-8")
    (labels / "box.txt").write_text("0 0.5 0.5 0.2 0.2\n", encoding="utf-8")
    assert detect_annotation_task(data_yaml, config) == "detect"
    (labels / "box.txt").write_text("0 0.1 0.1 0.8 0.1 0.8 0.8\n", encoding="utf-8")
    assert detect_annotation_task(data_yaml, config) == "segment"