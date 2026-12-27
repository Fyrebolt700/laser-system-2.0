"""Register: capture a still frame, register the plan to the stone (Aligner, landmarks, or Bego disc edge),
check it, correct it with verification clicks, and accept it."""

from __future__ import annotations

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QButtonGroup, QDoubleSpinBox, QRadioButton, QVBoxLayout

from laser_dashboard.core.disc import fit_circle
from laser_dashboard.ui.tabs.base import TabBase, busy_guard
from laser_dashboard.ui.theme import COLORS, OVERLAY
from laser_dashboard.ui.widgets.controls import button, group, label, row, side_column, tab_layout
from laser_dashboard.ui.widgets.motion_panel import MotionPanel
from laser_dashboard.ui.widgets.live_view import LiveView, Marker

HELP = """Put the camera over the stone at the focus height (Calibration), then <b>Capture</b>.<br>
<b>Auto</b> runs stone_aligner with the measured scale. If it is not reliable, use <b>Landmarks</b>:
click a feature on the reference photo, then the same feature on the live frame (3 or more pairs).<br>
<b>Verify</b>: click a pulse marker, then where that point really is on the stone (moves the plan rigidly, small corrections only).<br>
<b>Bego</b>: click 6 or more points on the disc edge, set the plan rotation, then <b>Fit disc</b>.<br>
Both pictures: scroll to zoom, drag to pan, right-click for the whole picture.<br>
Nothing is used for treatment until you press <b>Accept</b>."""


