# Stone Aligner (standalone)

Select a dataset folder -> enter a stone number -> Load Stone -> Run Auto Alignment.
The live view shows the camera; after alignment it shows the outline + planned pulses on the live
frame, and a table lists each pulse's coordinates on the live image.

    pip install -r requirements.txt
    python main.py

## Files
| file | role |
|---|---|
| `config.py` | **every tunable value** (values copied from the working Workbench / experiment.json) |
| `registration.py` | the Workbench's registration code, **byte-identical** (segmentation, plan fit, SIFT, Shape) |
| `aligner.py` | GUI-free workflow: `load_stone()` and `align()`; builds all parameters from config |
| `render.py` | draws outline/pulses on the live image (OpenCV only) |
| `camera.py` | camera wrapper |
| `widgets.py` | ImageView (zoom/pan) + background Worker thread |
| `alignment_panel.py` | the whole UI as one reusable `QWidget` (`AlignmentPanel`) |
| `main.py` | tiny window hosting the panel |

## Dataset convention (same as the Workbench)
`<folder>/<n>.jpg`, `<n>_overlay.png`, `<n>_silhouette.png`, `<n>_coords.txt`
(also accepted: the same four files inside `<folder>/<n>/`). Names are patterns in `config.py`.

## Changing settings
Edit `config.py`; restart the app. Names in comments (e.g. `(live_a_min)`) are the Workbench widget/JSON keys.
Different stone types need different settings -> use `STONE_OVERRIDES = {2: dict(LIVE_SEG_MODE=MODE_BROWN)}`.
The plan transform (A pixel, px/mm, rotation) is fitted automatically per stone; it is not a config value.

## Using it from code / a bigger dashboard
    import aligner
    stone  = aligner.load_stone(folder, 27)
    result = aligner.align(stone, live_bgr)          # AlignmentResult
    result.reliable, result.method, result.to_dict() # pulses in live pixels + the 2x3 matrix

    from alignment_panel import AlignmentPanel      # embeddable widget
    panel.alignmentFinished.connect(handler)         # handler(AlignmentResult)

Always check `result.reliable` before using the pulse positions. `False` means SIFT was weak and no
trustworthy fallback exists (the on-screen overlay is marked UNRELIABLE ALIGNMENT).

## Notes
* Helper buttons "Open image..." and "Resume live" can be hidden with `SHOW_TEST_CONTROLS = False`.
* With no camera the app still works from "Open image...". Set `CAMERA_INDEX` / `CAMERA_ENABLED`.
* Each alignment from the camera saves the frame it used (`SAVE_CAPTURED_FRAMES`).
