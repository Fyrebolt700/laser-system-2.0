"""Per-stone camera setup and fiber-offset routines (design 6.2.2 and 6.2.1 M4).

The stone sits in a water tank and every stone needs its own focus and camera height, so
the camera geometry (G), the scale s(h) and the surface height are measured for each stone,
with the CNC as the ruler. The fiber offset o is machine-level (fiber mount unchanged, set
with the height gauge) and checked with the old method: fire a mark, put the crosshair on it.

All functions run on the routine thread and use only the services' blocking APIs.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Callable, Optional

import numpy as np

from laser_dashboard.application.probe import probe
from laser_dashboard.application.routines import CancelToken
from laser_dashboard.core import calibration as calib
from laser_dashboard.core import frames
from laser_dashboard.core.models import CameraSetting, Pose, ProbeResult, StationaryFrame
from laser_dashboard.services.image_match import match_similarity

Progress = Callable[[str], None]


class SetupError(RuntimeError):
    pass


class PictureError(SetupError):
    """The moves worked, but the pictures do not give a good enough scale."""


def goto_xy(motion, x: float, y: float, z: Optional[float] = None) -> None:
    """XY move with the final approach from -X/-Y (backlash), at the current (or given) Z."""
    a = motion.s.approach_mm
    if z is not None:
        r = motion.move_to(z=z, feed=motion.s.z_feed)
        if not r.ok:
            raise SetupError(f"Z move failed: {r.reason}")
    for args in ((x - a, y - a, motion.s.travel_feed), (x, y, motion.s.approach_feed)):
        r = motion.move_to(x=args[0], y=args[1], feed=args[2])
        if not r.ok:
            raise SetupError(f"Move failed: {r.reason}")


def capture(camera, motion, height: Optional[float] = None) -> StationaryFrame:
    sf, why = camera.capture_stationary(motion, height)
    if sf is None:
        raise SetupError(f"Capture failed: {why}")
    return sf


# ----------------------------------------------------------------------------- step 1: find the surface


@dataclass
class SurfaceResult:
    camera_xy: tuple[float, float]
    fiber_xy: tuple[float, float]
    z_surface: float
    probe: ProbeResult


def find_surface(motion, sensor, touch, offset, token: CancelToken, progress: Progress,
                 lift_mm: float) -> SurfaceResult:
    """The camera is over a point on the stone. Put the fiber there, probe, then return the camera.

    The operator first lowers the carriage to within `touch.surface_travel_mm` of the stone.
    """
    p = motion.fresh_pose()
    if p is None:
        raise SetupError("No position report")
    cam_xy = (p.x, p.y)
    fx, fy = frames.fiber_target_xy(offset, cam_xy)
    progress("Moving the fiber over the point under the crosshair")
    goto_xy(motion, fx, fy)
    res = probe(motion, sensor, touch, token, progress, max_travel_mm=max(touch.max_travel_mm, touch.surface_travel_mm))
    if not res.touched:
        motion.move_to(z=p.z, feed=motion.s.z_feed)
        goto_xy(motion, *cam_xy)
        raise SetupError(f"Surface not found: {res.message}")
    z_s = res.z_touch  # every surface height is where the touch was felt; the fiber then rises a little
    progress(f"Surface at Z {z_s:.3f}. Lifting and returning the camera")
    r = motion.move_to(z=z_s + lift_mm, feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Lift failed: {r.reason}")
    goto_xy(motion, *cam_xy)
    return SurfaceResult(cam_xy, (fx, fy), z_s, res)


def go_to_focus_height(motion, z_surface: float, clearance: float) -> float:
    z = z_surface + clearance
    r = motion.move_to(z=z, feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Move to focus height failed: {r.reason}")
    return z


# ----------------------------------------------------------------------------- step 3: geometry


@dataclass
class GeometryMeasurement:
    g: tuple[tuple[float, float], tuple[float, float]]
    s_ref: float
    h_ref: float
    dsdh: float
    rms_px: float
    min_peak: float
    angle_between_deg: float
    aspect: float
    sharpness: float
    s_upper: float
    detail: list[str] = field(default_factory=list)
    lean: tuple[float, float] = (0.0, 0.0)
    slope_from: str = ""


def _shift_set(camera, motion, centre: tuple[float, float], step: float, token: CancelToken, progress: Progress,
               height: float) -> tuple[list, list, list, StationaryFrame]:
    goto_xy(motion, *centre)
    ref = capture(camera, motion, height)
    g_ref = calib.to_gray(ref.frame.image)
    moves, shifts, peaks = [], [], []
    for dx, dy in ((step, 0.0), (0.0, step), (-step, 0.0), (0.0, -step)):
        token.check()
        goto_xy(motion, centre[0] + dx, centre[1] + dy)
        sf = capture(camera, motion, height)
        actual = (sf.pose.x - ref.pose.x, sf.pose.y - ref.pose.y)  # commanded and reported agree; use reported
        sx, sy, pk = calib.estimate_shift(g_ref, calib.to_gray(sf.frame.image))
        moves.append(actual)
        shifts.append((sx, sy))
        peaks.append(pk)
        progress(f"Move {dx:+.2f}, {dy:+.2f} mm -> image shift {sx:+.1f}, {sy:+.1f} px (peak {pk:.2f})")
    goto_xy(motion, *centre)
    return moves, shifts, peaks, ref


MISFIT_MAX_PCT = 0.4  # the pictures of all heights must agree this well
LEAN_MAX = 0.3  # mm per mm: about 17 degrees


def measure_heights(motion, camera, cs_settings, a_ref, h_ref: float, token: CancelToken,
                    progress: Progress) -> calib.HeightResult:
    """How the picture changes with Z: pictures at the focus height and at two heights above it, same XY.

    The heights are reached going down (Z backlash), ending at the focus height again."""
    p = motion.fresh_pose()
    if p is None:
        raise SetupError("No position report")
    span = cs_settings.height_span_mm
    if p.z <= 0:  # GRBL machine space is negative from the home switch: never into the Z limit
        span = min(span, -0.2 - p.z)
    if span < 0.5:
        raise PictureError("No room above the focus height")
    progress(f"Comparing pictures up to {span:.1f} mm higher")
    shots = []
    try:
        for dz in (span + 0.1, span, span / 2, 0.0):
            token.check()
            r = motion.move_to(z=p.z + dz, feed=motion.s.z_feed)
            if not r.ok:
                raise SetupError(f"Z move failed: {r.reason}")
            if dz > span:
                continue  # only so that the first height is reached going down too
            shots.append(capture(camera, motion, h_ref + dz))
    finally:
        if not token.cancelled:
            motion.move_to(z=p.z, feed=motion.s.z_feed)
    low = shots[-1]
    dzs, maps = [], []
    for sf in shots[:-1]:
        m = match_similarity(low.frame.image, sf.frame.image)
        if m is not None:
            dzs.append(sf.pose.z - low.pose.z)
            maps.append(m.M)
    if len(maps) < 2:
        raise PictureError("The pictures at different heights could not be matched")
    try:
        res = calib.heights_from_pictures(dzs, maps, frames.reference_pixel(low.frame.width, low.frame.height), a_ref)
    except ValueError as exc:
        raise PictureError(str(exc)) from exc
    if res.misfit_pct > MISFIT_MAX_PCT or np.hypot(*res.lean) > LEAN_MAX:
        raise PictureError(f"The heights do not agree ({res.misfit_pct:.2f} %, lean {np.hypot(*res.lean):.2f} mm per mm)")
    return res


def _with_heights(geo: GeometryMeasurement, hr: calib.HeightResult) -> GeometryMeasurement:
    dsdh = -geo.s_ref / hr.distance_mm
    text = (f"ds/dh = {dsdh:.3f} px/mm per mm (camera distance {hr.distance_mm:.1f} mm), "
            f"camera lean {np.hypot(*hr.lean):.3f} mm per mm, from pictures at 3 heights")
    return replace(geo, dsdh=dsdh, lean=hr.lean, slope_from="pictures", detail=geo.detail + [text])


def measure_geometry(motion, camera, cs_settings, z_surface: float, token: CancelToken, progress: Progress,
                     dsdh: Optional[float] = None) -> GeometryMeasurement:
    """At the focus height: known CNC moves -> image shifts -> G and s; then pictures higher up for ds/dh and the
    camera lean. When those cannot be matched: `dsdh` of earlier setups, else a second set of moves higher up."""
    p = motion.fresh_pose()
    if p is None:
        raise SetupError("No position report")
    centre = (p.x, p.y)
    h_ref = p.z - z_surface
    step = cs_settings.geometry_step_mm
    moves, shifts, peaks, ref = _shift_set(camera, motion, centre, step, token, progress, h_ref)
    geo = calib.geometry_from_shifts(moves, shifts, peaks)
    detail = [f"s = {geo.s:.3f} px/mm at h = {h_ref:.3f} mm, rms {geo.rms_px:.3f} px, min peak {geo.min_peak:.2f}"]
    if geo.min_peak < cs_settings.min_peak:
        raise PictureError(f"Image match too weak (peak {geo.min_peak:.2f} < {cs_settings.min_peak}). "
                         "Put the crosshair on textured stone and check the focus")
    if geo.rms_px > cs_settings.max_rms_px:
        raise PictureError(f"Geometry fit residual {geo.rms_px:.2f} px exceeds {cs_settings.max_rms_px} px")
    sharp = calib.sharpness(ref.frame.image)

    flat = GeometryMeasurement(geo.g, geo.s, h_ref, 0.0, geo.rms_px, geo.min_peak, geo.angle_between_deg,
                               geo.aspect, sharp, geo.s, detail)
    try:
        return _with_heights(flat, measure_heights(motion, camera, cs_settings, np.asarray(geo.g) / geo.s, h_ref, token, progress))
    except PictureError as exc:
        detail.append(f"heights not compared: {exc}")
        progress(detail[-1])

    if dsdh is not None:
        detail[0] += f" (ds/dh = {dsdh:.3f} px/mm per mm, from earlier setups)"
        return GeometryMeasurement(geo.g, geo.s, h_ref, dsdh, geo.rms_px, geo.min_peak, geo.angle_between_deg,
                                   geo.aspect, sharp, geo.s, detail)

    dz = cs_settings.geometry_dz_mm
    progress(f"Measuring scale {dz:.2f} mm higher (for parallax)")
    r = motion.move_to(z=p.z + dz, feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Z move failed: {r.reason}")
    m2, s2, k2, _ = _shift_set(camera, motion, centre, step, token, progress, h_ref + dz)
    geo2 = calib.geometry_from_shifts(m2, s2, k2)
    r = motion.move_to(z=p.z, feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Z move failed: {r.reason}")
    dsdh = (geo2.s - geo.s) / dz
    detail.append(f"s = {geo2.s:.3f} px/mm at h = {h_ref + dz:.3f} mm -> ds/dh = {dsdh:.3f} px/mm per mm")
    if dsdh > 0:
        detail.append("Warning: scale grew with height (expected to shrink). Check the moves and focus")
    return GeometryMeasurement(geo.g, geo.s, h_ref, dsdh, geo.rms_px, geo.min_peak, geo.angle_between_deg,
                               geo.aspect, sharp, geo2.s, detail)


def _from_last(last: CameraSetting, h: float, dsdh: float, sharpness: float, text: str) -> GeometryMeasurement:
    s = last.scale(h)
    return GeometryMeasurement(last.g, s, h, dsdh, last.geometry_rms_px or 0.0, 0.0, 90.0, 1.0, sharpness, s,
                               [f"s = {s:.3f} px/mm at h = {h:.3f} mm, {text}"], last.lean, last.slope_from)


def check_scale(motion, camera, cs_settings, last: CameraSetting, z_surface: float, token: CancelToken,
                progress: Progress) -> GeometryMeasurement:
    """Does the camera scale of the last setup still hold? One diagonal move and two pictures.

    The scale belongs to the camera, not to the stone: at the same height above the surface with the focus not
    turned it stays the same (30.7 to 31.4 px/mm over all setups of 2026-12-26 and 27). When the picture moves as the
    last scale predicts, that one is kept. Raises PictureError when it does not, or cannot be told."""
    p = motion.fresh_pose()
    if p is None:
        raise SetupError("No position report")
    h, step = p.z - z_surface, cs_settings.geometry_step_mm
    progress("Checking the camera scale of the last setup")
    goto_xy(motion, p.x, p.y)
    ref = capture(camera, motion, h)
    goto_xy(motion, p.x + step, p.y + step)
    sf = capture(camera, motion, h)
    goto_xy(motion, p.x, p.y)
    sx, sy, peak = calib.estimate_shift(calib.to_gray(ref.frame.image), calib.to_gray(sf.frame.image))
    if peak < cs_settings.min_peak:
        raise PictureError(f"Image match too weak to check the last scale (peak {peak:.2f} < {cs_settings.min_peak})")
    moved = np.array([sf.pose.x - ref.pose.x, sf.pose.y - ref.pose.y])
    expected = -np.linalg.inv(frames.a_matrix(last, h)) @ moved
    off = 100.0 * float(np.hypot(sx - expected[0], sy - expected[1]) / np.hypot(*expected))
    if off > cs_settings.scale_keep_pct:
        raise PictureError(f"The last scale is {off:.1f} % off (limit {cs_settings.scale_keep_pct:.1f} %)")
    return _from_last(last, h, last.dsdh, calib.sharpness(ref.frame.image), f"kept from the last setup (checked: {off:.1f} % off)")


@dataclass
class StoneSetup:
    surface: SurfaceResult
    geometry: GeometryMeasurement
    reused: str  # why the axes and scale of the last setup are used ("" = measured on this stone)
    frame: StationaryFrame
    kept: bool = False  # the last setup's scale was checked on this stone and still holds


def setup_stone(motion, sensor, camera, settings, offset, last: Optional[CameraSetting], dsdh: Optional[float],
                token: CancelToken, progress: Progress) -> StoneSetup:
    """The whole setup of a stone in one go: find the surface under the crosshair, go to the focus height, check the
    camera scale of the last setup (measure it when it does not hold), take the picture for the registration.

    The focus of the microscope is not touched: the camera stands at the same height above every stone. When the
    pictures do not give a good scale twice, the axes and scale of the last setup (`last`) are used: the same
    camera at the same height."""
    surf = find_surface(motion, sensor, settings.touch, offset, token, progress, lift_mm=settings.motion.clearance_mm)
    token.check()
    progress("Going to the focus height")
    go_to_focus_height(motion, surf.z_surface, settings.camera_setup.fiber_clearance_mm)
    geo, reused, kept = None, "", False
    if last is not None and last.slope_from == "pictures":
        try:
            geo, kept = check_scale(motion, camera, settings.camera_setup, last, surf.z_surface, token, progress), True
        except PictureError as exc:
            progress(f"{exc}: measuring it")
            goto_xy(motion, *surf.camera_xy)
    for attempt in (1, 2) if geo is None else ():
        token.check()
        progress("Measuring the camera scale" + (" again" if attempt == 2 else ""))
        try:
            geo, reused = measure_geometry(motion, camera, settings.camera_setup, surf.z_surface, token, progress, dsdh), ""
            break
        except PictureError as exc:
            reused = str(exc)
            # the measurement may have stopped away from the stone point it started at
            goto_xy(motion, *surf.camera_xy)
    token.check()
    frame = capture(camera, motion, motion.fresh_pose().z - surf.z_surface)
    if geo is None:
        if last is None:
            raise SetupError(f"{reused}. Focus the microscope, then try again")
        h = settings.camera_setup.fiber_clearance_mm
        geo = replace(_from_last(last, h, last.dsdh if dsdh is None else dsdh, calib.sharpness(frame.frame.image),
                                 f"reused from {last.version}"), lean=(0.0, 0.0), slope_from="")
        try:
            geo = _with_heights(geo, measure_heights(motion, camera, settings.camera_setup, np.asarray(geo.g) / geo.s_ref, h,
                                                     token, progress))
        except PictureError as exc:
            geo.detail.append(f"heights not compared: {exc}")
        else:
            frame = capture(camera, motion, motion.fresh_pose().z - surf.z_surface)
    return StoneSetup(surf, geo, reused, frame, kept)


def lift_for_swap(motion, lift_mm: float, camera_xy: Optional[tuple[float, float]], token: CancelToken) -> float:
    """Fiber up, out of the way of the hands, then the camera over the point where the last stone was. Never down."""
    p = motion.fresh_pose()
    if p is None:
        raise SetupError("No position report")
    z_up = p.z + lift_mm
    if p.z <= 0:  # GRBL machine space is negative from the home switch: never lift into the Z limit
        z_up = max(p.z, min(z_up, -0.1))
    r = motion.move_to(z=z_up, feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Lift failed: {r.reason}")
    token.check()
    if camera_xy is not None:
        goto_xy(motion, *camera_xy)
    return z_up


def camera_over_spot(motion, xy: tuple[float, float], z_near: float, lift_mm: float, token: CancelToken) -> None:
    """The stone was put back: up, the camera over the point where its surface was found, then down to `z_near`."""
    p = motion.fresh_pose()
    if p is None:
        raise SetupError("No position report")
    z_up = max(p.z, z_near + lift_mm)
    if p.z <= 0:  # GRBL machine space is negative from the home switch: never lift into the Z limit
        z_up = max(p.z, min(z_up, -0.1))
    r = motion.move_to(z=z_up, feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Lift failed: {r.reason}")
    token.check()
    goto_xy(motion, *xy)
    token.check()
    r = motion.move_to(z=z_near, feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Lowering failed: {r.reason}")


def make_camera_setting(geo: GeometryMeasurement, offset: tuple[float, float], z_surface: float, camera_name: str,
                        offset_record: Optional[dict]) -> CameraSetting:
    return CameraSetting(
        g=geo.g, s_ref=geo.s_ref, h_ref=geo.h_ref, dsdh=geo.dsdh, offset=tuple(offset), z_surface=z_surface,
        camera_name=camera_name, created=datetime.now().isoformat(timespec="seconds"),
        offset_marks=len(offset_record.get("marks", [])) if offset_record else 0,
        offset_spread_mm=offset_record.get("spread_mm") if offset_record else None,
        geometry_rms_px=geo.rms_px, sharpness=geo.sharpness, lean=geo.lean, slope_from=geo.slope_from)


# ----------------------------------------------------------------------------- fiber offset (old mark -> crosshair)


@dataclass
class MarkShot:
    """Fiber was touching at `fiber_pose` when the operator fired (external foot pedal)."""

    fiber_pose: Pose
    camera_xy_predicted: tuple[float, float]  # where the camera should see the mark with the current offset
    z_surface: Optional[float] = None  # where the touch was felt (the fiber then rose a little)


def prepare_mark(motion, sensor, touch, offset, token: CancelToken, progress: Progress) -> MarkShot:
    """Camera is over a clean spot of the test piece: put the fiber there and touch. The operator then fires."""
    p = motion.fresh_pose()
    if p is None:
        raise SetupError("No position report")
    fx, fy = frames.fiber_target_xy(offset, (p.x, p.y))
    goto_xy(motion, fx, fy)
    res = probe(motion, sensor, touch, token, progress)
    if not res.touched:
        raise SetupError(f"Touch failed: {res.message}")
    fp = motion.fresh_pose()
    progress("Fiber touching. Fire one shot with the foot pedal, then press 'Look at mark'")
    return MarkShot(fp, (p.x, p.y), res.z_touch)


def camera_to_mark(motion, shot: MarkShot, z_camera: float, clearance: float) -> None:
    """Lift clear, move the camera to where the current offset predicts the mark, lower to the focus height.

    The prediction is only as good as the offset in use (that is what is being measured), so the operator
    then centres the crosshair on the crater with the jog pad (or by clicking it) and records it."""
    r = motion.move_to(z=max(z_camera, shot.fiber_pose.z + clearance), feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Lift failed: {r.reason}")
    goto_xy(motion, *shot.camera_xy_predicted)
    r = motion.move_to(z=z_camera, feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Move to the focus height failed: {r.reason}")


def crosshair_mark(shot: MarkShot, camera_pose: Pose) -> dict:
    """The operator put the crosshair on the crater: o = fiber position at the shot - camera position now.

    Needs no camera scale or axes (the old system's method), so it is exact up to how well the crosshair
    is centred. `predicted_error_mm` is how far off the offset in use was (where the camera went first)."""
    cam = (camera_pose.x, camera_pose.y)
    o = (shot.fiber_pose.x - cam[0], shot.fiber_pose.y - cam[1])
    err = float(np.hypot(cam[0] - shot.camera_xy_predicted[0], cam[1] - shot.camera_xy_predicted[1]))
    return {"fiber_pose": shot.fiber_pose.as_tuple(), "camera_over_mark": [float(cam[0]), float(cam[1])],
            "view_pose": camera_pose.as_tuple(), "method": "crosshair", "offset": [float(o[0]), float(o[1])],
            "predicted_error_mm": err}


def approach_again(motion, lift_mm: float = 0.0) -> None:
    """Arrive at the present XY again from -X/-Y, like every treatment move (backlash). Same XYZ afterwards."""
    p = motion.fresh_pose()
    if p is None:
        raise SetupError("No position report")
    z_up = p.z + lift_mm
    if p.z <= 0:  # GRBL machine space is negative from the home switch: never lift into the Z limit
        z_up = max(p.z, min(z_up, -0.1))
    goto_xy(motion, p.x, p.y, z=z_up if z_up > p.z else None)
    if z_up > p.z:
        r = motion.move_to(z=p.z, feed=motion.s.z_feed)
        if not r.ok:
            raise SetupError(f"Lowering failed: {r.reason}")


def touch_mark(motion, sensor, touch, offset, token: CancelToken, progress: Progress) -> MarkShot:
    """Touch straight down WHERE THE FIBER IS NOW, for a mark the operator then fires.

    Unlike prepare_mark this never moves the fiber by an offset that is not measured yet, so the
    operator decides where it touches. `offset` (the best estimate so far) only predicts where the
    camera will find the crater.

    The operator jogged here from any side, but the treatment always arrives from -X/-Y. So the spot is
    approached again that way first (a little higher): otherwise the slack of the screws ends up in the offset."""
    approach_again(motion, lift_mm=touch.start_above_mm)
    token.check()
    res = probe(motion, sensor, touch, token, progress)
    if not res.touched:
        raise SetupError(f"Touch failed: {res.message}")
    fp = motion.fresh_pose()
    if fp is None:
        raise SetupError("No position report")
    progress("Fiber touching. Fire one shot with the foot pedal, then press 'Camera to mark'")
    return MarkShot(fp, (fp.x - offset[0], fp.y - offset[1]), res.z_touch)


def look_at_mark(motion, camera, shot: MarkShot, z_camera: float) -> StationaryFrame:
    """Lift, move the camera to where the mark should be, and capture."""
    r = motion.move_to(z=max(z_camera, shot.fiber_pose.z + 0.5), feed=motion.s.z_feed)
    if not r.ok:
        raise SetupError(f"Lift failed: {r.reason}")
    goto_xy(motion, *shot.camera_xy_predicted, z=z_camera)
    return capture(camera, motion)


def mark_offset(cs_like: CameraSetting, shot: MarkShot, view: StationaryFrame, z_surface: float,
                clicked_px: tuple[float, float]) -> dict:
    """The operator clicked the crater centre. o = fiber position at the mark - camera position over the mark."""
    h = view.pose.z - z_surface
    cam_over_mark = frames.camera_target(cs_like, (view.pose.x, view.pose.y), h, clicked_px)
    o = (shot.fiber_pose.x - float(cam_over_mark[0]), shot.fiber_pose.y - float(cam_over_mark[1]))
    return {"fiber_pose": shot.fiber_pose.as_tuple(), "camera_over_mark": [float(v) for v in cam_over_mark],
            "clicked_px": list(clicked_px), "view_pose": view.pose.as_tuple(), "h_mm": h, "offset": list(o)}


def offset_summary(marks: list[dict]) -> calib.OffsetStats:
    return calib.offset_from_marks([m["fiber_pose"][:2] for m in marks], [m["camera_over_mark"] for m in marks])


def default_geometry_setting(offset, z_surface: float, s_guess: float = 37.0) -> CameraSetting:
    """A provisional setting for the offset routine before geometry is measured (flip Y, scale guess)."""
    return CameraSetting(g=((1.0, 0.0), (0.0, -1.0)), s_ref=s_guess, h_ref=0.25, dsdh=0.0, offset=tuple(offset),
                         z_surface=z_surface)


def sharpness_of(frame_img) -> float:
    return calib.sharpness(np.asarray(frame_img))
