# Laser Dashboard 3.0

PySide6 dashboard that moves a laser fiber onto planned points on a kidney stone. The
CNC (GRBL) moves; the dashboard registers the treatment plan to the stone with the
microscope, puts the fiber on each pulse target and touches the stone (load cell). The
operator fires with the external foot pedal and presses **Next**. The dashboard is not
connected to the laser.

Design and decisions: `../Laser Dashboard 3.0 - Design and Build Plan.md`. How the code works (read this
before changing it, also meant for AI assistants): `ARCHITECTURE.md`.

## Status

All build phases (0.5 to 8) are implemented and tested against simulators, including an
end-to-end run with the real `stone_aligner` on stones 27 and 2 (simulated targets within
0.01 mm). Hardware behaviour still has to be confirmed on the machine. See
"First run on the real machine" below.

## What the treatment laptop needs

Only two things:

1. **This folder, `laser_system_2.0`**, anywhere on the laptop. It is self-contained: the
   registration engine is bundled in `vendor/stone_aligner/`, an unchanged copy of the
   stone_aligner code (see `vendor/stone_aligner/VENDORED.md`).
2. **The stone image folders**: `stone_info/` inside this folder is the default; anywhere else on the
   laptop also works (choose them on the Stone tab):
   - the **photos** folder: `<id>.jpg` reference photos (here: `stone_info/hand-drawn/hand-drawn`);
   - the **plans** folder: `<id>_pulses.csv`, `<id>_overlay.png`, `<id>_silhouette.png`,
     `<id>_coords.txt`, `summary.csv` and the Bego files (here:
     `stone_info/output_overlays_handdrawn/output_overlays_handdrawn`).
   Both are needed: the CSV is the treatment plan, and the photo, overlay and silhouette are
   what registration matches to the microscope image. They can also be one folder.

Optional: the Excel datasheets folder (laser type and TFL duration; here: `stone_info/excel`). Without it the
Treat tab shows a warning and you confirm the laser settings from the treatment sheet.

**Do not copy** `.venv` (a Python environment only works on the computer it was made on),
`laser_dashboard/.venv` (an old one that is no longer used), `sessions/`, `logs/`, `.pytest_cache/`
and `laser_dashboard.egg-info/`. If they are copied anyway, nothing breaks: the install rebuilds `.venv`.

## Files per stone (and what to remake when the pulse locations change)

The stone list on the Stone tab is built from the file names. `<id>` is the stone name (`27`, `13A`, ...);
it must be spelled the same in every file name. The code that reads them is `laser_dashboard/core/plan.py`.

| File | Folder | Needed? | What it is used for |
| --- | --- | --- | --- |
| `<id>_pulses.csv` | plans | **required** | **The treatment plan.** The pulse positions the fiber goes to, energy, firing order |
| `<id>_coords.txt` | plans | **required** | Copy of the positions that stone_aligner reads; must agree with the CSV |
| `<id>.jpg` | photos | **required** | Reference photo; registration matches it to the microscope image |
| `<id>_silhouette.png` | plans | **required** | Stone outline mask for registration; same pixel size as the overlay |
| `<id>_overlay.png` | plans | **required** | Plan drawing on the photo's canvas, shown on the live image after registration |
| any `.xlsx` (e.g. `<id>_pulses_datasheet.xlsx`) | Excel | optional | Laser type (Ho:YAG / TFL) and TFL duration per pulse |
| `<id>_pulses.gcode` | plans | optional | Only cross-checked against the CSV (warning if it differs); never run |
| `summary.csv` | plans | optional | Composition and pulse count; a different count only gives a warning |
| `<id>_annotated.png` | plans | optional | Preview picture on the Stone tab |

The Bego phantom only needs `bego_pulses.csv` and `bego_overlay.png`.

**If you change where the pulses are, remake these:**

1. **`<id>_pulses.csv`** (this is what actually moves the fiber). Keep the first line, the
   `# frame: fiducial: O=A(px ..., ...), ...; mm_per_px=...` header, unchanged as long as the photo is the
   same. Then one row per pulse with at least the columns `pulse_id, x_mm, y_mm, energy, x_px, y_px`
   (`duration, standoff, crater_mm, col, row` are also read when they are present):
   - `pulse_id` must be 1, 2, 3, ... with no gaps or repeats. This is the firing order.
   - `x_mm, y_mm` are the positions in mm from fiducial A (+X towards B, +Y up).
   - `x_px, y_px` are the same points in pixels on the overlay canvas. They have to agree with `x_mm, y_mm`
     (through A and `mm_per_px` from the header) to within 1 px, otherwise the stone is blocked with
     "CSV plan fit residual ... exceeds 1.00 px". So change both, or let the plan tool write both.
   - every pulse needs an `energy`.
