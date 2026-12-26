"""REST endpoints for local vehicle inspections and analysis."""

from __future__ import annotations

import json
import logging
import mimetypes
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Any

import cv2
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import ANNOTATED_DIR, ANONYMIZED_DIR, MAX_UPLOAD_MB, REPORT_DIR, STORAGE_ROOT, UPLOAD_DIR
from app.database import SessionLocal, get_db
from app.models import Damage, DamageMatch, Inspection, Media, RepairEstimate, RepairOperation, Report, Vehicle
from app.schemas.api import (
    AnalysisResponse,
    CompareRequest,
    DamageCorrection,
    EstimateRequest,
    HealthResponse,
    InspectionCreate,
    InspectionRead,
    ReportGenerateRequest,
    VehicleCreate,
    VehicleRead,
    VideoAnalysisResponse,
    VlmSummaryRequest,
)
from app.services.auth import require_api_key
from app.services.comparison import compare_damages
from app.services.inference import ModelUnavailable, infer_image
from app.services.pricing import estimate_damages
from app.services.redaction import redact_sensitive_regions
from app.services.reporting import export_csv, export_json, generate_pdf
from app.services.segmentation import summarize_damages
from app.services.video import analyze_video
from app.services.vlm import summarize

logger = logging.getLogger("autoinspect.api")
router = APIRouter(prefix="/api", dependencies=[Depends(require_api_key)])
video_jobs: dict[str, dict[str, Any]] = {}
video_jobs_lock = Lock()
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


def _inspection_query(inspection_id: int):
    return (
        select(Inspection)
        .options(selectinload(Inspection.vehicle), selectinload(Inspection.media).selectinload(Media.damages))
        .where(Inspection.id == inspection_id)
    )


def _inspection_data(inspection: Inspection, db: Session | None = None) -> dict[str, Any]:
    damages = [damage for media in inspection.media for damage in media.damages]
    data = {
        "id": inspection.id,
        "reference": inspection.reference,
        "vehicle": " ".join(part for part in [inspection.vehicle.make, inspection.vehicle.model, inspection.vehicle.registration or inspection.vehicle.vehicle_uid] if part),
        "inspected_at": inspection.inspected_at.isoformat(),
        "inspection_type": inspection.inspection_type,
        "human_validation_status": inspection.human_validation_status,
        "media": [{
            "id": media.id, "stored_name": f"uploads/{media.stored_name}",
            "annotated_name": f"annotated/{media.annotated_name}" if media.annotated_name else None,
        } for media in inspection.media],
        "damages": [{
            "id": damage.id, "predicted_class": damage.predicted_class,
            "predicted_severity": damage.predicted_severity, "confidence": damage.confidence,
            "corrected_class": damage.corrected_class, "corrected_severity": damage.corrected_severity,
            "area_ratio": damage.area_ratio, "component": damage.component, "zone": damage.zone,
        } for damage in damages],
    }
    if db is None:
        return data
    latest_estimate = db.scalar(select(RepairEstimate).where(RepairEstimate.inspection_id == inspection.id).order_by(RepairEstimate.created_at.desc()))
    if latest_estimate:
        estimate_rows = db.scalars(select(RepairEstimate).where(
            RepairEstimate.inspection_id == inspection.id,
            RepairEstimate.batch_ref == latest_estimate.batch_ref,
        )).all()
        data["estimate"] = {
            "currency": latest_estimate.currency,
            "source": latest_estimate.source,
            "items": [{
                "damage_ids": json.loads(row.damage_ids_json), "operation": row.operation_name,
                "part": row.part, "cost_min": row.cost_min, "cost_max": row.cost_max,
                "assumptions": json.loads(row.assumptions_json), "source": row.source,
            } for row in estimate_rows],
            "total_min": sum(row.cost_min for row in estimate_rows),
            "total_max": sum(row.cost_max for row in estimate_rows),
        }
    damage_ids = [damage.id for damage in damages]
    if damage_ids:
        persisted_matches = db.scalars(select(DamageMatch).where(or_(
            DamageMatch.before_damage_id.in_(damage_ids), DamageMatch.after_damage_id.in_(damage_ids),
        ))).all()
        if persisted_matches:
            data["comparison"] = {"matches": [{
                "status": row.match_status, "confidence": row.confidence,
                "human_review_required": row.human_review_required, "explanation": row.explanation,
            } for row in persisted_matches]}
    return data


