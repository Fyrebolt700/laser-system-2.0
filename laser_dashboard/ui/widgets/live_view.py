"""Image view used for the live microscope and the reference photo.

Shows a BGR numpy frame (or a QImage), a crosshair at the reference pixel, pulse markers,
clicked points, an optional circle and an optional overlay image drawn through a 2x3
affine (overlay canvas px -> image px). Clicks are reported in image pixels.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QMouseEvent, QPainter, QPaintEvent, QPen, QTransform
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


class LiveView(QWidget):
    clicked = Signal(float, float)
    rightClicked = Signal(float, float)

    def __init__(self, parent: QWidget | None = None, crosshair: bool = True, placeholder: str = "No image"):
        super().__init__(parent)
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
        self.image = bgr_to_qimage(img)
        self.update()

    def set_image(self, qimg: Optional[QImage]) -> None:
        self.image = qimg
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
    def _fit(self) -> tuple[float, float, float]:
        if self.image is None:
            return 1.0, 0.0, 0.0
        iw, ih = self.image.width(), self.image.height()
        s = min(self.width() / iw, self.height() / ih)
        ox = (self.width() - iw * s) / 2
        oy = (self.height() - ih * s) / 2
        return s, ox, oy

    def to_image(self, x: float, y: float) -> tuple[float, float]:
        s, ox, oy = self._fit()
        # pixel centres are at integer coordinates: widget point -> image coordinate
        return (x - ox) / s - 0.5, (y - oy) / s - 0.5

    def mousePressEvent(self, ev: QMouseEvent) -> None:
        if self.image is None:
            return
        u, v = self.to_image(ev.position().x(), ev.position().y())
        if not (-0.5 <= u <= self.image.width() - 0.5 and -0.5 <= v <= self.image.height() - 0.5):
            return
        if ev.button() == Qt.MouseButton.RightButton:
            self.rightClicked.emit(u, v)
        else:
            self.clicked.emit(u, v)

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
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        target = QRectF(ox, oy, self.image.width() * s, self.image.height() * s)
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
        for m in self.markers + self.points:
            c = QColor(m.color)
            p.setPen(QPen(c, 3 if m.emphasis else 1.5))
            p.setBrush(c if m.filled else Qt.BrushStyle.NoBrush)
            pt = W(m.x, m.y)
            r = max(m.radius * s, 3.0) if m.radius > 0 else 4.0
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
            p.fillRect(QRectF(target.left(), target.top(), target.width(), 26), QColor(18, 23, 27, 210))
            p.setPen(QColor(COLORS["text"]))
            p.drawText(QRectF(target.left() + 10, target.top(), target.width() - 20, 26),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.caption)