2. **`<id>_coords.txt`** must have the same pulse IDs as the CSV and positions within 0.006 mm of it,
   otherwise the stone is blocked. Each line looks like
   `Pulse   1: (  1.72,   1.61) mm   0.6 J, 200 us, crater 0.32 mm`.
3. **`<id>_overlay.png`**: its circles are drawn at the old positions. The fiber does not use them (the
   targets come from the CSV), but the drawing on the live image would show the old spots, which is
   misleading. Remake it on the same canvas size.
4. **The Excel datasheet**: it is matched to a stone only when its `Raw Data` sheet is an exact copy of the
   CSV. After the CSV changes the old workbook no longer matches, and laser type / TFL duration are not
   assigned (warning). Run `Overlay-reconfig-main/scripts/process_stone.py` on the new CSV to make a new one.
   It needs the sheets `Pulses` (columns `Pulse #`, `Laser Intensity / Energy`, `Laser Type`,
   `TFL Duration`, `Crater Volume`) and `Raw Data`. The file name does not matter: the workbook is found by
   comparing its `Raw Data` sheet with the CSV.
5. Optional: `<id>_pulses.gcode`, `summary.csv` (`n_pulses`) and `<id>_annotated.png`, so they show
   no warnings and the preview is current.

The photo `<id>.jpg` and `<id>_silhouette.png` stay the same when only the pulses move (they describe the
stone, not the plan). After you copy in the new files, choose the stone on the Stone tab: the validation box
lists anything that still disagrees, and a red error stops registration and treatment until it is fixed or you override it.

## Install on the Windows laptop

1. Install **Python 3.13** from python.org (tick "Add python.exe to PATH").
2. Double-click `install_windows.bat`. It builds `.venv`, installs the tested versions
   (`requirements-lock.txt`), runs the fast tests and a simulator start, and creates
   `settings.json` from `settings.example.json`. "Installed." means it worked.
3. Open `settings.json` in Notepad and set the COM ports and camera names. Device Manager >
   Ports shows the COM numbers; unplug a device to see which is which.
4. Start `run_dashboard.bat`. With `stone_info/` inside this folder the stones are found without any
   setting. If they are somewhere else: on the **Stone** tab press **Stone folders...** and pick the
   plans folder, then the photos folder, then (optional) the Excel folder. This is saved in
   `settings.json`, so it is done once.

Start with `run_dashboard.bat` (hardware) or `run_simulator.bat` (practice, no hardware).

Instead of the button you can write the folders into `settings.json` yourself. Use forward
slashes, or double backslashes:

    "paths": {
      "reference_dir": "D:/Stones/photos",
      "plan_dir": "D:/Stones/plans",
      "excel_dir": "D:/Stones/excel"
    }

Relative paths are relative to `laser_system_2.0`. An empty `excel_dir` means "no datasheets".

**Updating stone_aligner.** If its tuning (`config.py`, `STONE_OVERRIDES`) changes, copy
`aligner.py`, `registration.py` and `config.py` from the stone_aligner project into
`vendor/stone_aligner/` again.

## Workflow (tabs, left to right)

1. **Setup**: connect CNC, load cell, microscope (640 x 480), recorder; **Home**; **Tare**.
2. **Calibration**: machine level: load-cell weight calibration and **fiber offset** (touch, fire
   one shot, **Camera to mark**, click the crater until it is under the crosshair,
   **Crosshair is on the crater**; 3 marks). Per stone, in
   the water tank, with the stone loaded: put the crosshair on it, lower to within 5 mm, press **Set up stone**.
   It does **Find surface**, **Go to focus height**, a check of the last camera scale (one move; only when it is more
   than 1 % off, `camera_setup.scale_keep_pct`, it does **Measure geometry**: CNC moves give scale and axes),
   **Capture** and **Auto** registration in one go; you check the drawing and press **Accept**. By hand, one step
   at a time, for the first stone of the day (focus the microscope at the focus height) or when it fails.
