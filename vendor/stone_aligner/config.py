"""
config.py - every tunable value that affects loading, registration or display.

Edit values here directly. All values below were taken from the working Workbench
(its defaults + your saved experiment.json). The names in the comments, e.g. (live_a_min),
are the Workbench widget / JSON keys, so values can be copied across 1:1.

Per-stone overrides: see STONE_OVERRIDES at the bottom. Different stone types need
different segmentation modes (brown face vs whole stone), so keep the global values for the
common case and override only what differs for a given stone.
"""
from types import SimpleNamespace

# Segmentation mode names (must match registration.py exactly)
MODE_BROWN = "Brown face (a*, L)"                 # dark-brown exposed face next to a pale rim (e.g. stone 2)
MODE_BSTAR = "Whole stone vs background (b*)"     # pale/tan stone on blue/grey substrate (e.g. stone 27)


# =============================================================================
# 1. DATA FILES
# =============================================================================
# Folder that holds all stones' files, e.g. <folder>/27.jpg, 27_overlay.png, ...  (Workbench: folder)
DEFAULT_DATASET_FOLDER = r"C:/Users/Ritha/OneDrive/Desktop/Creative_Medical/Kidney Stone Project/OpenCV experiments/pics"
FILE_REFERENCE = "{n}.jpg"                # reference microscope photo (same picture as the overlay canvas)
FILE_OVERLAY = "{n}_overlay.png"          # transparent overlay on the "canvas" pixel grid
FILE_SILHOUETTE = "{n}_silhouette.png"    # hand-drawn region mask, canvas pixel grid
FILE_COORDS = "{n}_coords.txt"            # pulse coordinates in mm
SEARCH_STONE_SUBFOLDER = True             # if files are not directly in the folder, also try <folder>/<n>/


# =============================================================================
# 2. PLAN TRANSFORM  (plan mm -> overlay canvas px)
# =============================================================================
# The plan transform is fitted automatically from the overlay circles + coords.txt (Workbench:
# "Auto-fit from overlay circles"). If that ever fails, this fallback is used; None = report an error.
PLAN_AUTOFIT = True
PLAN_AUTOFIT_TIME_LIMIT_S = 6.0           # hard time limit of the automatic fit
PLAN_FALLBACK = None                      # e.g. dict(ax=378.15, ay=745.30, px_per_mm=191.77, rot_deg=-3.68)


# =============================================================================
# 3. SCALE / CALIBRATION   (canvas -> live scale = live px/mm divided by the plan's canvas px/mm)
# =============================================================================
# "Free range search"        search SCALE_MIN..SCALE_MAX               (Workbench: scale_mode)
# "Known live px/mm"         live px/mm = KNOWN_LIVE_PX_PER_MM  +/- SCALE_TOLERANCE_PCT
# "From distance (K / d)"    live px/mm = K_CONSTANT / CAMERA_DISTANCE_MM  +/- SCALE_TOLERANCE_PCT
SCALE_MODE = "Free range search"
SCALE_MIN = 0.10                          # (s_min)   canvas->live scale lower bound
SCALE_MAX = 0.45                          # (s_max)   canvas->live scale upper bound
SCALE_STEP = 0.01                         # (s_step)  Shape coarse-search step (Free mode only)
KNOWN_LIVE_PX_PER_MM = 37.0               # (live_pxmm)
SCALE_TOLERANCE_PCT = 10.0                # (scale_tol)
CAMERA_DISTANCE_MM = 100.0                # (dist_mm)
K_CONSTANT = 3700.0                       # (K)  live px/mm = K / distance


# =============================================================================
# 4. SEGMENTATION
# =============================================================================
# --- live image mask (used by the Shape method; SIFT does not need it) -----------------------
LIVE_SEG_MODE = MODE_BSTAR                # (live_mode)
LIVE_A_MIN = 137                          # (live_a_min)  brown mode: Lab a* minimum
LIVE_L_MAX = 125                          # (live_l_max)  brown mode: Lab L maximum
LIVE_B_MIN = 0                            # (live_b_min)  b* mode: threshold, 0 = automatic (Otsu)
LIVE_INVERT = False                       # (live_invert) b* mode: stone has LOWER b* than background
LIVE_BLUR = 0.0                           # (live_blur)   Gaussian sigma
LIVE_OPEN = 3                             # (live_open)   morphological open kernel
LIVE_CLOSE = 7                            # (live_close)  morphological close kernel
LIVE_GROW = 0                             # (live_grow)   +dilate / -erode final mask, px

# --- reference mask -------------------------------------------------------------------------
# "Hand-drawn silhouette"  or  "Colour-segment reference photo"                (ref_src)
REF_SOURCE = "Hand-drawn silhouette"
REF_GROW = 0                              # (ref_grow) +dilate / -erode, canvas px (both sources)
# Settings below are used only when REF_SOURCE = "Colour-segment reference photo":
REF_SEG_MODE = MODE_BROWN                 # (ref_mode)
REF_A_MIN = 136                           # (ref_a_min)
REF_L_MAX = 135                           # (ref_l_max)
REF_B_MIN = 0                             # (ref_b_min)
REF_INVERT = False                        # (ref_invert)
REF_BLUR = 3.0                            # (ref_blur)
REF_OPEN = 9                              # (ref_open)
REF_CLOSE = 25                            # (ref_close)