def _storage_file(subfolder: str, filename: str) -> Path:
    if Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    root = (STORAGE_ROOT / subfolder).resolve()
    target = (root / filename).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Fichier introuvable") from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    return target


async def _read_upload(upload: UploadFile) -> bytes:
    content = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Fichier supérieur à {MAX_UPLOAD_MB} Mo")
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide")
    return content


def _read_image(content: bytes, filename: str) -> tuple[str, int, int]:
    suffix = Path(filename).suffix.lower()
    expected = IMAGE_FORMATS.get(suffix)
    if expected is None:
        raise HTTPException(status_code=415, detail="Formats image autorisés : JPG, PNG, WEBP")
    try:
        image = Image.open(BytesIO(content))
        image_format = image.format
        width, height = image.size
        image.verify()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=400, detail="Image corrompue ou illisible") from exc
    if image_format != expected:
        raise HTTPException(status_code=415, detail="Le contenu réel ne correspond pas à l’extension du fichier")
    if width < 16 or height < 16 or width * height > 40_000_000:
        raise HTTPException(status_code=413, detail="Dimensions image non prises en charge (minimum 16 px, maximum 40 MP)")
    return image_format, width, height


def _require_inspection(db: Session, inspection_id: int) -> Inspection:
    inspection = db.scalar(_inspection_query(inspection_id))
    if inspection is None:
        raise HTTPException(status_code=404, detail="Inspection introuvable")
    return inspection


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    return HealthResponse(status="ok", model_status=request.app.state.model_status, model_weights=str(request.app.state.model_path))


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)) -> dict[str, Any]:
    vehicles = db.scalar(select(func.count(Vehicle.id))) or 0
    inspections = db.scalar(select(func.count(Inspection.id))) or 0
    damages = db.scalar(select(func.count(Damage.id))) or 0
    categories = dict(db.execute(select(Damage.predicted_class, func.count(Damage.id)).group_by(Damage.predicted_class)).all())
    severities = dict(db.execute(select(Damage.predicted_severity, func.count(Damage.id)).group_by(Damage.predicted_severity)).all())
    latest_batch_by_inspection: dict[int, str] = {}
    for row in db.scalars(select(RepairEstimate).order_by(RepairEstimate.created_at.asc())).all():
        latest_batch_by_inspection[row.inspection_id] = row.batch_ref
    latest_estimates = [row for row in db.scalars(select(RepairEstimate)).all() if latest_batch_by_inspection.get(row.inspection_id) == row.batch_ref]
    estimate_min = sum(row.cost_min for row in latest_estimates)
    estimate_max = sum(row.cost_max for row in latest_estimates)
    latest = db.scalars(select(Inspection).options(selectinload(Inspection.vehicle)).order_by(Inspection.inspected_at.desc()).limit(8)).all()
    return {
        "vehicles": vehicles, "inspections": inspections, "damages": damages,
        "damage_categories": categories, "severity_distribution": severities,
        "estimate_min_total": float(estimate_min), "estimate_max_total": float(estimate_max),
        "currency": "MAD", "estimates_are_demo_catalog": True,
        "recent_inspections": [{
            "id": row.id, "reference": row.reference, "inspection_type": row.inspection_type,
            "inspected_at": row.inspected_at.isoformat(), "vehicle_uid": row.vehicle.vehicle_uid,
        } for row in latest],
    }


@router.post("/vehicles", response_model=VehicleRead, status_code=201)
def create_vehicle(payload: VehicleCreate, db: Session = Depends(get_db)) -> Vehicle:
    vehicle = Vehicle(**payload.model_dump())
    db.add(vehicle)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Identifiant véhicule déjà utilisé") from exc
    db.refresh(vehicle)
    return vehicle


@router.get("/vehicles", response_model=list[VehicleRead])
def list_vehicles(db: Session = Depends(get_db)) -> list[Vehicle]:
    return list(db.scalars(select(Vehicle).order_by(Vehicle.created_at.desc())).all())


