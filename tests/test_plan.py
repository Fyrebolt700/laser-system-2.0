import math

import pytest

from laser_dashboard.core import plan as P
from data_paths import EXCEL_DIR, PLAN_DIR, REFERENCE_DIR, needs_excel, needs_stone_info

CSV = '''"# frame: fiducial: O=A(px 100,200), +X->B, +Y perp; mm_per_px=0.01 (scale bar)"
pulse_id,x_mm,y_mm,energy,duration,standoff,crater_mm,col,row,x_px,y_px
1,1.0,0.0,0.6,200,0.0,0.32,0,1,200.0,200.0
2,0.0,1.0,0.8,5,0.0,0.41,1,0,100.0,100.0
'''


def test_csv_with_quoted_header_and_plan_fit():
    plan = P.parse_csv_text(CSV)
    assert (plan.header.ax, plan.header.ay, plan.header.mm_per_px) == (100.0, 200.0, 0.01)
    assert [p.pulse_id for p in plan.pulses] == [1, 2]
    p1 = plan.pulses[0]
    assert (p1.energy_j, p1.csv_duration, p1.standoff_mm, p1.crater_mm) == (0.6, 200.0, 0.0, 0.32)
    t, rms, mx = P.fit_plan_transform(plan.header, plan.pulses)
    assert t.px_per_mm == pytest.approx(100.0) and abs(t.rot_deg) < 1e-9 and mx < 1e-9


def test_plan_fit_recovers_rotation_from_one_pulse():
    text = CSV.replace("200.0,200.0", "%.4f,%.4f" % (100 + 100 * math.cos(math.radians(10)), 200 + 100 * math.sin(math.radians(10))))
    plan = P.parse_csv_text(text.split("2,0.0")[0])
    t, rms, _ = P.fit_plan_transform(plan.header, plan.pulses)
    assert t.rot_deg == pytest.approx(10.0, abs=1e-3) and rms < 1e-3


@pytest.mark.parametrize("bad, msg", [
    ("pulse_id,x_mm,y_mm,energy\n1,1,1,0.6\n", "header"),
    ('"# frame: O=A(px 1,2); mm_per_px=0.01"\npulse_id,x_mm\n1,1\n', "missing column"),
    ('"# frame: O=A(px 1,2); mm_per_px=0.01"\npulse_id,x_mm,y_mm,energy\nx,1,1,0.6\n', "whole number"),
    ('"# frame: O=A(px 1,2); mm_per_px=0.01"\npulse_id,x_mm,y_mm,energy\n1,a,1,0.6\n', "not a number"),
])
def test_csv_errors_are_clear(bad, msg):
    with pytest.raises(P.PlanError, match=msg):
        P.parse_csv_text(bad)


def test_natural_order_and_aligner_key():
    ids = ["13B", "2", "Stone 14 Screenshot", "10", "13A", "3"]
    assert sorted(ids, key=P.natural_key) == ["2", "3", "10", "13A", "13B", "Stone 14 Screenshot"]
    assert P.aligner_key("2") == 2 and P.aligner_key("13A") == "13A"


def _write_stone(tmp_path, sid="7", csv_text=CSV, coords=True):
    ref, pl = tmp_path / "ref", tmp_path / "plan"
    ref.mkdir(exist_ok=True)
    pl.mkdir(exist_ok=True)
    (ref / f"{sid}.jpg").write_bytes(b"x")
    for suffix in ("_overlay.png", "_silhouette.png"):
        (pl / f"{sid}{suffix}").write_bytes(b"x")
    (pl / f"{sid}_pulses.csv").write_text(csv_text)
    if coords:
        lines = [f"Pulse {p.pulse_id}: ({p.x_mm:.2f}, {p.y_mm:.2f}) mm 0.6 J, 200 us, crater 0.32 mm"
                 for p in P.parse_csv_text(csv_text).pulses]
        (pl / f"{sid}_coords.txt").write_text("\n".join(lines))
    return ref, pl


def test_validation_of_synthetic_cases(tmp_path):
    ref, pl = _write_stone(tmp_path)
    ok = P.load_plan("7", ref, pl)
    assert ok.report.ok, ok.report.errors
    dup = CSV + "2,0.5,0.5,0.6,5,0.0,0.32,0,0,150.0,150.0\n"
    ref, pl = _write_stone(tmp_path, "8", dup, coords=False)
    rep = P.load_plan("8", ref, pl).report
    assert any("Duplicate" in e for e in rep.errors) and any("coords" in e for e in rep.errors)
    bad_px = CSV.replace("100.0,100.0", "110.0,100.0")
    ref, pl = _write_stone(tmp_path, "9", bad_px)
    assert any("plan fit residual" in e for e in P.load_plan("9", ref, pl).report.errors)
    no_energy = CSV.replace("1,1.0,0.0,0.6", "1,1.0,0.0,")
    ref, pl = _write_stone(tmp_path, "11", no_energy)
    assert any("no energy" in e for e in P.load_plan("11", ref, pl).report.errors)


