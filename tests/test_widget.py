"""Run with python -m unittest discover -s tests. No real settings or pings."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import net_speed_v2_2 as net
from settings_dialog import SettingsDialog
from speed_settings import ALL_ADAPTERS, Preferences, format_bytes, format_rate


def setUpModule():
    global app
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)


class SettingsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = QSettings(str(Path(tmp.name) / "settings.ini"), QSettings.IniFormat)

    def test_existing_settings_and_validation(self):
        self.store.setValue("adapter", "Wi-Fi")
        self.store.setValue("show_chart", "false")
        self.store.setValue("chart_points", "500")
        self.store.setValue("font_size", "invalid")
        self.store.setValue("text_color", "#afaFaf")
        self.store.setValue("download_color", "bad color")
        self.store.setValue("ping_target", "invalid")
        self.store.setValue("background_opacity", 73)
        self.store.setValue("position", QPoint(32, 54))
        p = Preferences.load(self.store)
        self.assertEqual(p, replace(Preferences(), adapter="Wi-Fi", show_chart=False,
                                    chart_points=180, text_color="#AFAFAF", background_opacity=73))
        p = replace(p, compact=True, bits=True, locked=True)
        p.save(self.store)
        self.store.sync()
        self.assertEqual(Preferences.load(self.store), p)
        self.assertEqual(self.store.value("position"), QPoint(32, 54))

    def test_units(self):
        self.assertEqual(format_rate(-1), "0 B/s")
        self.assertEqual(format_rate(1024), "1.0 KB/s")
        self.assertEqual(format_rate(1024**2), "1.00 MB/s")
        self.assertEqual(format_rate(125_000, True), "1.00 Mbps")
        self.assertEqual(format_rate(125_000_000, True), "1.00 Gbps")
        self.assertEqual(format_bytes(1024**3), "1.00 GB")


class WidgetTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = QSettings(str(Path(tmp.name) / "settings.ini"), QSettings.IniFormat)
        self.store.setValue("show_ping", False)
        self.data = {"Wi-Fi": SimpleNamespace(bytes_recv=1024, bytes_sent=16)}
        self.enterContext(patch.object(net.psutil, "net_io_counters", return_value=self.data))
        self.enterContext(patch.object(net.NetSpeedWidget, "keep_on_top", return_value=None))
        self.probe = self.enterContext(patch.object(net.PingProbe, "start"))
        self.widget = net.NetSpeedWidget(self.store)
        self.widget.setAttribute(Qt.WA_DontShowOnScreen)
        self.widget.show()
        self.widget.timer.stop()
        app.processEvents()
        self.addCleanup(self.widget.close)

    def dialog(self):
        d = SettingsDialog(self.widget.prefs, self.widget.get_adapter_names, self.widget)
        d.setAttribute(Qt.WA_DontShowOnScreen)
        d.show()
        app.processEvents()
        self.addCleanup(d.close)
        return d

    def tick(self):
        with patch.object(net.time, "perf_counter", return_value=self.widget.last_sample_time + 1):
            self.widget.update_network_stats()

    def test_rate_and_adapter_changes(self):
        w = self.widget
        self.data["Wi-Fi"].bytes_recv += 1024
        self.data["Wi-Fi"].bytes_sent += 64
        self.tick()
        self.assertEqual(w.rates, (1024, 64))
        self.assertEqual(w.totals, (2048, 80))
        self.data["Ethernet"] = SimpleNamespace(bytes_recv=9_000_000, bytes_sent=1)
        self.tick()
        self.assertIsNone(w.rates)
        self.assertFalse(w.history)
        self.tick()
        self.assertEqual(w.rates, (0, 0))
        w.apply_settings(replace(w.prefs, adapter="Wi-Fi"))
        self.data.pop("Wi-Fi")
        self.tick()
        self.assertIsNone(w.totals)
        self.assertEqual(w.display_speed(0), "—")
        self.data["Wi-Fi"] = SimpleNamespace(bytes_recv=40_000, bytes_sent=90)
        self.tick()
        self.assertIsNone(w.rates)
        self.tick()
        self.assertEqual(w.adapter_caption(), "Wi-Fi")
        self.assertEqual(w.rates, (0, 0))

    def test_draft_cancel_reset_and_unavailable_adapter(self):
        w = self.widget
        w.apply_settings(replace(w.prefs, adapter="Missing", background_opacity=72))
        original = replace(w.prefs)
        d = self.dialog()
        self.assertEqual(d.controls["adapter"].currentData(), "Missing")
        self.assertEqual(d.controls["background_opacity"].value(), 28)
        d.controls["background_opacity"].setValue(35)
        self.assertEqual(d.draft.background_opacity, 65)
        d.controls["compact"].click()
        self.assertFalse(d.controls["show_ping"].isEnabled())
        self.assertFalse(d.controls["show_chart"].isEnabled())
        self.assertTrue(d.preview.panel.prefs.compact)
        d.themes["light"].click()
        self.assertEqual(d.draft.background_style, "light")
        self.assertNotEqual(d.draft.download_color, original.download_color)
        d.reset.click()
        self.assertEqual(d.draft, Preferences())
        self.assertEqual(d.controls["adapter"].currentData(), ALL_ADAPTERS)
        d.reject()
        self.assertEqual(w.prefs, original)
        self.assertEqual(Preferences.load(self.store), original)
        self.probe.assert_not_called()

    def test_save_from_gear_and_compact_button(self):
        def edit(dialog):
            dialog.setAttribute(Qt.WA_DontShowOnScreen)
            dialog.show()
            dialog.controls["adapter"].setCurrentIndex(1)
            dialog.controls["bits"].setCurrentIndex(1)
            dialog.controls["chart_points"].setValue(120)
            dialog.controls["show_chart"].click()
            self.assertFalse(dialog.controls["chart_points"].isEnabled())
            dialog.save.click()
            return dialog.result()

        w = self.widget
        with patch.object(QDialog, "exec", edit):
            QTest.mouseClick(w.buttons[1], Qt.LeftButton)
        self.assertEqual(w.prefs.adapter, "Wi-Fi")
        self.assertTrue(w.prefs.bits)
        self.assertEqual(w.history.maxlen, 120)
        self.assertFalse(w.prefs.show_chart)
        normal = w.geometry()
        QTest.mouseClick(w.buttons[2], Qt.LeftButton)
        self.assertTrue(w.prefs.compact)
        self.assertLess(w.height(), normal.height())
        QTest.mouseClick(w.buttons[2], Qt.LeftButton)
        self.assertEqual(w.geometry(), normal)
        self.assertEqual(Preferences.load(self.store), w.prefs)

    def test_ping_lifecycle(self):
        w = self.widget
        w.apply_settings(replace(w.prefs, show_ping=True, ping_target="127.0.0.1"))
        self.probe.assert_called_once()
        w.ping_probe.milliseconds = 0
        w.finish_ping()
        self.assertEqual(w.ping_text, "<1 ms")
        w.ping_probe.milliseconds = None
        w.ping_probe.error_code = 5
        w.finish_ping()
        self.assertIn("مجوز", w.ping_text)
        w.ping_probe.error_code = 11010
        w.finish_ping()
        self.assertIn("پاسخ", w.ping_text)
        w.toggle_compact()
        self.assertFalse(w.ping_timer.isActive())
        w.toggle_compact()
        self.assertTrue(w.ping_timer.isActive())
        self.assertEqual(self.probe.call_count, 2)

    def test_widget_positions_are_independent_of_system_direction(self):
        w = self.widget
        self.addCleanup(app.setLayoutDirection, app.layoutDirection())
        w.apply_settings(replace(w.prefs, show_ping=True))
        w.ping_text = "28 ms"
        self.tick()
        app.setLayoutDirection(Qt.LeftToRight)
        first = w.grab().toImage()
        app.setLayoutDirection(Qt.RightToLeft)
        second = w.grab().toImage()
        self.assertEqual(first, second)

    def test_menu_and_layout_limits(self):
        w = self.widget
        menu = w.build_context_menu()
        menu.actions()[2].trigger()
        menu.deleteLater()
        self.assertTrue(w.prefs.locked)
        d = self.dialog()
        for size in (8, 18):
            d.controls["font_size"].setValue(size)
            d.controls["size_scale"].setValue(80 if size == 8 else 160)
            for i in range(d.pages.count()):
                d.tabs.setCurrentIndex(i)
                app.processEvents()
                self.assertFalse(d.grab().isNull())
                self.assertEqual(d.pages.currentWidget().horizontalScrollBar().maximum(), 0)
        d.controls["compact"].click()
        self.assertFalse(d.preview.image.isNull())
