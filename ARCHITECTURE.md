# Laser Dashboard: how the system works

Read this before you change any code in this repository. It is written for an AI assistant (or a new
developer) starting without context. `README.md` covers installation and the operator's workflow.
The full design record is `../Laser Dashboard 3.0 - Design and Build Plan.md`, which sits outside this
repository, next to it on the lab PC.

## 1. What the machine does

A kidney stone (or a "Bego" plaster phantom disc) lies in a **water tank** under a small **GRBL CNC
gantry**. The gantry carries two things side by side:

- a **laser fiber** (the tip that touches the stone), mounted on a **load cell** (HX711 on an Arduino,
  serial) that measures the force on the fiber;
- a **microscope camera** (640 × 480, looking straight down), a fixed distance beside the fiber.

A treatment **plan** (made offline from a photo of the stone) lists pulse points on the stone. The
dashboard has to:

1. find where the stone is (register the plan to the live microscope image);
2. for each pulse, move the **fiber** onto that point and lower it until it **touches** the stone
   (load cell), then wait;
3. the operator **fires the laser with an external foot pedal** and presses **Next**.

**The dashboard is not connected to the laser and never fires it.** It only moves and touches.

The secondary "recorder" camera films the session for the record. The previous generation of the system
was a Streamlit app (`../StoneCNC-rithanya-s-code`). This app replaces it, and some rules are ported from
it (touch detection, the fiber offset method).

## 2. Coordinates: the most important idea

Everything ends up in **GRBL machine coordinates** (mm, `G53`). After homing, these are usually
negative. The software never uses work offsets (G54/G92) to move. It reads position from GRBL status
reports and never counts commands.

Chain of frames (`core/frames.py`):

```
P  plan mm (+Y up, origin at fiducial A)          from the CSV
C  overlay canvas px (+Y down)       P -> C       PlanTransform (from the CSV)
L  live microscope px (640 x 480)    C -> L       registration matrix M (2x3, stone_aligner or landmarks)
M  machine mm                        L -> M       A(h) = G / s(h), around the crosshair pixel c
```

- **Camera target**: `T_cam = pose_xy + A(h) @ (u - c)`. This is the machine XY that puts the camera
  crosshair on image point `u`. `h` is the camera height above the surface. The scale is `s(h)` px/mm,
  that of a camera at a fixed distance (`CameraSetting.scale`). `G` is a 2×2 matrix for camera rotation and mirroring.
- **Fiber offset `o`**: the fiber is at camera position + `o`. So the **fiber target** is
  `T_fiber = T_cam + o` (`frames.fiber_target_xy`). `o` is about (-20.4, +2.0) mm on this machine. The
  real value is **measured** (Calibration > Fiber offset) and stored under `calibration/fiber_offset/`.
  Treatment stops and asks until a measured offset exists. Every positioning error in `o` becomes a
  treatment error directly, which is why the offset workflow matters so much.
- **CameraSetting** (`core/models.py`) holds G, s_ref, h_ref, ds/dh, the surface Z and the offset. It is
  measured **per stone** (focus differs with every stone in the water) by Calibration > Stone camera
  setup: Find surface, Go to focus height, Measure geometry. Geometry uses known CNC moves and
  phase-correlation image shifts.
- **Scale with height** (`camera_setup.measure_heights`, `services/image_match.py`): pictures at the focus height, 1 mm and
  2 mm higher (`camera_setup.height_span_mm`) are matched by their features. Their size ratio gives the camera distance
  (so ds/dh), and the movement of the crosshair point gives the camera `lean` (mm per mm of height). Two CNC-move scales 0.5 mm
  apart, the old way, gave -0.44 to -1.24 for the same microscope: the circles did not grow with the stone.
- **Parallax**: the camera looks at the surface from height h, so targets are recomputed with the local
  surface height once the fiber has touched (`frames.parallax_corrected`, used in `treat.py`).
- **Backlash**: every final XY approach comes from -X/-Y by `motion.approach_mm`
  (`camera_setup.goto_xy`, `MotionService.travel_to`). Keep this when adding moves.

## 3. Code layout and the layer rule

