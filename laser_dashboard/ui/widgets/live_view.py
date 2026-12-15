"""Image view used for the live microscope and the reference photo.

Shows a BGR numpy frame (or a QImage), a crosshair at the reference pixel, pulse markers,
clicked points, an optional circle and an optional overlay image drawn through a 2x3
affine (overlay canvas px -> image px). Clicks are reported in image pixels.

A zoomable view (Register tab) also zooms with the mouse wheel around the cursor, pans with a left drag
(a left press that does not move is still a click) and goes back to the whole image on a right click.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QMouseEvent, QPainter, QPaintEvent, QPen, QTransform, QWheelEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from laser_dashboard.ui.theme import COLORS, OVERLAY, font


@dataclass
class Marker:
    x: float
    y: float
    label: str = ""
    color: str = OVERLAY["pending"]
    radius: float = 6.0
    filled: bool = False
    emphasis: bool = False


def bgr_to_qimage(img: np.ndarray) -> QImage:
    img = np.ascontiguousarray(img)
    h, w = img.shape[:2]
    if img.ndim == 2:
        return QImage(img.data, w, h, img.strides[0], QImage.Format.Format_Grayscale8).copy()
    return QImage(img.data, w, h, img.strides[0], QImage.Format.Format_BGR888).copy()


MAX_ZOOM = 40.0  # x the fitted size: a 640 px frame pixel becomes ~40 screen px
WHEEL_STEP = 1.25  # zoom factor per wheel notch
DRAG_START_PX = 4.0  # a left press that moves less than this is a click, not a pan
POINT_MAX_PX = 7.0  # clicked points never grow past this on screen, so they do not hide what they mark


class LiveView(QWidget):
    clicked = Signal(float, float)
    rightClicked = Signal(float, float)

    def __init__(self, parent: QWidget | None = None, crosshair: bool = True, placeholder: str = "No image",
                 zoomable: bool = False):
        super().__init__(parent)
        self.zoomable = zoomable
        self.zoom = 1.0
        self.view_center: Optional[tuple[float, float]] = None  # image coordinate shown at the widget centre
        self._press: Optional[QPointF] = None
        self._press_center: Optional[tuple[float, float]] = None
        self._panning = False
        self.setMinimumSize(280, 180)  # small enough that two views fit a small laptop screen
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.image: Optional[QImage] = None
        self.crosshair = crosshair
        self.placeholder = placeholder
        self.markers: list[Marker] = []
        self.points: list[Marker] = []
        self.circle: Optional[tuple[float, float, float]] = None
        self.overlay: Optional[QImage] = None
        self.overlay_matrix: Optional[np.ndarray] = None
        self.overlay_opacity = 0.55
        self.caption = ""
        self.frozen = False
        self.setMouseTracking(False)

    # ------------------------------------------------------------------ content
    def set_frame(self, img: np.ndarray) -> None:
        if self.frozen:
            return
        q = bgr_to_qimage(img)
        if self.image is None or q.size() != self.image.size():
            self.reset_view()
        self.image = q
        self.update()

    def set_image(self, qimg: Optional[QImage]) -> None:
        self.image = qimg
        self.reset_view()
        self.update()

    def reset_view(self) -> None:
        """Show the whole image again."""
        self.zoom, self.view_center = 1.0, None
        self.update()

    def set_markers(self, markers: Sequence[Marker]) -> None:
        self.markers = list(markers)
        self.update()

    def set_points(self, points: Sequence[Marker]) -> None:
        self.points = list(points)
        self.update()

    def set_circle(self, circle: Optional[tuple[float, float, float]]) -> None:
        self.circle = circle
        self.update()

    def set_overlay(self, overlay: Optional[QImage], matrix: Optional[np.ndarray]) -> None:
        self.overlay, self.overlay_matrix = overlay, (None if matrix is None else np.asarray(matrix, float))
        self.update()

    def set_caption(self, text: str) -> None:
        self.caption = text
        self.update()

    # ------------------------------------------------------------------ geometry
    def _center(self) -> tuple[float, float]:
        if self.view_center is not None:
            return self.view_center
        return (self.image.width() - 1) / 2, (self.image.height() - 1) / 2

    def _fit(self) -> tuple[float, float, float]:
        """(scale, x offset, y offset): widget = offset + (image coordinate + 0.5) * scale."""
        if self.image is None:
            return 1.0, 0.0, 0.0
        iw, ih = self.image.width(), self.image.height()
        s = min(self.width() / iw, self.height() / ih) * self.zoom
        cx, cy = self._center()
        return s, self.width() / 2 - (cx + 0.5) * s, self.height() / 2 - (cy + 0.5) * s

    def to_image(self, x: float, y: float) -> tuple[float, float]:
        s, ox, oy = self._fit()
        # pixel centres are at integer coordinates: widget point -> image coordinate
        return (x - ox) / s - 0.5, (y - oy) / s - 0.5

    def _set_center(self, cx: float, cy: float) -> None:
        """Keep the centre on the image, so the image can never be panned out of sight."""
        iw, ih = self.image.width(), self.image.height()
        self.view_center = (min(max(cx, -0.5), iw - 0.5), min(max(cy, -0.5), ih - 0.5))

    def zoom_at(self, x: float, y: float, factor: float) -> None:
        """Zoom by `factor` keeping the image point under widget point (x, y) where it is."""
        if self.image is None:
            return
        new = min(max(self.zoom * factor, 1.0), MAX_ZOOM)
        if new == self.zoom:
            return
        u, v = self.to_image(x, y)
        self.zoom = new
        if new == 1.0:
            self.view_center = None
        else:
            s = self._fit()[0]
            self._set_center(u - (x - self.width() / 2) / s, v - (y - self.height() / 2) / s)
        self.update()

    def wheelEvent(self, ev: QWheelEvent) -> None:
        if not self.zoomable or self.image is None:
            ev.ignore()  # let the page scroll
            return
        steps = ev.angleDelta().y() / 120.0
        if steps:
            self.zoom_at(ev.position().x(), ev.position().y(), WHEEL_STEP ** steps)
        ev.accept()

    def _emit_click(self, pos: QPointF, button: Qt.MouseButton) -> None:
        u, v = self.to_image(pos.x(), pos.y())
        if not (-0.5 <= u <= self.image.width() - 0.5 and -0.5 <= v <= self.image.height() - 0.5):
            return
        if button == Qt.MouseButton.RightButton:
            self.rightClicked.emit(u, v)
        else:
            self.clicked.emit(u, v)

    def mousePressEvent(self, ev: QMouseEvent) -> None:
        if self.image is None:
            return
        if not self.zoomable:
            self._emit_click(ev.position(), ev.button())
            return
        if ev.button() == Qt.MouseButton.RightButton:
            self.reset_view()
            self.rightClicked.emit(*self.to_image(ev.position().x(), ev.position().y()))
        elif ev.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._press, self._press_center, self._panning = ev.position(), self._center(), False

    def mouseMoveEvent(self, ev: QMouseEvent) -> None:
        if not self.zoomable or self._press is None or self.image is None:
            return
        d = ev.position() - self._press
        if not self._panning and max(abs(d.x()), abs(d.y())) < DRAG_START_PX:
            return
        self._panning = True
        if self.zoom > 1.0:
            s = self._fit()[0]
            self._set_center(self._press_center[0] - d.x() / s, self._press_center[1] - d.y() / s)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.update()

    def mouseReleaseEvent(self, ev: QMouseEvent) -> None:
        if not self.zoomable or self._press is None:
            return
        press, panned = self._press, self._panning
        self._press, self._panning = None, False
        self.unsetCursor()
        if not panned and ev.button() == Qt.MouseButton.LeftButton and self.image is not None:
            self._emit_click(press, Qt.MouseButton.LeftButton)

    # ------------------------------------------------------------------ painting
    def paintEvent(self, ev: QPaintEvent) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(COLORS["well"]))
        if self.image is None:
            p.setFont(font("display", 15))
            p.setPen(QColor(COLORS["text_faint"]))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.placeholder)
            return
        s, ox, oy = self._fit()
        # zoomed in far enough to see single pixels: draw them sharp, so a landmark can be put on the exact pixel
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, s < 3.0)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        target = QRectF(ox, oy, self.image.width() * s, self.image.height() * s)
        visible = target.intersected(QRectF(self.rect()))
        p.drawImage(target, self.image)

        def W(u: float, v: float) -> QPointF:  # image coordinate -> widget
            return QPointF(ox + (u + 0.5) * s, oy + (v + 0.5) * s)

        if self.overlay is not None and self.overlay_matrix is not None:
            M = self.overlay_matrix
            # canvas px -> image px (M), then image px -> widget
            t = QTransform(M[0, 0] * s, M[1, 0] * s, M[0, 1] * s, M[1, 1] * s,
                           ox + (M[0, 2] + 0.5) * s, oy + (M[1, 2] + 0.5) * s)
            p.save()
            p.setClipRect(target)
            p.setOpacity(self.overlay_opacity)
            p.setTransform(t)
            p.drawImage(QPointF(-0.5, -0.5), self.overlay)
            p.restore()

        if self.circle is not None:
            cx, cy, r = self.circle
            p.setPen(QPen(QColor(OVERLAY["mark"]), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(W(cx, cy), r * s, r * s)

        p.setFont(font("display", 12, QFont.Weight.DemiBold))
        n_markers = len(self.markers)
        for k, m in enumerate(self.markers + self.points):
            c = QColor(m.color)
            p.setPen(QPen(c, 3 if m.emphasis else 1.5))
            p.setBrush(c if m.filled else Qt.BrushStyle.NoBrush)
            pt = W(m.x, m.y)
            r = max(m.radius * s, 3.0) if m.radius > 0 else 4.0
            is_point = k >= n_markers
            if is_point and r > POINT_MAX_PX:
                # zoomed in: a small ring with a fine cross on the exact clicked spot
                r = POINT_MAX_PX
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(pt, r, r)
                p.setPen(QPen(c, 1))
                p.drawLine(QPointF(pt.x() - r - 4, pt.y()), QPointF(pt.x() + r + 4, pt.y()))
                p.drawLine(QPointF(pt.x(), pt.y() - r - 4), QPointF(pt.x(), pt.y() + r + 4))
            else:
                p.drawEllipse(pt, r, r)
            if m.label:  # dark halo so labels read on bright stone too
                at = pt + QPointF(r + 2, -r - 1)
                p.setPen(QColor(0, 0, 0, 200))
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    p.drawText(at + QPointF(dx, dy), m.label)
                p.setPen(QColor(OVERLAY["label"]))
                p.drawText(at, m.label)

        if self.crosshair:
            cx, cy = (self.image.width() - 1) / 2, (self.image.height() - 1) / 2
            reticle = QColor(OVERLAY["reticle"])
            reticle.setAlpha(230)
            p.setPen(QPen(reticle, 1.5))
            c = W(cx, cy)
            p.drawLine(QPointF(c.x() - 18, c.y()), QPointF(c.x() - 4, c.y()))
            p.drawLine(QPointF(c.x() + 4, c.y()), QPointF(c.x() + 18, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 18), QPointF(c.x(), c.y() - 4))
            p.drawLine(QPointF(c.x(), c.y() + 4), QPointF(c.x(), c.y() + 18))

        if self.caption:
            p.setFont(font("text", 13))
            p.fillRect(QRectF(visible.left(), visible.top(), visible.width(), 26), QColor(18, 23, 27, 210))
            p.setPen(QColor(COLORS["text"]))
            p.drawText(QRectF(visible.left() + 10, visible.top(), visible.width() - 20, 26),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.caption)

        if self.zoomable:
            hint = (f"{self.zoom:.1f}x   drag: pan   right-click: whole image" if self.zoom > 1.0
                    else "scroll to zoom")
            p.setFont(font("text", 11))
            w = p.fontMetrics().horizontalAdvance(hint) + 16
            box = QRectF(visible.left() + 6, visible.bottom() - 28, w, 22)
            p.fillRect(box, QColor(18, 23, 27, 190))
            p.setPen(QColor(COLORS["text"] if self.zoom > 1.0 else COLORS["text_faint"]))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, hint)