@router.get("/vehicles/{vehicle_id}")
def get_vehicle(vehicle_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Véhicule introuvable")
    return {
        "id": vehicle.id, "vehicle_uid": vehicle.vehicle_uid, "make": vehicle.make,
        "model": vehicle.model, "registration": vehicle.registration,
        "inspections": [{"id": row.id, "reference": row.reference, "inspection_type": row.inspection_type, "inspected_at": row.inspected_at} for row in vehicle.inspections],
    }


@router.post("/inspections", response_model=InspectionRead, status_code=201)
def create_inspection(payload: InspectionCreate, db: Session = Depends(get_db)) -> Inspection:
    if db.get(Vehicle, payload.vehicle_id) is None:
        raise HTTPException(status_code=404, detail="Véhicule introuvable")
    inspection = Inspection(
        reference=f"AI-{uuid.uuid4().hex[:10].upper()}", vehicle_id=payload.vehicle_id,
        inspection_type=payload.inspection_type,
        inspected_at=payload.inspected_at or datetime.now(timezone.utc), notes=payload.notes,
    )
    db.add(inspection)
    db.commit()
    db.refresh(inspection)
    return inspection


@router.get("/inspections", response_model=list[InspectionRead])
def list_inspections(
    query: str | None = None,
    inspection_type: str | None = None,
    db: Session = Depends(get_db),
) -> list[Inspection]:
    statement = select(Inspection).options(selectinload(Inspection.media).selectinload(Media.damages)).order_by(Inspection.inspected_at.desc())
    if inspection_type in {"check-in", "check-out"}:
        statement = statement.where(Inspection.inspection_type == inspection_type)
    if query:
        statement = statement.join(Vehicle).where(Vehicle.vehicle_uid.ilike(f"%{query}%"))
    return list(db.scalars(statement).unique().all())


@router.get("/inspections/{inspection_id}", response_model=InspectionRead)
def get_inspection(inspection_id: int, db: Session = Depends(get_db)) -> Inspection:
    return _require_inspection(db, inspection_id)


@router.post("/analysis/image", response_model=AnalysisResponse)
async def analyze_image(
    request: Request,
    inspection_id: int = Form(...),
    angle: str | None = Form(default=None, max_length=80),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> AnalysisResponse:
    inspection = _require_inspection(db, inspection_id)
    content = await _read_upload(file)
    _read_image(content, file.filename or "")
    suffix = Path(file.filename or "photo.jpg").suffix.lower()
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / stored_name).write_bytes(content)
    media = Media(inspection_id=inspection.id, stored_name=stored_name, media_type="image", angle=angle)
    db.add(media)
    db.flush()

    if request.app.state.model is None:
        media.analysis_status = "model_unavailable"
        inspection.status = "model_unavailable"
        db.commit()
        return AnalysisResponse(
            status="model_unavailable", message="Média stocké, mais les poids IA ne sont pas disponibles; aucune prédiction n’a été fabriquée.",
            media_id=media.id, inspection_id=inspection.id,
        )

    annotated_name = f"{uuid.uuid4().hex}_annotated.jpg"
    try:
        detections = infer_image(UPLOAD_DIR / stored_name, ANNOTATED_DIR / annotated_name, request.app.state.model)
    except ModelUnavailable as exc:
        media.analysis_status = "model_unavailable"
        db.commit()
        return AnalysisResponse(status="model_unavailable", message=str(exc), media_id=media.id, inspection_id=inspection.id)
    except Exception as exc:
        db.rollback()
        (UPLOAD_DIR / stored_name).unlink(missing_ok=True)
        logger.exception("Échec de l’inférence image")
        raise HTTPException(status_code=500, detail="Échec de l’inférence; aucune prédiction n’a été enregistrée") from exc

    media.annotated_name = annotated_name
    media.analysis_status = "complete"
    for item in detections:
        db.add(Damage(
            media_id=media.id, predicted_class=item["predicted_class"],
            predicted_severity=item["predicted_severity"], confidence=item["confidence"],
            area_ratio=item["area_ratio"], bbox_json=json.dumps(item["bbox_xyxy_pixels"]),
            mask_json=json.dumps(item["mask_polygon_normalized"]) if item["mask_polygon_normalized"] is not None else None,
            model_payload=json.dumps(item, ensure_ascii=False),
        ))
    inspection.status = "complete"
    db.commit()
    return AnalysisResponse(
        status="complete", message="Inférence réelle terminée.", media_id=media.id,
        inspection_id=inspection.id, annotated_url=f"/api/media/{media.id}?kind=annotated", damages=detections,
    )


@router.post("/analysis/video", response_model=VideoAnalysisResponse, status_code=202)
async def analyze_video_upload(
    request: Request,
    background_tasks: BackgroundTasks,
    inspection_id: int = Form(...),
    frame_interval_seconds: float = Form(default=1.0, gt=0.0, le=60.0),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> VideoAnalysisResponse:
    inspection = _require_inspection(db, inspection_id)
    content = await _read_upload(file)
    if Path(file.filename or "").suffix.lower() != ".mp4" or len(content) < 12 or content[4:8] != b"ftyp":
        raise HTTPException(status_code=415, detail="Une vidéo MP4 valide est requise")
    stored_name = f"{uuid.uuid4().hex}.mp4"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / stored_name).write_bytes(content)
    media = Media(inspection_id=inspection.id, stored_name=stored_name, media_type="video", analysis_status="queued")
    db.add(media)
    db.commit()
    db.refresh(media)

    job_id = uuid.uuid4().hex
    if request.app.state.model is None:
        media.analysis_status = "model_unavailable"
        inspection.status = "model_unavailable"
        db.commit()
        job = {"job_id": job_id, "status": "model_unavailable", "message": "Poids IA absents; la vidéo a été stockée sans produire de prédictions.", "media_id": media.id}
        with video_jobs_lock:
            video_jobs[job_id] = job
        return VideoAnalysisResponse(job_id=job_id, status=job["status"], message=job["message"])

    with video_jobs_lock:
        video_jobs[job_id] = {"job_id": job_id, "status": "queued", "media_id": media.id}
    inspection.status = "processing"
    db.commit()
    background_tasks.add_task(
        _process_video_job, job_id, media.id, stored_name, inspection.id,
        frame_interval_seconds, request.app.state.model,
    )
    return VideoAnalysisResponse(job_id=job_id, status="queued", message="Analyse vidéo placée dans la file locale.")


def _process_video_job(job_id: str, media_id: int, stored_name: str, inspection_id: int, interval: float, model: Any) -> None:
    with video_jobs_lock:
        video_jobs[job_id]["status"] = "running"
    session = SessionLocal()
    output_dir = ANNOTATED_DIR / f"video_{job_id}"
    try:
        media = session.get(Media, media_id)
        if media is None:
            raise ValueError("Média introuvable")
        result = analyze_video(UPLOAD_DIR / stored_name, output_dir, interval, model)
        for track in result["tracks"]:
            confidence = sum(item["confidence"] for item in track["observations"]) / max(1, len(track["observations"]))
            severity = "important" if track["max_area_ratio"] >= 0.04 else "moderate" if track["max_area_ratio"] >= 0.01 else "light"
            session.add(Damage(
                media_id=media_id, predicted_class=track["class_name"], predicted_severity=severity,
                confidence=confidence, area_ratio=track["max_area_ratio"],
                model_payload=json.dumps(track, ensure_ascii=False),
            ))
        media.analysis_status = "complete"
        inspection = session.get(Inspection, inspection_id)
        if inspection:
            inspection.status = "complete"
        session.commit()
        with video_jobs_lock:
            video_jobs[job_id].update({"status": "complete", "result": result})
    except Exception as exc:
        session.rollback()
        logger.exception("Échec de l’analyse vidéo job=%s", job_id)
        with video_jobs_lock:
            video_jobs[job_id].update({"status": "failed", "message": "Analyse vidéo échouée; vérifier le format du fichier."})
        media = session.get(Media, media_id)
        if media:
            media.analysis_status = "failed"
            inspection = session.get(Inspection, inspection_id)
            if inspection:
                inspection.status = "failed"
            session.commit()
    finally:
        session.close()


@router.get("/analysis/{analysis_id}")
def get_analysis(analysis_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    with video_jobs_lock:
        job = video_jobs.get(analysis_id)
    if job is not None:
        return dict(job)
    try:
        media_id = int(analysis_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Analyse introuvable") from exc
    media = db.scalar(select(Media).options(selectinload(Media.damages)).where(Media.id == media_id))
    if media is None:
        raise HTTPException(status_code=404, detail="Analyse introuvable")
    return {
        "status": media.analysis_status, "media_id": media.id, "inspection_id": media.inspection_id,
        "original_url": f"/api/media/{media.id}?kind=original",
        "annotated_url": f"/api/media/{media.id}?kind=annotated" if media.annotated_name else None,
        "damages": [{"id": d.id, "predicted_class": d.predicted_class, "confidence": d.confidence, "severity": d.corrected_severity or d.predicted_severity} for d in media.damages],
    }


@router.get("/media/{media_id}")
def get_media(media_id: int, kind: str = "original", db: Session = Depends(get_db)) -> FileResponse:
    media = db.get(Media, media_id)
    if media is None:
        raise HTTPException(status_code=404, detail="Média introuvable")
    if kind == "original":
        path = _storage_file("uploads", media.stored_name)
    elif kind == "annotated" and media.annotated_name:
        path = _storage_file("annotated", media.annotated_name)
    else:
        raise HTTPException(status_code=404, detail="Image annotée indisponible")
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")


@router.patch("/damages/{damage_id}")
def correct_damage(damage_id: int, payload: DamageCorrection, db: Session = Depends(get_db)) -> dict[str, Any]:
    damage = db.get(Damage, damage_id)
    if damage is None:
        raise HTTPException(status_code=404, detail="Dommage introuvable")
    correction = payload.model_dump(exclude={"corrected_by"}, exclude_unset=True)
    for key, value in correction.items():
        setattr(damage, key, value)
    damage.corrected_by = payload.corrected_by
    damage.corrected_at = datetime.now(timezone.utc)
    inspection = db.scalar(select(Inspection).join(Media).where(Media.id == damage.media_id))
    if inspection:
        inspection.human_validation_status = "partially_validated"
    db.commit()
    db.refresh(damage)
    return {"id": damage.id, "predicted_class": damage.predicted_class, "corrected_class": damage.corrected_class, "predicted_severity": damage.predicted_severity, "corrected_severity": damage.corrected_severity, "corrected_by": damage.corrected_by, "corrected_at": damage.corrected_at}


@router.post("/inspections/compare")
def compare_inspections(payload: CompareRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    before = _require_inspection(db, payload.checkin_inspection_id)
    after = _require_inspection(db, payload.checkout_inspection_id)
    if before.vehicle_id != after.vehicle_id or before.inspection_type != "check-in" or after.inspection_type != "check-out":
        raise HTTPException(status_code=422, detail="Comparer un check-in et un check-out du même véhicule est requis")
    common_angles = {m.angle for m in before.media if m.angle} & {m.angle for m in after.media if m.angle}
    views_comparable = bool(common_angles)
    old_damages = [{
        "id": d.id, "predicted_class": d.predicted_class, "corrected_class": d.corrected_class,
        "area_ratio": d.area_ratio, "component": d.component, "zone": d.zone,
        "bbox_xyxy_pixels": json.loads(d.bbox_json) if d.bbox_json else None,
    } for media in before.media for d in media.damages]
    new_damages = [{
        "id": d.id, "predicted_class": d.predicted_class, "corrected_class": d.corrected_class,
        "area_ratio": d.area_ratio, "component": d.component, "zone": d.zone,
        "bbox_xyxy_pixels": json.loads(d.bbox_json) if d.bbox_json else None,
    } for media in after.media for d in media.damages]
    result = compare_damages(
        old_damages, new_damages, views_comparable=views_comparable,
        images_aligned=payload.images_aligned,
        alignment_human_confirmed=payload.alignment_human_confirmed,
    )
    for item in result["matches"]:
        if item["before_damage_id"] is not None or item["after_damage_id"] is not None:
            db.add(DamageMatch(
                before_damage_id=item["before_damage_id"], after_damage_id=item["after_damage_id"],
                match_status=item["status"], confidence=item["confidence"],
                human_review_required=True, explanation=item["explanation"],
            ))
    db.commit()
    return result


@router.post("/estimates")
def create_estimate(payload: EstimateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    inspection = _require_inspection(db, payload.inspection_id)
    damages = [{
        "id": d.id, "predicted_class": d.predicted_class, "corrected_class": d.corrected_class,
        "area_ratio": d.area_ratio, "component": d.component, "zone": d.zone,
    } for media in inspection.media for d in media.damages]
    try:
        result = estimate_damages(damages, payload.currency)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    batch_ref = uuid.uuid4().hex
    for item in result["items"]:
        operation = db.scalar(select(RepairOperation).where(RepairOperation.operation_key == item["operation_key"]))
        if operation is None:
            operation = RepairOperation(
                operation_key=item["operation_key"], category=next((d["predicted_class"] for d in damages if d["id"] in item["damage_ids"]), "unknown"),
                name=item["operation"], default_part=item["part"], source=result["source"],
            )
            db.add(operation)
            db.flush()
        db.add(RepairEstimate(
            inspection_id=inspection.id, batch_ref=batch_ref, operation_id=operation.id,
            damage_ids_json=json.dumps(item["damage_ids"]), part=item["part"],
            operation_name=item["operation"], currency=item["currency"],
            cost_min=item["cost_min"], cost_max=item["cost_max"],
            assumptions_json=json.dumps(item["assumptions"], ensure_ascii=False), source=item["source"],
        ))
    db.commit()
    result["batch_ref"] = batch_ref
    return result


@router.post("/inspections/{inspection_id}/summary")
def inspection_summary_text(
    inspection_id: int, payload: VlmSummaryRequest, db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Summarize structured output; optional annotated images require reviewer redaction and explicit opt-in."""
    inspection = _require_inspection(db, inspection_id)
    damages = [{
        "predicted_class": damage.corrected_class or damage.predicted_class,
        "confidence": damage.confidence,
        "predicted_severity": damage.corrected_severity or damage.predicted_severity,
    } for media in inspection.media for damage in media.damages]
    anonymized_path: Path | None = None
    if payload.media_id is not None:
        if not payload.allow_external_transfer or not payload.redaction_confirmed or not payload.redaction_regions:
            raise HTTPException(status_code=422, detail="Pour joindre une image, autoriser explicitement le transfert, confirmer son anonymisation et fournir les zones visage/plaque à masquer.")
        media = db.get(Media, payload.media_id)
        if media is None or media.inspection_id != inspection.id or media.media_type != "image":
            raise HTTPException(status_code=404, detail="Image de cette inspection introuvable")
        if media.analysis_status != "complete" or not media.annotated_name:
            raise HTTPException(status_code=409, detail="Un transfert d’image VLM exige une image annotée issue d’une analyse réelle.")
        source_path = _storage_file("annotated", media.annotated_name)
        anonymized_path = ANONYMIZED_DIR / f"{uuid.uuid4().hex}.jpg"
        try:
            redact_sensitive_regions(source_path, anonymized_path, [region.model_dump() for region in payload.redaction_regions])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        result = summarize(
            damages,
            anonymized_image_path=anonymized_path,
            allow_external_transfer=payload.allow_external_transfer,
        )
        result["redaction_applied"] = anonymized_path is not None
        result["image_transfer_requires_env_opt_in"] = anonymized_path is not None
        return result
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    finally:
        if anonymized_path is not None:
            anonymized_path.unlink(missing_ok=True)


@router.post("/reports/generate", status_code=201)
def generate_report(payload: ReportGenerateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    inspection = _require_inspection(db, payload.inspection_id)
    report_data = _inspection_data(inspection, db)
    stored_name = f"{uuid.uuid4().hex}.pdf"
    try:
        path = generate_pdf(report_data, REPORT_DIR / stored_name)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    report = Report(inspection_id=inspection.id, report_type="pdf", stored_name=stored_name)
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"id": report.id, "inspection_id": inspection.id, "url": f"/api/reports/{report.id}", "created_at": report.created_at}


@router.get("/reports/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db)) -> FileResponse:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Rapport introuvable")
    path = _storage_file("reports", report.stored_name)
    return FileResponse(path, media_type="application/pdf", filename=f"autoinspect-{report.inspection_id}.pdf")


@router.get("/inspections/{inspection_id}/export")
def export_inspection(inspection_id: int, format: str = "json", db: Session = Depends(get_db)) -> Response:
    inspection = _require_inspection(db, inspection_id)
    data = _inspection_data(inspection, db)
    if format == "json":
        return Response(export_json(data), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="inspection-{inspection_id}.json"'})
    if format == "csv":
        return Response(export_csv(data), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="inspection-{inspection_id}.csv"'})
    raise HTTPException(status_code=422, detail="format doit être json ou csv")


@router.get("/inspections/{inspection_id}/summary")
def inspection_summary(inspection_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    inspection = _require_inspection(db, inspection_id)
    damages = [{"predicted_class": d.predicted_class, "corrected_class": d.corrected_class, "predicted_severity": d.predicted_severity, "corrected_severity": d.corrected_severity} for media in inspection.media for d in media.damages]
    return summarize_damages(damages)
