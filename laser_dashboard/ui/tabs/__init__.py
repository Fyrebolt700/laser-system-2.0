"""The seven tabs, in workflow order (left to right)."""

from laser_dashboard.ui.tabs.calibration import CalibrationTab
from laser_dashboard.ui.tabs.diagnostics import DiagnosticsTab
from laser_dashboard.ui.tabs.register import RegisterTab
from laser_dashboard.ui.tabs.review import ReviewTab
from laser_dashboard.ui.tabs.setup import SetupTab
from laser_dashboard.ui.tabs.stone import StoneTab
from laser_dashboard.ui.tabs.treat import TreatTab

ALL_TABS = (SetupTab, CalibrationTab, StoneTab, RegisterTab, TreatTab, ReviewTab, DiagnosticsTab)