# =============================================================================
# 5. REGISTRATION METHOD
# =============================================================================
# "Auto (SIFT, then shape)"  SIFT first; fall back to Shape only if SIFT grade is not accepted.
# "SIFT (texture)"  or  "Shape (mask IoU)"  to force one method.                  (method)
METHOD = "Auto (SIFT, then shape)"
AUTO_ACCEPT_SIFT_GRADES = ("STRONG", "OK")    # Auto uses SIFT when its grade is one of these

# --- SIFT (texture matching) ----------------------------------------------------------------
SIFT_CONTRAST_THRESHOLD = 0.01            # (sift_ct)
SIFT_RATIO = 0.80                         # (sift_ratio)   Lowe ratio test
SIFT_RANSAC_PX = 4.0                      # (sift_ransac)  RANSAC inlier distance, live px
SIFT_CLAHE_CLIP = 3.0                     # (sift_clahe)
SIFT_USE_REF_MASK = True                  # (sift_mask)    detect only near the reference silhouette
SIFT_MASK_DILATE_PX = 60                  # (sift_dil)     margin around that silhouette, canvas px
SIFT_MAX_SIDE = 1280                      # live image is shrunk to this many px (longest side) for matching
SIFT_EARLY_INLIERS = 60                   # stop trying more scale hints once this many inliers are found
SIFT_HINT_RATIO = 1.6                     # spacing of the scale hints tried across SCALE_MIN..SCALE_MAX

# --- Shape (outline / mask IoU) -------------------------------------------------------------
SHAPE_ANGLE_STEP = 4.0                    # (angle_step)  degrees, full 360 search
SHAPE_REFINE_METRIC = "IoU"               # (refine_metric) "IoU" | "Trimmed chamfer" | "IoU then chamfer"
SHAPE_CHAMFER_KEEP = 0.8                  # (chamfer_keep)
SHAPE_TOP_CANDIDATES = 3                  # (top_k)
SHAPE_WORK_SCALE = 0.5                    # coarse search runs on the live mask * this factor
SHAPE_UNIQUENESS_MIN = 0.07               # below this the Shape pose is flagged "ambiguous"


# =============================================================================
# 6. LIVE CAMERA
# =============================================================================
CAMERA_ENABLED = True                     # connect to the camera when the panel opens
CAMERA_INDEX = 0                          # (cam_idx)
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_PREVIEW_MS = 40                    # preview refresh interval
SAVE_CAPTURED_FRAMES = True               # save the frame used for each alignment (png)
CAPTURE_SAVE_DIR = None                   # None = the dataset folder; or a path
SHOW_TEST_CONTROLS = True                 # "Open image..." / "Resume live" helper buttons


# =============================================================================
# 7. DISPLAY  (does not change the registration result)
# =============================================================================
MAX_RENDER_SIDE = 1800                    # live image is drawn up to 3x but never beyond this many px
RENDER_UPSCALE = 3.0
DRAW_MODE = "Vector pulses (coords.txt)"  # (draw_mode) | "Warped overlay PNG" | "Both"
SHOW_NUMBERS = True                       # (show_numbers)
SHOW_CROSSHAIRS = True                    # (show_cross)
SHOW_OUTLINE = True                       # (show_outline)
SHOW_FIRING_PATH = False                  # (show_path)
OVERLAY_OPACITY = 0.7                     # (overlay_opacity) for the warped-overlay PNG
ENERGY_COLORS = {0.6: (60, 220, 60), 0.8: (0, 215, 255), 1.0: (160, 60, 255)}   # BGR by pulse energy (J)
DEFAULT_ENERGY_COLOR = (255, 255, 0)
SESSION_FILE = "last_session.json"        # remembers last dataset folder + stone number


# =============================================================================
# PER-STONE OVERRIDES
# =============================================================================
# Any setting above can be overridden for one stone. Example: stone 2 is a dark-brown face on a
# cream rim, so its live mask uses the brown mode. Keys must match the names above exactly.
STONE_OVERRIDES = {
    2: dict(LIVE_SEG_MODE=MODE_BROWN),
    # 27: dict(SCALE_MIN=0.2, SCALE_MAX=0.5),
}


def for_stone(stone_number=None):
    """Return a snapshot of all settings (UPPER_CASE names) with this stone's overrides applied."""
    base = {k: v for k, v in globals().items() if k.isupper() and k != "STONE_OVERRIDES"}
    for key, val in STONE_OVERRIDES.get(stone_number, {}).items():
        if key not in base:
            raise KeyError(f"STONE_OVERRIDES[{stone_number}] has unknown setting '{key}'")
        base[key] = val
    return SimpleNamespace(**base)
