# Bundled copy of stone_aligner

These files are **unchanged copies** of `aligner.py`, `registration.py` and `config.py` (plus its
README and requirements) from the separate `stone_aligner` project. They are copied here
so that `laser_system_2.0` is self-contained on the treatment laptop. The dashboard's
Auto registration runs this code (`paths.aligner_dir`, default `vendor/stone_aligner`).

Do not edit them here. Make changes (for example per-stone tuning in `config.py`,
`STONE_OVERRIDES`) in the stone_aligner project, then copy the three `.py` files here again.
Every session manifest records which aligner folder was used.

Copied 2026-12-07. SHA-256:

    3ebda56873b2de08415e04171eca7fd71c58f80072e64b77ae65acb93db3f2f4  aligner.py
    0a0a102972e5610f81061c50d8a765c951dd067b8cc11377336324793c47179b  registration.py
    862c6ed02d57d1bdbb44d79ef764cf010a3a582d985d54899084f1e15c79fc3d  config.py

The standalone tuning app (`main.py`, `alignment_panel.py`, `camera.py`, `widgets.py`,
`render.py`) is not needed by the dashboard and is not copied.
