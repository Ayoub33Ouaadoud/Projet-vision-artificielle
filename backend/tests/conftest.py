from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
TEST_STORAGE = Path(tempfile.mkdtemp(prefix="autoinspect-tests-"))
# Set before importing app.config/main so test databases and uploads stay outside the repository.
import os

os.environ["AUTOINSPECT_STORAGE"] = str(TEST_STORAGE)
os.environ["API_AUTH_MODE"] = "disabled"
os.environ["API_KEY"] = ""
os.environ["VLM_PROVIDER"] = "offline"
os.environ["VLM_ALLOW_EXTERNAL_IMAGES"] = "false"
os.environ.pop("DATABASE_URL", None)
os.environ.pop("VLM_API_KEY", None)


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_storage():
    yield
    shutil.rmtree(TEST_STORAGE, ignore_errors=True)
