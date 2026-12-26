"""Frame sampling and simple short-gap IoU association for local videos."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import cv2

from app.services.comparison import _bbox_iou
from app.services.inference import infer_image


def analyze_video(
	video_path: Path,
	annotated_dir: Path,
	frame_interval_seconds: float,
	model: Any,
	*,
	confidence: float = 0.25,
	iou: float = 0.45,
	max_frames: int = 300,
) -> dict[str, Any]:
	if frame_interval_seconds <= 0:
		raise ValueError("L’intervalle des frames doit être supérieur à zéro.")
	capture = cv2.VideoCapture(str(video_path))
	if not capture.isOpened():
		raise ValueError("La vidéo ne peut pas être décodée.")
	fps = float(capture.get(cv2.CAP_PROP_FPS))
	if fps <= 0:
		capture.release()
		raise ValueError("La cadence vidéo est indisponible.")
	frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
	duration = frame_count / fps if frame_count else 0.0
	step = max(1, round(frame_interval_seconds * fps))
	tracks: list[dict[str, Any]] = []
	sampled = 0
	frame_index = 0
	annotated_dir.mkdir(parents=True, exist_ok=True)

	try:
		while sampled < max_frames:
			capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
			ok, frame = capture.read()
			if not ok:
				break
			sampled += 1
			frame_path = annotated_dir / f"{uuid4().hex}_frame.jpg"
			if not cv2.imwrite(str(frame_path), frame):
				raise OSError("Impossible d’enregistrer une frame échantillonnée.")
			output_path = annotated_dir / f"{frame_path.stem}_annotated.jpg"
			try:
				detections = infer_image(frame_path, output_path, model, confidence, iou)
			finally:
				frame_path.unlink(missing_ok=True)
			frame_time = frame_index / fps
			for detection in detections:
				candidates = [
					track for track in tracks
					if track["class_name"] == detection["predicted_class"]
					and sampled - track["last_sample"] <= 2
					and _bbox_iou(track["bbox"], detection["bbox_xyxy_pixels"]) >= 0.30
				]
				if candidates:
					track = max(candidates, key=lambda value: _bbox_iou(value["bbox"], detection["bbox_xyxy_pixels"]))
					track["last_sample"] = sampled
					track["observations"].append({"time_seconds": round(frame_time, 3), "confidence": detection["confidence"]})
					track["bbox"] = detection["bbox_xyxy_pixels"]
					track["max_area_ratio"] = max(track["max_area_ratio"], detection["area_ratio"])
				else:
					tracks.append({
						"track_id": len(tracks) + 1,
						"class_name": detection["predicted_class"],
						"bbox": detection["bbox_xyxy_pixels"],
						"last_sample": sampled,
						"max_area_ratio": detection["area_ratio"],
						"observations": [{"time_seconds": round(frame_time, 3), "confidence": detection["confidence"]}],
					})
			frame_index += step
	finally:
		capture.release()

	for track in tracks:
		track.pop("last_sample", None)
		track.pop("bbox", None)
	return {
		"duration_seconds": round(duration, 3),
		"sampled_frames": sampled,
		"frame_interval_seconds": frame_interval_seconds,
		"unique_tracks_estimate": len(tracks),
		"tracks": tracks,
		"annotated_frames": sorted(path.name for path in annotated_dir.glob("*_annotated.jpg")),
		"tracking_limitations": "Association par catégorie + IoU entre frames voisines seulement; changements d’angle, occultations, changement d’échelle ou sortie du champ peuvent créer/perdre un track. Ce nombre n’est pas une preuve de dommages uniques.",
	}
