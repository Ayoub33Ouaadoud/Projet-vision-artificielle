"""PDF and machine-readable exports for inspection records."""

from __future__ import annotations

import csv
from html import escape
import json
from io import StringIO
from pathlib import Path
from typing import Any

from app.config import REPORT_DIR, STORAGE_ROOT


def _safe_media_path(relative_name: str | None) -> Path | None:
    if not relative_name:
        return None
    candidate = (STORAGE_ROOT / relative_name).resolve()
    try:
        candidate.relative_to(STORAGE_ROOT.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def generate_pdf(report_data: dict[str, Any], output_path: Path | None = None) -> Path:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise RuntimeError("ReportLab est requis pour générer les rapports PDF.") from exc

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = output_path or REPORT_DIR / f"{report_data.get('reference', 'inspection')}.pdf"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(str(output_path), pagesize=A4, rightMargin=16 * mm, leftMargin=16 * mm)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("AutoInspect AI — Rapport d’inspection visuelle", styles["Title"]),
        Spacer(1, 4 * mm),
        Paragraph(f"Référence : {escape(str(report_data.get('reference', '—')))}", styles["Normal"]),
        Paragraph(f"Véhicule : {escape(str(report_data.get('vehicle', '—')))}", styles["Normal"]),
        Paragraph(f"Date : {escape(str(report_data.get('inspected_at', '—')))} · Type : {escape(str(report_data.get('inspection_type', '—')))}", styles["Normal"]),
        Paragraph(f"Validation humaine : {escape(str(report_data.get('human_validation_status', 'pending')))}", styles["Normal"]),
        Spacer(1, 5 * mm),
    ]
    damage_rows = [["#", "Catégorie", "Gravité", "Confiance", "Pièce/zone"]]
    for damage in report_data.get("damages", []):
        category = damage.get("corrected_class") or damage.get("predicted_class", "—")
        severity = damage.get("corrected_severity") or damage.get("predicted_severity", "—")
        damage_rows.append([escape(str(damage.get("id", "—"))), escape(str(category)), escape(str(severity)), f"{float(damage.get('confidence', 0)):.2f}", escape(str(damage.get("component") or damage.get("zone") or "à confirmer"))])
    table = Table(damage_rows, repeatRows=1, colWidths=[12 * mm, 36 * mm, 28 * mm, 25 * mm, 70 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#183246")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#bdc9d1")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.extend([Paragraph("Dommages signalés", styles["Heading2"]), table, Spacer(1, 5 * mm)])

    estimate = report_data.get("estimate") or {}
    story.append(Paragraph("Estimation indicative", styles["Heading2"]))
    for item in estimate.get("items", []):
        story.append(Paragraph(
            f"{escape(str(item.get('operation')))} — {escape(str(item.get('part')))}: {item.get('cost_min')}–{item.get('cost_max')} {escape(str(estimate.get('currency', 'MAD')))} (source : {escape(str(item.get('source', estimate.get('source', 'catalogue demo'))))})",
            styles["BodyText"],
        ))
        assumptions = item.get("assumptions", [])
        if assumptions:
            story.append(Paragraph("Hypothèses : " + escape("; ".join(str(value) for value in assumptions)), styles["Italic"]))
    story.append(Paragraph(
        f"Total estimatif : {estimate.get('total_min', 0)}–{estimate.get('total_max', 0)} {escape(str(estimate.get('currency', 'MAD')))}. "
        "Tarifs fictifs de démonstration, à confirmer par un expert.", styles["BodyText"],
    ))

    if report_data.get("comparison"):
        story.extend([Spacer(1, 4 * mm), Paragraph("Comparaison check-in/check-out", styles["Heading2"])])
        for match in report_data["comparison"].get("matches", []):
            story.append(Paragraph(f"{escape(str(match.get('status')))}: {escape(str(match.get('explanation')))}", styles["BodyText"]))
    story.extend([Spacer(1, 5 * mm), Paragraph("Médias", styles["Heading2"])])
    for media in report_data.get("media", []):
        for label, name in (("Original", media.get("stored_name")), ("Annotée", media.get("annotated_name"))):
            path = _safe_media_path(name)
            if path:
                story.append(Paragraph(f"{label} — média {media.get('id', '')}", styles["BodyText"]))
                story.append(Image(str(path), width=105 * mm, height=75 * mm, kind="proportional"))
                story.append(Spacer(1, 3 * mm))

    limitations = report_data.get("limitations", [
        "Une photo ne révèle pas les dommages cachés, mécaniques ou structurels.",
        "Les vues non alignées ne permettent pas une comparaison géométrique fiable.",
        "La détection et la gravité sont des aides indicatives; validation humaine nécessaire.",
    ])
    story.extend([Spacer(1, 4 * mm), Paragraph("Limites et observations", styles["Heading2"])])
    story.extend(Paragraph(f"• {escape(str(line))}", styles["BodyText"]) for line in limitations)
    story.append(Paragraph("Ce document est une aide à l’expertise et ne remplace pas une inspection humaine.", styles["Italic"]))
    document.build(story)
    return output_path


def export_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def export_csv(data: dict[str, Any]) -> str:
    output = StringIO(newline="")
    fields = ["record_type", "damage_id", "category", "severity", "confidence", "component", "zone", "area_ratio", "operation", "cost_min", "cost_max", "currency", "comparison_status", "explanation"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for damage in data.get("damages", []):
        writer.writerow({
            "record_type": "damage",
            "damage_id": damage.get("id"),
            "category": damage.get("corrected_class") or damage.get("predicted_class"),
            "severity": damage.get("corrected_severity") or damage.get("predicted_severity"),
            "confidence": damage.get("confidence"), "component": damage.get("component"),
            "zone": damage.get("zone"), "area_ratio": damage.get("area_ratio"),
        })
    estimate = data.get("estimate") or {}
    for item in estimate.get("items", []):
        writer.writerow({
            "record_type": "estimate", "damage_id": ",".join(map(str, item.get("damage_ids", []))),
            "component": item.get("part"), "operation": item.get("operation"),
            "cost_min": item.get("cost_min"), "cost_max": item.get("cost_max"),
            "currency": estimate.get("currency"),
        })
    for match in (data.get("comparison") or {}).get("matches", []):
        writer.writerow({
            "record_type": "comparison", "damage_id": f"{match.get('before_damage_id') or ''}/{match.get('after_damage_id') or ''}",
            "comparison_status": match.get("status"), "explanation": match.get("explanation"),
        })
    return output.getvalue()
