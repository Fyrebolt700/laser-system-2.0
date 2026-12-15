"""Fixes from the 2026-12-15 bench test (session 2026-12-15_1729_e78b70).

- Register on Stone 5 failed: "Overlay 1939x1524 and silhouette 1940x1524 differ - they must share one
  canvas". 24C2 and 28A have the same 1 px difference. The silhouette is now resized onto the overlay canvas
  for the Aligner, and the plan check reports the difference when the stone is loaded.
- The Register views zoom (wheel) and pan (drag) so the registration and landmarks can be checked closely.
"""

import struct
import zlib

import pytest

from data_paths import ALIGNER_DIR, PLAN_DIR, REFERENCE_DIR, needs_aligner, needs_stone_info
from laser_dashboard.core import plan as plan_mod


def _png(path, w, h):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\x00" + b"\x00" * w for _ in range(h))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


def test_png_size_and_mismatch(tmp_path):
    a, b, c = _png(tmp_path / "a.png", 20, 10), _png(tmp_path / "b.png", 21, 10), _png(tmp_path / "c.png", 20, 10)
    assert plan_mod.png_size(a) == (20, 10)
    assert plan_mod.canvas_mismatch(a, c) is None
    assert plan_mod.canvas_mismatch(a, b) == ((20, 10), (21, 10))
    assert plan_mod.png_size(tmp_path / "missing.png") is None


def test_small_mismatch_is_resized_large_is_left(tmp_path):
    pytest.importorskip("cv2")
    from laser_dashboard.services.registration import conformed_silhouette

    ov = _png(tmp_path / "ov.png", 40, 30)
    assert conformed_silhouette(ov, _png(tmp_path / "same.png", 40, 30), tmp_path / "c") == tmp_path / "same.png"
    out = conformed_silhouette(ov, _png(tmp_path / "one.png", 41, 30), tmp_path / "c")
    assert out != tmp_path / "one.png" and plan_mod.png_size(out) == (40, 30)
    assert conformed_silhouette(ov, _png(tmp_path / "far.png", 50, 30), tmp_path / "c") == tmp_path / "far.png"


@needs_stone_info
def test_stone_5_plan_check_warns_not_errors():
    p = plan_mod.load_plan("Stone 5 Screenshot", REFERENCE_DIR, PLAN_DIR)
    assert p.report.ok
    assert any("1939x1524" in w and "1940x1524" in w for w in p.report.warnings)


@needs_stone_info
@needs_aligner
def test_aligner_loads_stone_5():
    from laser_dashboard.services.registration import RegistrationService

    p = plan_mod.load_plan("Stone 5 Screenshot", REFERENCE_DIR, PLAN_DIR)
    reg = RegistrationService(ALIGNER_DIR)
    stone = reg.stone_data(p, reg.make_cfg(p, 30.7, 5.0))  # raised "must share one canvas" before
    assert stone.sil_mask.shape[:2] == stone.overlay.shape[:2] == (1524, 1939)


# ----------------------------------------------------------------------------- zoom and pan

@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def view(qapp):
    import numpy as np
    from laser_dashboard.ui.widgets.live_view import LiveView

    v = LiveView(zoomable=True)
    v.resize(640, 480)
    v.set_frame(np.zeros((480, 640, 3), np.uint8))
    clicks = []
    v.clicked.connect(lambda u, w: clicks.append((u, w)))
    v.clicks = clicks
    return v


