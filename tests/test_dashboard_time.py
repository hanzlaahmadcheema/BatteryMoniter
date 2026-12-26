"""Dashboard regressions for issue #10 and measured fallback rates."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import qt_gui
from charge_history import ChargeHistory


class DashboardTimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = qt_gui.QApplication.instance() or qt_gui.QApplication([])

    def setUp(self):
        self.battery = SimpleNamespace(percent=89, power_plugged=False, secsleft=-1)
        self.sensor = self.enter_patch(patch.object(
            qt_gui.psutil, "sensors_battery", return_value=self.battery))
        self.clock = self.enter_patch(patch.object(qt_gui, "time"))
        self.clock.time.return_value = 0
        self.enter_patch(patch.object(ChargeHistory, "load", return_value=ChargeHistory()))
        self.window = qt_gui.MainWindow()
        self.addCleanup(self.window.deleteLater)

    def enter_patch(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def read(self, now, percent, plugged=False, seconds=-1):
        self.clock.time.return_value = now
        self.battery.percent = percent
        self.battery.power_plugged = plugged
        self.battery.secsleft = seconds
        self.window.update_dashboard()
        return self.window.time_value_lbl.text()

    def test_unknown_time_and_recovery(self):
        for seconds in (0xFFFFFFFF, -1, -2, 0, None):
            self.assertEqual(self.read(2, 89, seconds=seconds), "Learning usage…")
            self.assertEqual(self.window.battery_percent_lbl.text(), "89%")
        self.assertEqual(self.read(3, 89, seconds=6637), "1h 50m remaining")

    def test_discharge_then_system_then_stalled(self):
        self.read(150, 87, seconds=5400)
        self.assertEqual(self.read(300, 84), "1h 24m remaining")
        self.assertIn("recent battery use", self.window.time_detail.text())
        self.assertEqual(self.read(302, 84, seconds=3600), "1h 0m remaining")
        self.assertIn("estimate", self.window.time_detail.text())
        self.read(450, 84)
        self.assertEqual(self.read(601, 84), "Learning usage…")

    def test_charge_projection_expiry_and_recovery(self):
        self.read(10, 83, True)
        self.read(160, 85, True)
        self.assertEqual(self.read(310, 88, True), "12m to full")
        self.assertEqual(self.read(370, 255, True), "11m to full")
        self.assertEqual(self.window.battery_percent_lbl.text(), "Estimated 89%")
        self.assertEqual(self.read(431, None, True), "Retrying…")
        self.assertEqual(self.window.battery_percent_lbl.text(), "--")
        self.read(432, 89, True)
        self.assertEqual(self.window.battery_percent_lbl.text(), "89%")
        self.assertEqual(self.read(433, 89), "Learning usage…")

    def test_full_and_missing_battery(self):
        self.assertEqual(self.read(1, 99, True), "Measuring…")
        self.assertEqual(self.read(2, 100, True), "Full")
        self.sensor.return_value = None
        self.assertEqual(self.read(3, 100), "Retrying…")
        self.assertEqual(self.window.battery_percent_lbl.text(), "--")
        self.sensor.side_effect = OSError()
        self.read(4, 100)
        self.assertEqual(self.window.status_value_lbl.text(), "Read error")


class HistoryTest(unittest.TestCase):
    def test_service_handoff_and_reset(self):
        history = ChargeHistory()
        for t, pct in [(0, 77), (150, 75), (300, 73)]:
            history.record(t, pct, False)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "levels.json"
            history.save(path)
            loaded = ChargeHistory.load(path, 310)
            self.assertAlmostEqual(loaded.rate(310, False), -4 / 300)
            self.assertIsNone(loaded.rate(310, True))
            loaded.record(311, 74, False)
            self.assertIsNone(loaded.rate(311, False))
            history.record(600, 65, False)
            self.assertIsNone(history.rate(600, False))
            path.write_text("broken")
            self.assertFalse(ChargeHistory.load(path, 311).points)