```
laser_dashboard/
  app/          entry point (main.py), MainWindow (tabs in scroll areas, Hold bar), logging
  ui/           tabs/ (Setup, Calibration, Stone, Register, Treat, Review, Diagnostics)
                widgets/ (LiveView, ForcePlot, JogPad, MotionPanel, StatusStrip, HoldBar), theme.py
  application/  Station (the facade the UI talks to), RoutineRunner, probe, camera_setup,
                registration_flow, treat, records, calibration_store, session, events, command_bus
  services/     MotionService (CNC), SensorService (load cell), CameraService + RecorderService,
                RegistrationService (stone_aligner adapter)
  drivers/      grbl.py (GRBL 1.1 protocol), loadcell.py, camera.py (OpenCV), transport.py (serial)
  core/         pure numpy/dataclasses: models, frames, calibration maths, plan loading, touch rules,
                disc (Bego), run bookkeeping
  sim/          FakeGrbl, FakeLoadCell, FakeCamera, World (a simulated bench with ground truth)
  config/       defaults.json + settings.py (strict schema)
vendor/stone_aligner/   bundled, UNCHANGED copy of the registration engine (never edit it)
tests/          pytest; `-m "not slow"` is about 10 s, everything is about 5 min
```

**Dependency rule**, enforced by `tests/test_architecture.py`:
`ui -> application -> services -> drivers/core`. `core` imports nothing from the app and no Qt.
`drivers` use no Qt. `ui` must not import `services`/`drivers`/`cv2`/`serial`. Put new logic at the
lowest layer that can hold it. Put pure maths in `core` so it can be unit-tested.

## 4. Runtime model (threads, routines, safety)

- **Qt main thread**: UI and `Station` (a QObject). Service signals are connected to Station methods,
  so app state is only touched on the UI thread.
- **Driver threads**: `GrblDriver` has a reader thread (routes every line: `ok`, `error:n`, `ALARM:n`,
  `<status>`, banner) and a poller (sends `?` at `motion.status_hz`). The load cell and cameras each
  have a reader thread.
- **Routines**: every blocking operation (homing, moves, probe, camera setup, registration, going to a
  pulse) is a plain function `fn(token, progress)` run by `RoutineRunner` on **one** worker thread.
  Start one with `station.run(name, fn, on_done)`. **Only one routine runs at a time**, so motion is
  never commanded from two places. Check `token.check()` between steps. The outcome
  (`RoutineOutcome.ok/result/error`) comes back on the UI thread. Buttons that start motion are
  disabled while a routine runs (`busy_guard`).
- **Real-time commands** (Hold `!`, Resume `~`, Soft reset `0x18`, Jog cancel `0x85`) bypass the queue
  and go through the `CommandBus` (`Hold`, `Resume`, `SoftReset`, `Jog`, `JogCancel`...). Esc = Hold
  from anywhere.

GRBL driver rules (`drivers/grbl.py`). Do not weaken them:

- One command outstanding at a time. `ok` means *accepted*, not finished. Completion means **Idle at
  the target on two fresh status reports** (`wait_idle_at`). The per-axis tolerance is half a step
  (from `$100`-`$102`) plus 0.002 mm, because GRBL rounds targets to whole steps.
- A reply timeout sets `desync` (a late `ok` must never answer the next command), then `recover()` runs at
  once: jog cancel / feed hold until stopped, soft reset (flushes a half-received line, which could
  otherwise run later), and the position is trusted again if GRBL comes back Idle at the same place.
  Setup > Resync runs the same recovery by hand.
- A banner we did not ask for (a Monport controller prints it after `$H`) while Idle keeps the position
  under the same rule. After a reconnect, `MotionService` restores KNOWN when the controller is Idle (not
  reset: with homing on, a reset boots in Alarm) at the last known position.
- Jogs go through `JogSender` (own thread): at most `MAX_QUEUED_JOGS` jog moves in GRBL's planner (from
  `Bf`), never one while a jog cancel is still finishing.
- **Position confidence**: `KNOWN` after `$H`. An alarm or a timeout makes it `UNCERTAIN`. All motion
  routines call `ready_for_motion()` and refuse when the position is not KNOWN.
- **Soft reset**: GRBL keeps its position over a soft reset unless it was moving. A reset while
  **Idle** keeps KNOWN automatically, once GRBL is back and reports the same position. A reset from a
  **completed hold** (`Hold:0`) raises ALARM:3; **Unlock ($X)** then restores KNOWN if the position is
  unchanged. A reset while moving needs homing.
- Moves are `G53 G1` (machine coordinates). Jogs are `$J=G91 ...`. The driver never writes `$`
  settings.

## 5. The touch (probe)

