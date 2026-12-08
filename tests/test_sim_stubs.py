from laser_dashboard.sim.fake_camera import FakeCamera
from laser_dashboard.sim.fake_grbl import FakeGrbl
from laser_dashboard.sim.fake_loadcell import FakeLoadCell


def test_stubs_construct_with_default_and_custom_config():
    for cls in (FakeGrbl, FakeCamera, FakeLoadCell):
        sim = cls()
        assert cls(sim.config).config is sim.config
