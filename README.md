# Laser Dashboard 3.0

PySide6 dashboard that moves a laser fiber onto planned points on a kidney stone. The
CNC (GRBL) moves; the dashboard registers the treatment plan to the stone with the
microscope, puts the fiber on each pulse target and touches the stone (load cell). The
operator fires with the external foot pedal and presses **Next**. The dashboard is not
connected to the laser.

Design and decisions: `../Laser Dashboard 3.0 - Design and Build Plan.md`.

## Status

All build phases (0.5 to 8) are implemented and tested against simulators, including an
end-to-end run with the real `stone_aligner` on stones 27 and 2 (simulated targets within
0.01 mm). Hardware behaviour still has to be confirmed on the machine. See
"First run on the real machine" below.

## Folder layout (copy the whole `rithanya` folder to the treatment laptop)

    rithanya/
      laser_system_2.0/          this program (install here)
      stone_info/                photos, overlays, CSV plans (paths.reference_dir, paths.plan_dir)
      stone_aligner/             registration engine, used unchanged (paths.aligner_dir)
      Overlay-reconfig-main/     Excel datasheets (paths.excel_dir, optional)

Relative paths in the settings are relative to `laser_system_2.0`, wherever it is started from.
The defaults (`laser_dashboard/config/defaults.json`, section `paths`) point into the nested
folders as they are on this computer (for example `../stone_aligner/stone_aligner`). If the
folders are arranged differently on the laptop, set `paths` in `settings.json`.

## Install on the Windows laptop

1. Install **Python 3.13** from python.org (tick "Add python.exe to PATH").
2. Double-click `install_windows.bat`. It creates `.venv`, installs the tested versions
   (`requirements-lock.txt`), runs the fast tests and a simulator start. "Installed." = OK.
3. Copy `settings.example.json` to `settings.json` and set the COM ports and camera names
   (Device Manager > Ports shows the COM numbers; unplug a device to see which is which).

Start with `run_dashboard.bat` (hardware) or `run_simulator.bat` (practice, no hardware).

## Workflow (tabs, left to right)

1. **Setup**: connect CNC, load cell, microscope (640 x 480), recorder; **Home**; **Tare**.
2. **Calibration**: machine level: load-cell weight calibration and **fiber offset** (old
   method: touch, fire one shot, put the crosshair on the crater, 3 marks). Per stone, in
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
   events, resync; simulator fault switches.

HOLD, Resume and Soft Reset are always at the bottom. A red status pill blocks the
actions that depend on it.

## Keys

| Key | Where | Does |
| --- | --- | --- |
| Esc | anywhere | HOLD (feed hold; also cancels a jog). Resume with the button |
| Space | Treat tab | NEXT (fired). Ignored while a routine runs; types a space in the note box |
| Ctrl+1 to Ctrl+7 | anywhere | switch tab |
| W / S, A / D, R / F | Setup jog pad, "Keyboard jog" ticked | jog Y+ / Y-, X- / X+, Z+ / Z- by one step; releasing the key stops the jog |
| [ and ] | same | smaller / larger jog step |
| Space | same | stop the jog |

On purpose, no key homes, touches or moves the fiber to a pulse. Those stay buttons,
so a stray key press cannot drive the fiber into the stone. Keyboard jog switches itself off
when you leave the Setup tab.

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
  waits for ripples (`camera_setup.image_still_threshold`).
- **Fiber offset**: measure it (Calibration > Fiber offset) before the first treatment;
  treatment is blocked until a measured offset exists.
- **Camera**: frames are 640 x 480 and the scale is about 35-40 px/mm at the focus height.
- **Firmware** (optional): `firmware/load_sensor_v2/load_sensor_v2.ino` adds a banner and
  sequence numbers (dropped-sample detection). The old firmware still works ("LEGACY").
  Set `RATE_HZ` in the sketch to the HX711 board's rate before uploading.

## Settings

`laser_dashboard/config/defaults.json` holds every default. `settings.json` next to this
README (or `--config file`, or `LASER_DASHBOARD_CONFIG`) overrides only the keys it
contains. Unknown keys and wrong types are errors. Effective settings go into every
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
    firmware/load_sensor_v2/
    tests/

Dependency rule (enforced by `tests/test_architecture.py`): ui -> application -> services ->
drivers/core. `stone_aligner` is imported from its own folder and is never modified.