@needs_stone_info
def test_every_real_plan_loads_or_is_rejected_with_a_reason():
    entries = P.discover(REFERENCE_DIR, PLAN_DIR)
    by_id = {e.stone_id: e for e in entries}
    assert entries[-1].stone_id == "bego" and by_id["bego"].mode == "bego" and by_id["bego"].treatable
    for sid in ("13B", "22B", "22C", "28A", "28C"):
        assert not by_id[sid].treatable and "no pulses" in by_id[sid].reason
    assert not by_id["21C"].treatable and "photo only" in by_id["21C"].reason
    treatable = [e for e in entries if e.treatable]
    assert len(treatable) >= 40
    for e in treatable:
        plan = P.load_plan(e.stone_id, REFERENCE_DIR, PLAN_DIR)
        assert plan.report.ok, (e.stone_id, plan.report.errors)
        assert plan.fit_max_px < 1.0, (e.stone_id, plan.fit_max_px)


@needs_stone_info
def test_one_and_two_pulse_stones_get_a_plan_transform():
    for sid in ("9", "21B", "24A1", "1B", "13A"):
        plan = P.load_plan(sid, REFERENCE_DIR, PLAN_DIR)
        assert plan.report.ok and len(plan.pulses) <= 2 and plan.fit_max_px < 1.0


@needs_stone_info
def test_stone_2_header_matches_the_aligner_default_plan():
    plan = P.load_plan("2", REFERENCE_DIR, PLAN_DIR)
    t = plan.transform
    assert (t.ax, t.ay) == (378.0, 746.0)
    assert t.px_per_mm == pytest.approx(191.77, abs=0.3) and t.rot_deg == pytest.approx(-3.68, abs=0.3)


@needs_stone_info
def test_bego_plan():
    plan = P.load_plan("bego", REFERENCE_DIR, PLAN_DIR)
    assert plan.mode == "bego" and len(plan.pulses) == 49 and plan.report.ok
    xs = sorted({p.x_mm for p in plan.pulses})
    assert xs[0] == pytest.approx(0.8) and xs[-1] == pytest.approx(19.2)


@needs_stone_info
@needs_excel
def test_excel_datasheets_match_by_raw_data_not_by_name():
    idx = P.ExcelIndex(EXCEL_DIR)
    assert len(idx.sheets) == 3 and not idx.errors
    s5 = P.load_plan("Stone 5 Screenshot", REFERENCE_DIR, PLAN_DIR, idx)
    assert s5.excel_path.name == "5_pulses_datasheet.xlsx" and s5.report.ok, s5.report.errors
    assert all(p.laser_type in ("Ho:YAG", "TFL") for p in s5.pulses)
    assert all((p.tfl_duration in ("Short", "Intermediate", "Long")) == (p.laser_type == "TFL") for p in s5.pulses)
    c1 = P.load_plan("1C", REFERENCE_DIR, PLAN_DIR, idx)
    assert c1.excel_path.name == "1C_pulses_datasheet.xlsx"
    assert c1.pulse(1).laser_type == "TFL" and c1.pulse(1).tfl_duration == "Long"
    assert P.load_plan("27", REFERENCE_DIR, PLAN_DIR, idx).excel_path is None


@needs_stone_info
@needs_excel
def test_excel_mismatches_are_errors():
    idx = P.ExcelIndex(EXCEL_DIR)
    sheet = idx.match(P.parse_csv(PLAN_DIR / "1C_pulses.csv"))[0]
    plan = P.parse_csv(PLAN_DIR / "1C_pulses.csv")
    from dataclasses import replace
    rep = P.ValidationReport()
    wrong_energy = tuple(replace(p, energy_j=9.9) if p.pulse_id == 3 else p for p in plan.pulses)
    P.join_excel(wrong_energy, sheet, rep)
    assert any("energy" in e for e in rep.errors)
    rep = P.ValidationReport()
    P.join_excel(plan.pulses[:-1], sheet, rep)
    assert any("Pulse # set" in e for e in rep.errors)
    bad_rows = tuple(replace(r, tfl_duration=None) if r.laser_type == "TFL" else r for r in sheet.rows)
    rep = P.ValidationReport()
    P.join_excel(plan.pulses, replace(sheet, rows=bad_rows), rep)
    assert any("TFL duration" in e for e in rep.errors)
    other = P.parse_csv(PLAN_DIR / "3_pulses.csv")
    assert not P.excel_matches_csv(sheet, other)
