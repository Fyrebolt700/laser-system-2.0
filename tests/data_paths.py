"""Locations of the real datasets next to laser_system_2.0 (tests skip when they are absent)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REFERENCE_DIR = ROOT / "stone_info" / "hand-drawn" / "hand-drawn"
PLAN_DIR = ROOT / "stone_info" / "output_overlays_handdrawn" / "output_overlays_handdrawn"
EXCEL_DIR = ROOT / "Overlay-reconfig-main" / "Overlay-reconfig-main" / "output" / "excel"
ALIGNER_DIR = ROOT / "stone_aligner" / "stone_aligner"

needs_stone_info = pytest.mark.skipif(not PLAN_DIR.is_dir(), reason="stone_info dataset not present")
needs_excel = pytest.mark.skipif(not EXCEL_DIR.is_dir(), reason="Excel datasheets not present")
needs_aligner = pytest.mark.skipif(not (ALIGNER_DIR / "aligner.py").is_file(), reason="stone_aligner not present")
