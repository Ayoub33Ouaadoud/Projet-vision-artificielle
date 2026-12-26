from __future__ import annotations

from pathlib import Path

import pytest

from app.services.comparison import compare_damages
from app.services.pricing import estimate_damages
from app.services.reporting import export_csv, export_json, generate_pdf
from app.services.severity import classify_severity, polygon_area_ratio
from app.services import vlm


def test_severity_is_area_based_and_critical_requires_expert() -> None:
    assert classify_severity("scratch", 0.002)["severity"] == "light"
    assert classify_severity("dent", 0.05)["severity"] == "important"
    assert classify_severity("dent", 0.05)["severity"] != "critical"
    assert classify_severity("dent", 0.001, expert_critical=True)["severity"] == "critical"
    assert classify_severity("unknown", 0.02)["human_review_required"] is True


def test_polygon_area_ratio_uses_normalized_geometry() -> None:
    assert polygon_area_ratio([[0, 0], [1, 0], [1, 1], [0, 1]]) == pytest.approx(1.0)
    assert polygon_area_ratio([[0, 0], [1, 0]]) is None


def test_pricing_deduplicates_same_operation_on_confirmed_part() -> None:
    result = estimate_damages([
        {"id": 1, "predicted_class": "scratch", "area_ratio": 0.005, "component": "door_front_left"},
        {"id": 2, "predicted_class": "scratch", "area_ratio": 0.006, "component": "door_front_left"},
    ])
    assert len(result["items"]) == 1
    assert result["items"][0]["damage_ids"] == [1, 2]
    assert result["total_min"] == 250
    assert result["fictional_demo_prices"] is True


def test_unknown_currency_has_no_implicit_conversion() -> None:
    with pytest.raises(ValueError, match="Aucun taux configuré"):
        estimate_damages([], currency="EUR")


def test_comparison_does_not_compare_unaligned_pixel_coordinates() -> None:
    before = [{"id": 1, "predicted_class": "dent", "bbox_xyxy_pixels": [1, 1, 20, 20]}]
    after = [{"id": 2, "predicted_class": "dent", "bbox_xyxy_pixels": [2, 2, 21, 21]}]
    result = compare_damages(before, after, views_comparable=True)
    assert all(item["status"] == "uncertain" for item in result["matches"])


def test_surface_change_is_not_aggravation_without_aligned_views() -> None:
    before = [{"id": 1, "predicted_class": "dent", "area_ratio": 0.02, "zone": "porte gauche"}]
    after = [{"id": 2, "predicted_class": "dent", "area_ratio": 0.06, "zone": "porte gauche"}]
    result = compare_damages(before, after, views_comparable=True)
    assert result["matches"][0]["status"] == "pre-existing"


def test_comparison_allows_potential_new_only_after_alignment_confirmation() -> None:
    after = [{"id": 2, "predicted_class": "scratch", "bbox_xyxy_pixels": [1, 1, 10, 10]}]
    result = compare_damages([], after, views_comparable=True, images_aligned=True, alignment_human_confirmed=True)
    assert result["matches"][0]["status"] == "potential_new"
    assert "jamais une preuve" in result["liability_statement"]


def test_exports_are_machine_readable_and_pdf_is_real(tmp_path: Path) -> None:
    data = {
        "reference": "AI-TEST", "vehicle": "Demo", "inspection_type": "check-in",
        "damages": [{"id": 1, "predicted_class": "scratch", "predicted_severity": "light", "confidence": 0.9}],
        "estimate": {"currency": "MAD", "items": [{"operation": "Retouche", "damage_ids": [1], "cost_min": 500, "cost_max": 1000}]},
        "comparison": {"matches": [{"status": "uncertain", "before_damage_id": 1, "after_damage_id": 2, "explanation": "angle différent"}]},
    }
    assert '"reference": "AI-TEST"' in export_json(data)
    csv_data = export_csv(data)
    assert "scratch" in csv_data and "estimate" in csv_data and "comparison" in csv_data
    pdf_path = generate_pdf(data, tmp_path / "report.pdf")
    assert pdf_path.read_bytes().startswith(b"%PDF")


def test_vlm_image_requires_environment_opt_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    image = tmp_path / "already_redacted.jpg"
    image.write_bytes(b"redacted fixture")
    monkeypatch.setattr(vlm, "VLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(vlm, "VLM_API_KEY", "test-only")
    monkeypatch.setattr(vlm, "VLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setattr(vlm, "VLM_MODEL", "test-model")
    monkeypatch.setattr(vlm, "VLM_ALLOW_EXTERNAL_IMAGES", False)
    with pytest.raises(PermissionError, match="VLM_ALLOW_EXTERNAL_IMAGES"):
        vlm.summarize([], anonymized_image_path=image, allow_external_transfer=True)


def test_vlm_uses_offline_summary_without_caller_consent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vlm, "VLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(vlm, "VLM_API_KEY", "test-only")
    monkeypatch.setattr(vlm, "VLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setattr(vlm, "VLM_MODEL", "test-model")
    result = vlm.summarize([], allow_external_transfer=False)
    assert result["provider"] == "offline"
