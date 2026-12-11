"""Shared pytest configuration for backend API and Zero Trust tests."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

TEST_DATA_DIR = Path(__file__).resolve().parent / ".tmp_test_data"
if TEST_DATA_DIR.exists():
    shutil.rmtree(TEST_DATA_DIR, ignore_errors=True)
TEST_DATA_DIR.mkdir(parents=True, exist_ok=True)

os.environ["NEXUS_DATA_DIR"] = str(TEST_DATA_DIR)
os.environ["NEXUS_DB_PATH"] = str(TEST_DATA_DIR / "test_nexus.db")

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