`application/probe.py` is "move until touch". A touch is a **load DROP** below the baseline:
`touch.drop_threshold_g`. A **rise** of `abort_rise_g` aborts. The sign was confirmed by the old
system but still needs checking on new hardware.

The fiber is **left in contact** where the touch was felt (the operator fires it there). It rises no
more than needed to unbend it: the lab needs direct contact with the stone.

1. Baseline: fresh samples with the fiber clear of the stone. It must be stable
   (`baseline_max_spread_g`; three tries, for ripples after a fast move).
2. **Descent** (`touch.fast_approach`): a continuous `$J` jog down. Every load sample is checked,
   and the jog is cancelled at the first drop. The feed moves the fiber at most one probing step
   (`step_mm`) between two samples (from the measured sensor rate), and at most `fast_max_feed`. With
   `fast_until_z` (the treatment), the part above predicted surface + `start_above_mm` may go up to the
   Z feed, still one step per sample; both parts are queued as two jogs, so there is no stop between.
3. **Confirm**: after the stop, fresh samples must still be `contact_min_g` below the baseline. If the load
   came back (a ripple looked like a touch), the descent goes on.
4. Without a continuous descent (sensor too slow, `fast_approach` false): **fine steps** of `step_mm`
   with settle and fresh samples, down to the touch.
5. **Rise** by `backoff_mm` (0.2, or the lift saved for the laser): the load cell answers late, so the fiber is pressed in and buckles (about 8 g at every
   pulse on 2026-12-26). Contact is checked again; when it is lost, 0.05 mm steps back down, at most to the touch.
   `z_touch` (not `z_final`) is the surface height everywhere. Any failure lifts back to the start Z.

**Per pulse in the treatment** (`treat.go_to_pulse`): `travel_to` (lift, travel, backlash approach,
queued in GRBL and confirmed once at the end), then one probe from the travel height with
`max_travel_mm` = the distance down to the predicted surface + `start_above_mm`, plus
`touch.max_travel_mm`. The fiber is never lowered blind. On the simulated bench this takes about 2 s a
pulse (it was 6.5 s with approach, second baseline, lift, fine steps and back-off).

Every decision uses samples that arrived after the step finished (`wait_fresh_grams`), never the
backlog.

## 6. Workflow and the main Station methods

| Tab | Purpose | Station methods |
| --- | --- | --- |
| Setup | ports, cameras, Home, Tare, recorder, Go to machine position | `connect_cnc`, `home`, `tare`, `move_to` (Z goes up first / down last) |
| Calibration > Stone setup | per stone: surface, focus height, geometry | `setup_find_surface`, `setup_focus_height`, `setup_geometry` |
| Calibration > Fiber offset | machine-level `o` | `offset_prepare_mark`, `offset_camera_to_mark`, `centre_on_pixel`, `offset_record_crosshair`, `offset_save` |
| Stone | choose stone / Bego, plan validation, prep notes | `discover`, `load_stone` |
| Register | capture a still frame, Auto (stone_aligner) / landmarks / Bego edge, verify, accept | `capture_for_registration`, `register_*`, `verify`, `accept_registration` |
| Treat | per pulse: move + touch, pedal, Next | `start_treatment`, `go_current`, `next_pulse`, `drift_check`... (logic in `application/treat.py`) |
| Review / Diagnostics | logs, export, GRBL `$$`, resync, sim fault switches | |

Every tab that shows the microscope (Setup, Calibration, Register, Treat) has the same **MotionPanel**
(`ui/widgets/motion_panel.py`). It has the jog pad (buttons, plus the switch of the window-wide keyboard
jog, `ui/widgets/keyboard_jog.py`), **Camera mode** / **Fiber mode** (lift, shift by `o`, lower again; the station
tracks which tool is over the work point, `Station.tool`, so pressing the current mode does nothing) and **Touch**.

**One fiber offset**: Find surface, the camera setting and the registration turn camera positions into
fiber positions with the *saved* offset. While marks measured this session are unsaved,
`Station.offset_problem()` blocks them (and treatment), because Fiber mode already uses the new
marks: on 2026-12-10 that difference (11 mm) sent the fiber off the stone. Saving an offset more than
0.5 mm from the old one clears the surface, camera setting and registration (Find surface touched the wrong
spot). A smaller change keeps them and moves only the fiber targets (`_shift_offset`). The Treat gate refuses a
registration made with another offset version.

