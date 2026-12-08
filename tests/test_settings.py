import json

import pytest

from laser_dashboard.config import settings as st


def test_defaults_load_with_design_values():
    s = st.load_settings()
    assert s.accuracy.tolerance_mm == 0.3 and s.accuracy.goal_mm == 0.15
    assert (s.touch.drop_threshold_g, s.touch.abort_rise_g, s.touch.step_mm, s.touch.feed, s.touch.max_travel_mm) == (1.0, 3.0, 0.08, 200.0, 5.0)
    assert (s.microscope.width, s.microscope.height) == (640, 480)
    assert (s.recorder.width, s.recorder.height) == (1280, 720)


def _write(tmp_path, data):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps(data) if not isinstance(data, str) else data)
    return p


def test_user_file_is_deep_merged(tmp_path):
    s = st.load_settings(_write(tmp_path, {"motion": {"port": "COM4"}, "session": {"operator": "R"}}))
    assert s.motion.port == "COM4" and s.motion.baud == 115200  # sibling kept
    assert s.session.operator == "R"


def test_unknown_key_is_an_error(tmp_path):
    with pytest.raises(st.SettingsError, match="unknown"):
        st.load_settings(_write(tmp_path, {"motion": {"prot": "COM4"}}))
    with pytest.raises(st.SettingsError, match="unknown"):
        st.load_settings(_write(tmp_path, {"nonsense": {}}))


@pytest.mark.parametrize("data", [
    {"motion": {"baud": "fast"}},
    {"motion": {"baud": 115200.5}},
    {"motion": {"baud": True}},
    {"motion": {"port": 3}},
    {"motion": "COM3"},
])
def test_wrong_types_are_errors(tmp_path, data):
    with pytest.raises(st.SettingsError):
        st.load_settings(_write(tmp_path, data))


def test_int_accepted_for_float(tmp_path):
    s = st.load_settings(_write(tmp_path, {"motion": {"status_hz": 5}}))
    assert s.motion.status_hz == 5.0 and isinstance(s.motion.status_hz, float)


def test_missing_and_invalid_files(tmp_path):
    with pytest.raises(st.SettingsError):
        st.load_settings(tmp_path / "nope.json")
    with pytest.raises(st.SettingsError, match="Invalid JSON"):
        st.load_settings(_write(tmp_path, "{not json"))
    with pytest.raises(st.SettingsError):
        st.load_settings(_write(tmp_path, "[1]"))


def test_to_dict_round_trips_through_loader(tmp_path):
    s = st.load_settings()
    assert st.load_settings(_write(tmp_path, s.to_dict())) == s


def test_find_config_path_order(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(st.CONFIG_ENV_VAR, raising=False)
    assert st.find_config_path() is None
    (tmp_path / "settings.json").write_text("{}")
    assert st.find_config_path().name == "settings.json"
    monkeypatch.setenv(st.CONFIG_ENV_VAR, "env.json")
    assert str(st.find_config_path()) == "env.json"
    assert str(st.find_config_path("arg.json")) == "arg.json"
