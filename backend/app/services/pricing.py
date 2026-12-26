"""Catalogue-based estimates; initial numbers are fictional demonstration values."""

from __future__ import annotations

import json
from collections import OrderedDict
from pathlib import Path
from typing import Any

from app.config import PROJECT_ROOT

CATALOG_PATH = PROJECT_ROOT / "config" / "repair_prices.json"


def load_catalog(path: Path = CATALOG_PATH) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        catalog = json.load(stream)
    if not catalog.get("fictional_demo_prices") and catalog.get("source") == "demo_catalog":
        raise ValueError("Le catalogue demo doit signaler explicitement ses montants fictifs.")
    return catalog


def _choose_operation(damage: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any] | None:
    category = damage.get("corrected_class") or damage.get("predicted_class") or damage.get("class_name")
    area = damage.get("area_ratio")
    candidates = [operation for operation in catalog["operations"] if operation["category"] == category]
    if category == "scratch" and area is not None:
        key = "scratch_polish" if area <= 0.01 else "scratch_retouch"
        return next((operation for operation in candidates if operation["key"] == key), None)
    if category == "crack_glass" and area is not None and area > 0.04:
        return next((operation for operation in candidates if operation["key"] == "glass_replace"), None)
    return candidates[0] if candidates else None


def estimate_damages(damages: list[dict[str, Any]], currency: str = "MAD", catalog: dict[str, Any] | None = None) -> dict[str, Any]:
    catalog = catalog or load_catalog()
    currency = currency.upper()
    multipliers = catalog.get("currency_multipliers", {})
    if currency not in multipliers:
        raise ValueError(f"Aucun taux configuré pour {currency}; les prix n’ont pas été convertis.")
    multiplier = float(multipliers[currency])
    grouped: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
    unpriced: list[int | str] = []

    for damage in damages:
        operation = _choose_operation(damage, catalog)
        damage_id = damage.get("id", "unknown")
        if operation is None:
            unpriced.append(damage_id)
            continue
        confirmed_part = damage.get("component")
        view_zone = damage.get("zone")
        part_label = confirmed_part or operation.get("part", "pièce à confirmer")
        # Fusionner seulement si pièce/zone identifiée : ne pas sous-estimer en
        # fusionnant deux dommages dont la localisation est inconnue.
        identity = confirmed_part or view_zone or f"damage:{damage_id}"
        key = (str(identity), str(operation["key"]))
        if key not in grouped:
            grouped[key] = {
                "damage_ids": [], "part": part_label, "operation": operation["name"],
                "operation_key": operation["key"],
                "cost_min": round(float(operation["min"]) * multiplier, 2),
                "cost_max": round(float(operation["max"]) * multiplier, 2),
                "currency": currency, "assumptions": list(operation.get("assumptions", [])),
                "source": catalog.get("source", "unknown"),
            }
        grouped[key]["damage_ids"].append(damage_id)

    estimates = list(grouped.values())
    return {
        "currency": currency,
        "source": catalog.get("source", "unknown"),
        "fictional_demo_prices": bool(catalog.get("fictional_demo_prices", False)),
        "items": estimates,
        "unpriced_damage_ids": unpriced,
        "total_min": round(sum(item["cost_min"] for item in estimates), 2),
        "total_max": round(sum(item["cost_max"] for item in estimates), 2),
        "disclaimer": "Estimation indicative, à confirmer par un expert; aucun tarif n’est un prix réel du marché.",
    }