class RegisterTab(TabBase):
    title = "Register"
    purpose = "Register the plan to the stone."
    planned = ("Capture still frame", "stone_aligner (Auto)", "Landmarks fallback", "Bego disc edge", "Verify and accept")

    def build(self) -> None:
        st = self.station
        outer = tab_layout(self)
        left = side_column(outer, 450)
        left.addWidget(label(HELP, name="Help"))

        b_cap = button("Capture", self._capture, "Take a still frame once the image has stopped moving")
        b_live = button("Back to live", self._live, kind="Quiet")
        b_auto = button("Auto (stone_aligner)", st.register_auto, "Register the plan to the captured frame automatically")
        left.addWidget(group("Frame", row(b_cap, b_auto), row(b_live)))

        self.modes = QButtonGroup(self)
        mode_row = []
        for i, name in enumerate(("View", "Landmarks", "Verify", "Bego edge")):
            rb = QRadioButton(name)
            self.modes.addButton(rb, i)
            mode_row.append(rb)
        self.modes.button(0).setChecked(True)
        self.modes.idClicked.connect(lambda _i: self._reset_clicks())
        left.addWidget(group("Click mode", row(*mode_row)))

        self.theta = QDoubleSpinBox()
        self.theta.setRange(-180, 180)
        self.theta.setSuffix(" deg")
        self.theta.valueChanged.connect(lambda _v: self._fit_bego(preview_only=True))
        self.theta.setToolTip("Rotation of the Bego plan on the disc")
        left.addWidget(group("Manual fits", row(button("Fit landmarks", self._fit_landmarks), button("Fit disc", self._fit_bego)),
                             row(label("Bego rotation", wrap=False), self.theta),
                             row(button("Undo last click", self._undo, kind="Quiet"),
                                 button("Clear clicks", self._reset_clicks, kind="Quiet"))))
        self.result_info = label()
        left.addWidget(group("Result", self.result_info))
        b_acc = button("Accept registration", st.accept_registration, "Use this registration for treatment", kind="Primary")
        left.addWidget(row(b_acc, button("Discard", st.clear_registration, kind="Quiet")))
        self.motion_panel = MotionPanel(self.ctx, st)
        left.addWidget(self.motion_panel)
        left.addStretch(1)
        busy_guard(st, b_cap, b_auto)

        right = QVBoxLayout()
        right.setSpacing(10)
        outer.addLayout(right, 1)
        self.live = LiveView(placeholder="Capture a frame to register", zoomable=True)
        self.live.clicked.connect(self._live_click)
        self.ref = LiveView(crosshair=False, placeholder="Reference photo (load a stone)", zoomable=True)
        self.ref.clicked.connect(self._ref_click)
        right.addWidget(self.live, 3)
        right.addWidget(self.ref, 2)

        self.ref_pts: list[tuple[float, float]] = []
        self.live_pts: list[tuple[float, float]] = []
        self.edge_pts: list[tuple[float, float]] = []
        self.verify_planned: list[tuple[float, float]] = []
        self.verify_clicked: list[tuple[float, float]] = []
        self._verify_pending: tuple[float, float] | None = None
        self.overlay_img: QImage | None = None
        self._shown = None  # the captured frame on screen

        st.frameReady.connect(self._frame)
        st.registrationChanged.connect(self.refresh)
        st.planChanged.connect(self._load_plan_images)
        self._load_plan_images()

    # ------------------------------------------------------------------ images
    def _load_plan_images(self) -> None:
        plan = self.station.plan
        self.overlay_img = None
        self.ref.set_image(None)
        if plan is None:
            return
        ov = plan.files.get("overlay")
        if ov is not None and ov.is_file():
            self.overlay_img = QImage(str(ov))
        ref = plan.files.get("reference")
        if ref is not None and ref.is_file() and self.overlay_img is not None:
            q = QImage(str(ref)).scaled(self.overlay_img.width(), self.overlay_img.height())  # reference on the canvas grid
            self.ref.set_image(q)
        elif self.overlay_img is not None:
            self.ref.set_image(self.overlay_img)
        self._reset_clicks()
        self.refresh()

    def _frame(self, f) -> None:
        if self.isVisible() and not self.live.frozen:
            self.live.set_frame(f.image)

    def _capture(self) -> None:
        self.station.capture_for_registration(lambda _o: self.refresh())

    def _show_captured(self) -> None:
        """A new captured frame (Capture here, or Set up stone on the Calibration tab): show it, still."""
        sf = self.station.reg_frame
        if sf is self._shown:
            return
        self._shown = sf
        self.live.frozen = False
        if sf is None:
            self.live.set_caption("")
            return
        self.live.set_frame(sf.frame.image)
        self.live.frozen = True
        self.live.set_caption("Captured frame (still)")

    def _live(self) -> None:
        self.live.frozen = False
        self.live.set_caption("")

    # ------------------------------------------------------------------ clicks
    def _mode(self) -> int:
        return self.modes.checkedId()

    def _reset_clicks(self) -> None:
        self.ref_pts, self.live_pts, self.edge_pts = [], [], []
        self.verify_planned, self.verify_clicked, self._verify_pending = [], [], None
        self.live.set_circle(None)
        self._draw_points()

    def _undo(self) -> None:
        m = self._mode()
        if m == 1:
            if len(self.live_pts) == len(self.ref_pts) and self.live_pts:
                self.live_pts.pop()
            elif self.ref_pts:
                self.ref_pts.pop()
        elif m == 3 and self.edge_pts:
            self.edge_pts.pop()
        elif m == 2:
            if self._verify_pending is not None:
                self._verify_pending = None
            elif self.verify_planned:
                self.verify_planned.pop()
                self.verify_clicked.pop()
        self._draw_points()

    def _ref_click(self, u: float, v: float) -> None:
        if self._mode() == 1 and len(self.ref_pts) == len(self.live_pts):
            self.ref_pts.append((u, v))
            self._draw_points()

    def _live_click(self, u: float, v: float) -> None:
        m = self._mode()
        if m == 1 and len(self.ref_pts) == len(self.live_pts) + 1:
            self.live_pts.append((u, v))
        elif m == 3:
            self.edge_pts.append((u, v))
            if len(self.edge_pts) >= 3:
                try:
                    c = fit_circle(self.edge_pts)
                    self.live.set_circle((c.cx, c.cy, c.r))
                except ValueError:
                    pass
        elif m == 2:
            if self._verify_pending is None:
                px = self.station.live_pixels()
                if not px:
                    return
                pid = min(px, key=lambda i: (px[i][0] - u) ** 2 + (px[i][1] - v) ** 2)
                self._verify_pending = px[pid]
                self.station.say(f"Pulse {pid} selected: click where it really is on the stone")
            else:
                self.verify_planned.append(self._verify_pending)
                self.verify_clicked.append((u, v))
                self._verify_pending = None
                self.station.verify(self.verify_planned, self.verify_clicked, self._verified)
        self._draw_points()

    def _verified(self) -> None:
        self.verify_planned, self.verify_clicked = [], []

    def _draw_points(self) -> None:
        live_pts = [Marker(x, y, f"L{i + 1}", OVERLAY["landmark"], 4, True) for i, (x, y) in enumerate(self.live_pts)]
        live_pts += [Marker(x, y, "", OVERLAY["mark"], 3, True) for x, y in self.edge_pts]
        if self._verify_pending is not None:
            live_pts.append(Marker(*self._verify_pending, "?", OVERLAY["label"], 8, False, True))
        self.live.set_points(live_pts)
        self.ref.set_points([Marker(x, y, f"L{i + 1}", OVERLAY["landmark"], 6, True) for i, (x, y) in enumerate(self.ref_pts)])

    # ------------------------------------------------------------------ fits
    def _fit_landmarks(self) -> None:
        if len(self.ref_pts) != len(self.live_pts) or len(self.ref_pts) < 3:
            self.station.say("Need 3 or more complete pairs (reference click, then live click)")
            return
        if self.station.register_landmarks(self.ref_pts, self.live_pts) is not None:
            self.ref_pts, self.live_pts = [], []
            self._draw_points()

    def _fit_bego(self, preview_only: bool = False) -> None:
        if len(self.edge_pts) < 3:
            if not preview_only:
                self.station.say("Click at least 3 (better 6 or more) points on the disc edge")
            return
        if self.station.plan is None or self.station.plan.mode != "bego":
            if not preview_only:
                self.station.say("Load the Bego phantom first (Stone tab)")
            return
        self.station.register_bego(self.edge_pts, self.theta.value())

    # ------------------------------------------------------------------ result
    def refresh(self) -> None:
        st = self.station
        self._show_captured()
        res = st.pending_result or st.result
        px = st.live_pixels(res) if res else {}
        done = set()
        if st.treat is not None:
            done = {i for i, r in st.treat.run.records.items() if r.outcome.value == "done"}
        crater = {p.pulse_id: (p.crater_mm or 0.3) for p in st.plan.pulses} if st.plan else {}
        s = res.scale_px_per_mm if res else 1.0
        self.live.set_markers([Marker(u, v, str(i), OVERLAY["done"] if i in done else OVERLAY["pending"], crater.get(i, 0.3) / 2 * s)
                               for i, (u, v) in px.items()])
        if res is not None and not res.method.startswith("disc-edge") and self.overlay_img is not None:
            import numpy as np
            self.live.set_overlay(self.overlay_img, np.asarray(res.matrix))
        else:
            self.live.set_overlay(None, None)
        if res is None:
            self.result_info.setText("No registration yet. Capture a frame, then run Auto or a manual fit.")
            return
        tag = "Not accepted yet" if st.pending_result is not None else "Accepted, in use"
        color = COLORS["ok"] if res.reliable else COLORS["bad"]
        sc = res.scale_check
        verdict = "Reliable" if res.reliable else ("Not reliable, used by your override" if res.overridden else
                                                      "Not reliable: check the drawing on the image")
        lines = [f"<span style='font-family:Bahnschrift; font-size:18px; color:{color}'>{verdict}</span>"
                 f"&nbsp;&nbsp;<span style='color:{COLORS['text_dim']}'>{tag}</span>",
                 f"{res.method}, grade {res.grade}, inliers {res.inliers}, residual "
                 f"{'' if res.residual_px is None else f'{res.residual_px:.2f} px'}"
                 f"{'' if res.residual_mm is None else f' ({res.residual_mm:.3f} mm)'}",
                 f"rotation {res.rotation_deg:.2f} deg, {res.scale_px_per_mm:.2f} px/mm at h {res.capture_height_mm or 0:.3f} mm"]
        if "diff_pct" in sc:
            lines.append(f"scale check {sc['diff_pct']:+.2f} % (limit {sc['limit_pct']:.1f} %)")
        if "radius_mm" in sc:
            lines.append(f"disc radius {sc['radius_mm']:.3f} mm (expected {sc['expected_mm']:.1f})")
        lines += [f"<span style='color:{COLORS['warn']}'>{n}</span>" for n in res.notes]
        self.result_info.setText("<br>".join(lines))
