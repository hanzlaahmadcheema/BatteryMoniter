"""Battery time display regression tests for issue #10."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import qt_gui


class DashboardTimeTest(unittest.TestCase):
    def test_unknown_time_and_recovery(self):
        app = qt_gui.QApplication.instance() or qt_gui.QApplication([])
        battery = SimpleNamespace(percent=73, power_plugged=False, secsleft=3600)
        with patch.object(qt_gui.psutil, "sensors_battery", return_value=battery), \
                patch.object(qt_gui, "load_settings", return_value=qt_gui.DEFAULT_SETTINGS):
            window = qt_gui.MainWindow()
            self.addCleanup(window.deleteLater)
            for seconds, expected in [
                (3600, "1h 0m remaining"),
                (0xFFFFFFFF, "Unavailable"),
                (-1, "Unavailable"),
                (-2, "Unavailable"),
                (0, "Unavailable"),
                (6637, "1h 50m remaining"),
            ]:
                with self.subTest(seconds=seconds):
                    battery.secsleft = seconds
                    window.update_dashboard()
                    self.assertEqual(window.battery_percent_lbl.text(), "73%")
                    self.assertEqual(window.time_value_lbl.text(), expected)