**Default offset** (`CalibrationStore.default_offset`, `calibration/fiber_offset/default.json`): an offset that proved
itself on a stone. In session 2026-12-26_1822_73bdc7 24 ink dots averaged 0.02 mm off with offset_20261226_183921;
measuring the offset again between two stones then moved it 0.11 mm. So marks within `offset_keep_mm` of the default ask
before they replace it. `_adopt_default_offset` makes `default_offset_version` the default once, only where its file exists.

**Switching stones**: `next_stone` (lift, camera back, end the run), `load_stone`, then `setup_stone_auto`
(`camera_setup.setup_stone`: surface, focus height, geometry, picture; then `register_auto`). `tabRequested` opens the tab
of the next step. The scale belongs to the camera, so `camera_setup.check_scale` first tests the last one with one move and keeps
it within `scale_keep_pct`. It fails after a fiber change: h is the height of the fiber tip, so a shorter fiber puts the camera
lower (2026-12-29: 2 mm, 31.2 -> 32.8 px/mm). Then everything is measured, ds/dh from pictures (see **Scale with height**).
`scale_check_pct` (registration against measured scale) is 5 %: the mm scale of a stone photo can be 3-4 % wrong (stone 12), which
does not move the targets, because pixels become mm with the measured scale.
When the pictures give no good scale twice, the last setup's axes and scale are used and the operator is told; the
registration scale check still applies. Accept always stays with the operator.

**Runs are kept per stone** (session 2026-12-29_1827_5e32a1: 72 pulses fired, 36 in the final record, because Start and Load began
from zero). `TreatController.save_state` writes `run_state_<stone>.json`; `start_treatment` always goes on from it
(`Station.saved_run`, only with the same planned spots: `plan_key`), and Accept starts it by itself. Positions measured against an
old registration (touches, crater, drift) are dropped when `_registration_key` differs; only the relief (travel height) and the
outcomes stay. `take_stone_out` / `put_stone_back` (`stone_out`) clear setup and registration, because the stone lies differently.

**Fiber lift** (`application/lift_test.py`, `Station.lifts`, `fiber`): the rise after the touch per laser type. `_use_lift` puts the
value in `Station.settings.touch.backoff_mm`, so every touch uses it: read `station.settings`, not `ctx.settings`, for touch values.
`go_current` switches to the laser type of the pulse.

**Fiber offset workflow** (crosshair method, the same principle as the old system):
1. Put the crosshair on a clean spot of a test piece. Press **Prepare mark**: the fiber moves there using
   the offset in use and touches.
2. The operator fires one shot.
3. Press **Camera to mark**: the camera goes where the current offset predicts the crater.
4. The operator clicks the crater until it is under the crosshair (axes and scale from the camera setup, else
   from the last one of any stone, else a guess), then presses **Crosshair is on the crater**. After a jog
   (`Station.xy_jogged`) the camera first approaches the same spot again from -X/-Y and the operator checks it.
   **Touch here** does the same with the fiber (`camera_setup.approach_again`). Otherwise the backlash, which
   the treatment always has on the same side, ends up in `o`.
5. One mark is `o = fiber pose at the shot - camera pose now`. It uses machine positions only, so a
   wrong camera scale or axes cannot bias it. Take 3 marks; save if their spread ≤ `offset_accept_mm`.

**Correct from crater** (Treat; `Station.view_crater`, `crater_click(correct=True)`, `undo_correction`). On
2026-12-26 all craters were 0.3 mm off in one direction: an error in `o`. One crater on the stone measures it:
`o = fiber XY when it was fired - camera XY over the crater` (`TreatController.measured_offset`). Both are
machine positions of the same spot, so registration errors do not enter, and measuring a crater twice does not
correct twice. `fired` keeps where the fiber stood; it is emptied by a new registration and not kept over
Resume, because the stone may have moved. A pulse where the fiber was jogged sideways is not used.
`core.calibration.blend_offset` takes the first and large differences in full and averages small ones.
`Station._shift_offset` saves a new offset version (which is how the next stone gets it) and moves only the
fiber targets: the camera setup and the registration describe the camera and stay valid.

**Still frames**: anything measured from an image uses `CameraService.capture_stationary`. That
waits until the stage is Idle, the poses before and after agree, and the picture stops moving
(ripples). "Moving" is `core.calibration.motion_difference`: 8×8 block means with the brightness
removed, so camera noise and auto-exposure do not count. The limit is
`camera_setup.image_still_threshold`, timeout `still_timeout_s`.

