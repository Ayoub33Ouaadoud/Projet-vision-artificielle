from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from scripts.purge_storage import purge_directory


def test_purge_dry_run_does_not_delete(tmp_path: Path) -> None:
    old_file = tmp_path / "old.txt"
    old_file.write_text("old", encoding="utf-8")
    old_time = datetime.now(timezone.utc) - timedelta(days=40)
    os.utime(old_file, (old_time.timestamp(), old_time.timestamp()))

    removed = purge_directory(tmp_path, retention_days=30, dry_run=True)

    assert removed == [old_file]
    assert old_file.is_file()


def test_purge_actual_deletes_only_expired_file(tmp_path: Path) -> None:
    old_file = tmp_path / "old.txt"
    recent_file = tmp_path / "recent.txt"
    old_file.write_text("old", encoding="utf-8")
    recent_file.write_text("recent", encoding="utf-8")
    old_time = datetime.now(timezone.utc) - timedelta(days=40)
    os.utime(old_file, (old_time.timestamp(), old_time.timestamp()))

    removed = purge_directory(tmp_path, retention_days=30, dry_run=False)

    assert removed == [old_file]
    assert not old_file.exists()
    assert recent_file.is_file()