3. **Stone**: choose the stone (or the Bego phantom), check plan validation, laser
   settings (Excel datasheet when one matches the CSV), preparation notes.
4. **Register**: **Capture** a still frame, **Auto** (stone_aligner with the measured
   scale), or Landmarks / Bego disc edge; Verify; **Accept**.
5. **Treat**: **Start**, then per pulse: fiber moves and touches (it stays on the stone), fire with the pedal,
   **Next**. Previous (done pulses too), Skip, Go to #, camera view (scroll on the picture to zoom), drift
   check, first-crater check (always for Bego). **Resume from session...** continues an interrupted run.
   - **Laser is set to**: choose the setting the laser is on now (for example Ho:YAG 0.6 J) and only those
     pulses are visited. Without an Excel datasheet the plan has no laser type, so the choice is by energy only.
   - **Ink mode**: lifts the fiber 12 mm (adjustable, `treat.ink_lift_mm`) above the stone between pulses, so
     you can ink its tip. Near the top of the Z axis it lifts as far as it can and says so.
   - **Correct from crater** (once per stone, after the first pulse): fire, press it, click the centre of the
     crater, press Next. The fiber aim is corrected by how far that crater was off, for the remaining pulses and the
     next stones. The planned spots on the stone do not move.
     Use a real laser crater, not ink (ink can sit on one side of the tip), and do not jog the fiber sideways
     between the touch and the shot. Under 0.03 mm nothing is changed, up to 0.1 mm it is averaged with the
     earlier craters, above 0.5 mm it asks first (`treat.crater_*_mm`). **Undo correction** takes it back.
     Redo the fiber offset calibration only when the fiber was changed, cleaved or mounted again.
   - **Keys**: Right arrow or Space = Next (marks the pulse fired), Left arrow = Previous. If the fiber has not
     been to the current pulse yet, Next goes there first and does not mark it.
   - **Overrides**: when a check fails (crater, drift, offset, load cell, registration, plan), a box asks whether
     to stop or **Override and continue**. Overrides are written to the session. Only an unknown CNC position,
     a CNC alarm / lost connection, or missing targets cannot be overridden.
   - **Screenshot** (bottom bar, or F12, on every tab) saves the window in the session's `screenshots/`.
   - **Next stone**, **Take stone out** (Run box): see below.
   - **Start** goes on where the run of this stone stopped, also after loading another stone or Bego, registering again or
     **Finish**. **Start over** (asks first) makes all pulses pending again.
6. **Review**: pulse log, summary, export. **Diagnostics**: GRBL settings (read only),
   events; simulator fault switches. **Export** saves the session folder as one .zip.

### Switching stones

1. Treat: **Next stone**. The run ends, the fiber goes up 15 mm (`treat.swap_lift_mm`), the camera goes back over the
   spot, and the Stone tab opens.
2. Swap the stone, then load it (double-click). The Calibration tab opens.
3. Crosshair on the stone, lower to within 5 mm, **Set up stone**. The Register tab opens with the result.
4. Check the drawing, **Accept**, then Treat > **Start**.

### Taking a stone out and putting it back (test pulses on Bego)

1. Treat: **Take stone out**. If you just fired, press Next first. The fiber goes up; the plan, the fired pulses and the
   chosen laser setting are kept.
2. Put Bego in and test. Load Bego only if you want its plan; jogging and **Touch** work without it.
3. Put the stone back, in any direction. Press **Stone is back** (Stone or Treat tab): the stone is loaded and the camera
   goes over its old spot.
4. Crosshair on the stone, **Set up stone**, check the drawing, **Accept**. The Treat tab opens at the next pulse that is
   not fired yet. Nothing moves until Go or Next.

### How far the fiber rises after the touch (per laser)

Calibration > **Fiber lift**: choose the laser, fiber over Bego or a test piece, **Touch and rise**, then **Up** / **Down**
until it is straight and the load still shows contact, **Save as default**. TFL and Ho:YAG each keep their own value
(`calibration/touch/lift.json`; until one is saved `touch.backoff_mm`, 0.2 mm). In the treatment the laser type of the pulse
chooses the value. On 2026-12-29 0.2 mm was right for TFL (about 1.5 g left at every pulse) but often too little for Ho:YAG
(up to 10 g left).

### When the fiber was changed