**Treat options** (held by Station, so they can be set before Start): `laser_filter` (a
`PulseSpec.laser_settings()` value) sets `PulseRun.active`, which limits Next / Previous / Skip to those pulses.
`ink_mode` sets `TreatController.ink_lift_mm`: between pulses the fiber lifts that far above the stone
(`pulse_travel_z`, kept below the Z limit), travels, comes back to the normal travel height, then touches as usual.

## 7. Data on disk

- `sessions/<date>_<HHMM>_<id>/`: `manifest.json`, `events.jsonl` (every command, routine, fault and
  message), `sensor.csv`, `registration.json`, `plan_pulses.csv`, `pulse_log.csv`, `run_state.json`
  (last run), `run_state_<stone>.json` (Resume), `frames/`, `screenshots/`, `recording/`. **Read `events.jsonl` first when debugging a report from the
  machine.**
- `calibration/`: versioned and never overwritten. Contains `fiber_offset/offset_*.json`,
  `camera/camera_<stone>_*.json` and `loadcell_scale.json`.
- `logs/laser_dashboard.log`.
- Stone data (outside the repo, folders chosen on the Stone tab): `<id>.jpg` photos and
  `<id>_pulses.csv` / overlay / silhouette / coords.

## 8. Settings

`config/defaults.json` holds every default. An optional `settings.json` next to `README.md` overrides
keys. The schema in `config/settings.py` is **strict**: unknown keys, missing keys and wrong types stop
the program at start-up. **To add a setting, add it to both the dataclass in `settings.py` and
`defaults.json`.** Effective settings are copied into every session manifest.

## 9. Testing and the simulator

- `.venv\Scripts\python -m pytest -m "not slow"` (fast), `.venv\Scripts\python -m pytest` (all).
- `FakeGrblConfig.backlash` gives the simulated stage slack in X and Y (0 by default).
- `run_simulator.bat` / `python -m laser_dashboard --sim` runs the whole app against `sim/`: FakeGrbl
  (GRBL 1.1 behaviour, including step rounding, reset/ALARM:3, jog cancel and soft limits),
  FakeLoadCell and a World that renders the stone, craters and ripples, and gives the load from the
  true surface.
- Tests that need stone data look for `stone_info/` inside the repository (or next to it), and are skipped without it.
- When you change driver behaviour, make FakeGrbl match **real GRBL 1.1**, then test against it. Do not
  make the fake match your code.
- GUI tests use the real tabs. Reach a tab object through `window.pages[i]`. `window.tabs.widget(i)` is
  the scroll area that wraps it.

## 10. Conventions and pitfalls

- **Checks ask, they do not hard-stop** (operator request, 2026-12-26). A new check on the operator's way must be
  a `treat.Block` with a `key` (containing the measured value, so a new measurement asks again) and an `effect`,
  raised through `Station._allowed` / `Station._blocked`; the window shows "Override and continue". Only what
  makes motion meaningless has no key: CNC position not known, alarm, no targets. A missing load cell can be
  overridden, but then the fiber stays at the travel height; it is never lowered blind.
- **Safety first.** Nothing may move the fiber diagonally into the stone. Lift before XY travel, lower
  after it. No keyboard shortcut may home. X = Touch (operator
  request, as in the previous dashboard). Space / Right arrow is "Next" and Left arrow is "Previous", only on the Treat tab. Never mark a failed
  move as success: say what happened (`station.say`) and log it.
- Moves that need a known position must go through `MotionService.move_to` / `travel_to`, never
  `driver.send` directly.
- Long operations go into a routine (`station.run`), never on the UI thread.
- Many files use **CRLF** line endings. Keep the file's line endings when editing.
- `vendor/stone_aligner` is a vendored copy: change tuning in the original project, then copy it in.
- UI text is plain English for lab operators. Keep messages specific: what happened, then what to do.
- Pages must fit a small laptop (about 1090 × 610 usable at 125 % scaling). Each tab sits in a scroll
  area. Side columns are fixed-width `side_column()` scroll areas. Do not add large fixed minimum sizes.

## 11. Things only the real machine can confirm

Load-cell sign (a touch must DROP the load). How hard the fiber presses when the descent stops (the
fast-descent feed versus the real sensor rate). Camera noise versus `image_still_threshold`. GRBL `$100`-`$102` and the homing
direction (whether machine coordinates are negative). Whether a soft reset from a completed hold keeps
the position on this controller. If a hardware report contradicts the code, trust the session's
`events.jsonl`.
