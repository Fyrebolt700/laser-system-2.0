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
2. **The stone image folders**, anywhere on the laptop:
   - the **photos** folder: `<id>.jpg` reference photos (here: `stone_info/hand-drawn/hand-drawn`);
   - the **plans** folder: `<id>_pulses.csv`, `<id>_overlay.png`, `<id>_silhouette.png`,
     `<id>_coords.txt`, `summary.csv` and the Bego files (here:
     `stone_info/output_overlays_handdrawn/output_overlays_handdrawn`).
   Both are needed: the CSV is the treatment plan, and the photo, overlay and silhouette are
   what registration matches to the microscope image. They can also be one folder.

Optional: the Excel datasheets folder (laser type and TFL duration). Without it the
Treat tab shows a warning and you confirm the laser settings from the treatment sheet.

**Do not copy** `.venv` (a Python environment only works on the computer it was made on),
`laser_dashboard/.venv` (an old one that is no longer used), `sessions/`, `logs/`, `.pytest_cache/`
and `laser_dashboard.egg-info/`. If they are copied anyway, nothing breaks: the install rebuilds `.venv`.

## Install on the Windows laptop

1. Install **Python 3.13** from python.org (tick "Add python.exe to PATH").
2. Double-click `install_windows.bat`. It builds `.venv`, installs the tested versions
   (`requirements-lock.txt`), runs the fast tests and a simulator start, and creates
   `settings.json` from `settings.example.json`. "Installed." means it worked.
3. Open `settings.json` in Notepad and set the COM ports and camera names. Device Manager >
   Ports shows the COM numbers; unplug a device to see which is which.
4. Start `run_dashboard.bat`. On the **Stone** tab press **Stone folders...** and pick the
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
   one shot, **Camera to mark**, centre the crosshair on the crater with the jog pad or a click,
   **Crosshair is on the crater**; 3 marks). Per stone, in
   the water tank: **Find surface**, **Go to focus height** (focus the microscope),
   **Measure geometry** (CNC moves give scale, axes and parallax).
3. **Stone**: choose the stone (or the Bego phantom), check plan validation, laser
   settings (Excel datasheet when one matches the CSV), preparation notes.
4. **Register**: **Capture** a still frame, **Auto** (stone_aligner with the measured
   scale), or Landmarks / Bego disc edge; Verify; **Accept**.
5. **Treat**: **Start**, then per pulse: fiber moves and touches, fire with the pedal,
   **Next**. Previous (done pulses too), Skip, Go to #, camera view, drift check,
   first-crater check (always for Bego). **Resume from session...** continues an interrupted run.
6. **Review**: pulse log, summary, export. **Diagnostics**: GRBL settings (read only),
   events; simulator fault switches. **Export** saves the session folder as one .zip.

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
| X | same | Touch (move down until the load cell feels the stone, then back off) |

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
(for Resume), `frames/` and `recording/` (segmented video). Calibration records are
versioned under `calibration/` and never overwritten.

## First run on the real machine (only hardware can confirm these)

- **Ports**: GRBL banner and load-cell data are recognised (Setup). If the CNC does not
  answer on connect, the dashboard sends a soft reset (open item H2, DTR).
- **Homing**: `$H` completes within `motion.homing_timeout_s` (120 s); positions look right.
- **Load-cell sign** (H5): touching the stone must make the load DROP (the old system's
  rule). If it rises, the probe aborts safely ("Load rose"); report it, the touch rule
  then needs changing in `core/touch.py`.
- **Touch back-off** (M3): after a probe the fiber touches but is not bent. Tune
  `touch.backoff_mm` (0.04) and `touch.contact_min_g` (0.3) with the force plot.
- **Water**: tare and baseline with the fiber at the start height; the still-image check
  waits for ripples (`camera_setup.image_still_threshold`, 1.0; camera noise is ignored). If a
  capture still reports "not still", the message gives the measured movement: raise the limit a little.
- **Fast touch** (`touch.fast_approach`): the probe descends continuously, watching every load
  sample, then confirms with fine steps. Check the first touches with the force plot; set
  `fast_approach` to false to go back to stepping only.
- **Fiber offset**: measure it (Calibration > Fiber offset) before the first treatment;
  treatment is blocked until a measured offset exists.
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

Tests that need the stone data look for `stone_info/` next to `laser_system_2.0` or inside it,
and are skipped when it is absent (on the laptop most of them are; that is expected).