A changed, cleaved or slipped fiber moves its tip sideways (the fiber offset) and up or down. The camera stands at a fixed
height of the **fiber** above the stone, so then the picture is out of focus and the scale is different too. Measure the
fiber offset (3 marks), then **Set up stone** again: it notices the different scale and measures it.

**Do not measure the fiber offset between stones and do not turn the focus.** The offset belongs to the machine,
not to the stone. The camera always stands 0.25 mm (fiber clearance) above the surface, so the focus stays right.

**Default offset** (Calibration > Fiber offset): the offset that worked. Saving 3 marks sets it the first time, **Set as
default** keeps the one in use, **Use default** goes back to it. New marks within 0.15 mm of it
(`camera_setup.offset_keep_mm`) do not replace it unless you say so. A change of up to 0.5 mm keeps the camera setup
and the registration, only the fiber targets move. `camera_setup.default_offset_version` is made the default once, on
the machine that measured it. Measure again only when the fiber was changed, cleaved, bumped or mounted again.

The window title shows the version (git commit) that is running, and the session manifest records it: compare it with
`git log -1` after a `git pull`, and restart the dashboard.

HOLD, Resume and Soft Reset are always at the bottom. A red status pill blocks the
actions that depend on it. A **soft reset while stopped keeps the position** (no homing); after a
reset during a finished hold, press Unlock ($X) and the position is kept too. Only a reset while
moving needs homing.

The jog pad, **Camera mode**, **Fiber mode** and **Touch** are on every tab that shows
the microscope (Setup, Calibration, Register, Treat).

## Keys

| Key | Where | Does |
| --- | --- | --- |
| Esc | anywhere | HOLD (feed hold; also cancels a jog). Resume with the button |
| Space | Treat tab | NEXT (fired). Ignored while a routine runs; types a space in the note box |
| Ctrl+1 to Ctrl+7 | anywhere | switch tab |
| W / S, A / D, R / F | every tab, "Keyboard jog" ticked | jog Y+ / Y-, X- / X+, Z+ / Z-: tap = 0.1 mm |
| Shift + key | same | tap = 1 mm |
| Alt + key | same | tap = 5 mm |
| hold the key | same | keeps moving until you let go (slow; Shift medium; Alt fast) |
| X | same | Touch (move down until the load cell feels the stone, and stop there, in contact) |

The keyboard-jog switch is one switch for the whole window: tick it on any tab and it is on for all of
them, and it stays on when you change tabs. It works wherever you clicked, except while you type in a box
(note, numbers) or a dialog is open. A tap always moves exactly its step; a held key is sent as short
pieces, so the machine stops within a fraction of a second of letting go. No key homes or moves the fiber
to a pulse. Space stays Next on the Treat tab.

Jog presses no longer pile up: while GRBL already has two jog moves queued, more presses are ignored
("Jog ignored: still moving"). If the CNC ever stops answering a command, the dashboard recovers by itself
(stops, soft-resets the controller, keeps the position when the machine was stopped). **Resync** next to
**Unlock** on the Setup tab does the same by hand. Reconnecting to a controller that was not reset keeps
the position too.

## Interface

All colours, type and the stylesheet live in `laser_dashboard/ui/theme.py`. The rules:

- **Dark cockpit.** A normal status shows a thin green edge and plain text. Amber and red
  light up the whole tile, so a problem is visible from across the room.
- **The microscope image is the brightest thing on screen.** The chrome around it is cool,
  low-colour slate, so the stone's warm tones and the overlay markers read clearly.
- **One blue action per screen** (Next, Accept registration, Load stone). Red means Hold or a
  fault, and nothing else. Quiet outlined buttons are secondary tools. Dashed buttons exist
  only in the simulator.
