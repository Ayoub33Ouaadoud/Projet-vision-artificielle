"""Delete local media, reports and temporary redactions older than configured retention days."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.config import ANONYMIZED_DIR, ANNOTATED_DIR, RETENTION_ANONYMIZED_DAYS, RETENTION_REPORT_DAYS, RETENTION_UPLOAD_DAYS, REPORT_DIR, UPLOAD_DIR  # noqa: E402


def purge_directory(directory: Path, retention_days: int, dry_run: bool) -> list[Path]:
    if retention_days < 0:
        raise ValueError("La durée de conservation doit être positive ou nulle.")
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    removed: list[Path] = []
    if not directory.is_dir():
        return removed
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        if modified < cutoff:
            removed.append(path)
            if not dry_run:
                path.unlink()
    return removed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Lister les fichiers sans les supprimer")
    args = parser.parse_args()

    policies = (
        (UPLOAD_DIR, RETENTION_UPLOAD_DAYS),
        (ANNOTATED_DIR, RETENTION_UPLOAD_DAYS),
        (REPORT_DIR, RETENTION_REPORT_DAYS),
        (ANONYMIZED_DIR, RETENTION_ANONYMIZED_DAYS),
    )
    total = 0
    for directory, days in policies:
        removed = purge_directory(directory, days, args.dry_run)
        total += len(removed)
        mode = "seraient supprimés" if args.dry_run else "supprimés"
        print(f"{directory}: {len(removed)} fichier(s) {mode}; conservation={days} jour(s)")
    print(f"Total: {total}")


if __name__ == "__main__":
    main()
