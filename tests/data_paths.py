"""Locations of the real datasets (tests skip when they are absent).

The stone data is looked for inside laser_system_2.0 (stone_info/, the default) and next to it (older layout).
The bundled stone_aligner copy (vendor/) is used.
"""

from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT.parent


def _first_dir(*candidates: Path) -> Path:
    return next((c for c in candidates if c.is_dir()), candidates[0])


REFERENCE_DIR = _first_dir(PROJECT / "stone_info" / "hand-drawn" / "hand-drawn", ROOT / "stone_info" / "hand-drawn" / "hand-drawn")
PLAN_DIR = _first_dir(PROJECT / "stone_info" / "output_overlays_handdrawn" / "output_overlays_handdrawn",
                      ROOT / "stone_info" / "output_overlays_handdrawn" / "output_overlays_handdrawn")
EXCEL_DIR = ROOT / "Overlay-reconfig-main" / "Overlay-reconfig-main" / "output" / "excel"
ALIGNER_DIR = PROJECT / "vendor" / "stone_aligner"

needs_stone_info = pytest.mark.skipif(not PLAN_DIR.is_dir(), reason="stone_info dataset not present")
needs_excel = pytest.mark.skipif(not EXCEL_DIR.is_dir(), reason="Excel datasheets not present")
needs_aligner = pytest.mark.skipif(not (ALIGNER_DIR / "aligner.py").is_file(), reason="stone_aligner not present")