- **Type.** Bahnschrift (Windows' DIN face) for numbers, headings, tabs and buttons; Segoe UI
  for running text; a monospace face only for the event log and the controller settings.
- **Controls never squeeze.** Each tab's controls sit in a fixed-width column that scrolls, and
  each whole page scrolls when the window is smaller than it, so nothing is clipped on a small laptop.

## Session record

Each start creates `sessions/<date>_<HHMM>_<id>/`: `manifest.json` (settings, stone,
calibration versions, registration summary, GRBL `$$` dump), `events.jsonl` (every
command, routine and fault), `sensor.csv` (every load-cell sample), `registration.json`,
`plan_pulses.csv` (plan, live px, camera and fiber targets), `pulse_log.csv` (every
visit and outcome, touch Z and loads, laser settings, recorder frame), `run_state.json`
and `run_state_<stone>.json` (which pulses are done, one per stone), `frames/`, `screenshots/` and `recording/` (segmented video). Calibration records are
versioned under `calibration/` and never overwritten.

## First run on the real machine (only hardware can confirm these)

- **Ports**: GRBL banner and load-cell data are recognised (Setup). If the CNC does not
  answer on connect, the dashboard sends a soft reset (open item H2, DTR).
- **Homing**: `$H` completes within `motion.homing_timeout_s` (120 s); positions look right.
- **Load-cell sign** (H5): touching the stone must make the load DROP (the old system's
  rule). If it rises, the probe aborts safely ("Load rose"); report it, the touch rule
  then needs changing in `core/touch.py`.
- **Touch**: the fiber goes down until the load cell feels the stone and then **rises 0.2 mm**
  (`touch.backoff_mm`), so it still touches but is not bent. The load must still show contact: if not, it goes
  back down in 0.05 mm steps until it does. Set it per laser under Calibration > Fiber lift. Check the first touches with the force plot. If the fiber
  still presses too hard, raise the lift there or lower `touch.fast_max_feed` (120 mm/min). `touch.fast_approach` false goes back to fine steps only (slow).
- **Treatment speed**: about 2 s from Next to "fiber touching" on the simulator. On the machine the load-cell
  rate sets the descent speed (one 0.08 mm step per sample at most): a 10 Hz HX711 board descends at
  48 mm/min, an 80 Hz board at 120 mm/min or faster. If the board can do 80 Hz (RATE pin), use it and set
  `RATE_HZ` in the firmware. Other settings that cost time per pulse: `motion.clearance_mm` (2.0 mm lift
  between pulses) and `registration.drift_every_n` (a camera drift check every 10 pulses).
- **Fiber offset**: measure it (Calibration > Fiber offset) before the first treatment;
  treatment stops and asks until a measured offset exists. Marks that differ by more than 0.15 mm
  (`camera_setup.offset_accept_mm`) are questioned before saving.
- **Craters all off in the same direction**: that is the fiber offset. Press **Correct from crater** (Treat).
  Off in different directions: look at the registration, the screws or a loose fiber instead.
- **Camera**: frames are 640 x 480 and the scale is about 35-40 px/mm at the focus height.
- **Firmware** (optional): `firmware/load_sensor_v2/load_sensor_v2.ino` adds a banner and
  sequence numbers (dropped-sample detection). The old firmware still works ("LEGACY").
  Set `RATE_HZ` in the sketch to the HX711 board's rate before uploading.

## Settings

`laser_dashboard/config/defaults.json` holds every default. `settings.json` next to this
README (or `--config file`, or `LASER_DASHBOARD_CONFIG`) overrides only the keys it
contains. The Stone tab's "Stone folders..." button writes the `paths` keys into it and keeps the rest. Unknown keys and wrong types are errors. Effective settings go into every
session manifest.

## Tests

    .venv\Scripts\python -m pytest -m "not slow"     # about 10 s
    .venv\Scripts\python -m pytest                   # all, including simulator runs (about 5 min)

## Code layout

    laser_dashboard/
      app/          entry point, main window, logging
      ui/           tabs/ (7 tabs), widgets/ (live view with overlay, force plot, jog pad, status strip, hold bar)
      application/  station (workflow), routines (worker thread), probe, camera_setup,
                    registration_flow, treat, records, calibration_store, session, events, status
      services/     motion (CNC), sensor (load cell), camera + recorder, registration (stone_aligner adapter)
      drivers/      grbl, loadcell, camera, transport (serial)
      core/         models, plan (CSV/Excel/discovery), frames (coordinate chain), calibration,
                    touch, disc (Bego), run (pulse bookkeeping)
      sim/          fake_grbl, fake_loadcell, fake_camera, world (simulated bench), bench
    vendor/stone_aligner/   bundled, unchanged copy of the registration engine
    firmware/load_sensor_v2/
    tests/

Dependency rule (enforced by `tests/test_architecture.py`): ui -> application -> services ->
drivers/core. `stone_aligner` is imported from `paths.aligner_dir` (default `vendor/stone_aligner`)
and is never modified.

Tests that need the stone data look for `stone_info/` inside `laser_system_2.0` or next to it,
and are skipped when it is absent (on the laptop most of them are; that is expected).