def _mouse(v, kind, x, y, button=None):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    button = button or Qt.MouseButton.LeftButton
    t = {"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove, "release": QEvent.Type.MouseButtonRelease}[kind]
    held = Qt.MouseButton.NoButton if kind == "release" else button
    ev = QMouseEvent(t, QPointF(x, y), QPointF(x, y), Qt.MouseButton.NoButton if kind == "move" else button,
                     held, Qt.KeyboardModifier.NoModifier)
    {"press": v.mousePressEvent, "move": v.mouseMoveEvent, "release": v.mouseReleaseEvent}[kind](ev)


def test_zoom_keeps_the_point_under_the_cursor(view):
    before = view.to_image(100, 120)
    view.zoom_at(100, 120, 4.0)
    assert view.zoom == 4.0
    assert view.to_image(100, 120) == pytest.approx(before, abs=1e-6)
    assert view.to_image(101, 120)[0] - view.to_image(100, 120)[0] == pytest.approx(0.25)


def test_click_without_drag_is_a_click_at_the_right_pixel(view):
    view.zoom_at(320, 240, 8.0)
    u, w = view.to_image(200, 150)
    _mouse(view, "press", 200, 150)
    _mouse(view, "release", 200, 150)
    assert view.clicks == [pytest.approx((u, w))]


def test_drag_pans_and_does_not_click(view):
    view.zoom_at(320, 240, 4.0)
    before = view.to_image(320, 240)
    _mouse(view, "press", 300, 200)
    _mouse(view, "move", 340, 200)
    _mouse(view, "release", 340, 200)
    assert view.clicks == []
    assert view.to_image(320, 240)[0] == pytest.approx(before[0] - 40 / 4.0)


def test_right_click_shows_the_whole_image_and_zoom_never_goes_below_fit(view):
    from PySide6.QtCore import Qt

    view.zoom_at(320, 240, 5.0)
    _mouse(view, "press", 10, 10, Qt.MouseButton.RightButton)
    assert view.zoom == 1.0 and view.view_center is None
    view.zoom_at(320, 240, 0.5)
    assert view.zoom == 1.0


def test_views_that_do_not_zoom_still_click_on_press(qapp):
    import numpy as np
    from laser_dashboard.ui.widgets.live_view import LiveView

    v = LiveView()
    v.resize(640, 480)
    v.set_frame(np.zeros((480, 640, 3), np.uint8))
    got = []
    v.clicked.connect(lambda u, w: got.append((u, w)))
    _mouse(v, "press", 320, 240)
    assert len(got) == 1


# ----------------------------------------------------------------------------- silhouette polarity, every stone

def test_stone_mask_background_is_the_border_colour():
    import numpy as np

    sil = np.full((10, 10), 255, np.uint8)
    sil[1:9, 1:9] = 0  # black stone filling 64 % of a white canvas: the Aligner's rule picks the background
    m = plan_mod.silhouette_stone_mask(sil)
    assert m[5, 5] and not m[0, 0] and m.mean() == pytest.approx(0.64)
    assert plan_mod.silhouette_stone_mask(255 - sil)[5, 5]  # white stone on black works too


@needs_stone_info
@needs_aligner
def test_every_treatable_stone_loads_for_the_aligner_with_the_stone_as_mask():
    """Changing the stone must never give an error: every stone with a plan loads, and the mask is the stone
    (its centre pulse lies inside), also for the 12 stones that fill more than half of their photo."""
    from laser_dashboard.services.registration import RegistrationService

    reg = RegistrationService(ALIGNER_DIR)
    problems = []
    for e in plan_mod.discover(REFERENCE_DIR, PLAN_DIR):
        if not e.treatable or e.mode != "stone":
            continue
        try:
            p = plan_mod.load_plan(e.stone_id, REFERENCE_DIR, PLAN_DIR)
            if not p.report.ok:
                problems.append(f"{e.stone_id}: plan check {p.report.errors}")
                continue
            sd = reg.stone_data(p, reg.make_cfg(p, 30.7, 5.0))
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{e.stone_id}: {exc}")
            continue
        T = p.transform.matrix()
        inside = 0
        for q in p.pulses:
            u, v = T @ [q.x_mm, -q.y_mm, 1.0]
            iu, iv = int(round(u)), int(round(v))
            inside += 0 <= iv < sd.sil_mask.shape[0] and 0 <= iu < sd.sil_mask.shape[1] and sd.sil_mask[iv, iu] > 0
        if inside < 0.8 * len(p.pulses):
            problems.append(f"{e.stone_id}: only {inside}/{len(p.pulses)} pulses inside the stone mask")
    assert not problems, "\n".join(problems)
