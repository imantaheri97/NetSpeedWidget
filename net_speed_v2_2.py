from __future__ import annotations

import sys
import time
import ctypes
import socket
import struct
from ctypes import wintypes
from dataclasses import replace
from typing import Optional

try:
    import psutil
    from PySide6.QtCore import (
        QLibraryInfo, QPoint, QSettings, Qt, QTemporaryDir, QThread, QTimer, QTranslator,
    )
    from PySide6.QtGui import QIcon, QKeySequence, QShortcut
    from PySide6.QtWidgets import QApplication, QDialog, QMenu, QToolTip
except ImportError as exc:
    raise SystemExit(
        "کتابخانه‌های برنامه بارگذاری نشدند. فایل run_net_speed_v2_2.bat را اجرا کنید.\n"
        + str(exc)
    ) from exc

from settings_dialog import SettingsDialog
from speed_panel import SpeedPanel, app_icon, font, symbol
from speed_settings import (
    ALL_ADAPTERS, APP_NAME, APP_ORGANIZATION, Preferences, ui_family,
)


# ============================================================
# Windows API
# ============================================================

IS_WINDOWS = sys.platform == "win32"

# Keep constants at module scope so Pylance/Pyright can resolve them even
# when the source is inspected on a non-Windows development machine.
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010

if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL

else:
    user32 = None


UPDATE_INTERVAL_MS = 1000


class PingProbe(QThread):
    """Send one ICMP echo using Windows' native API, outside the UI thread."""

    target = ""
    milliseconds: Optional[int] = None
    error_code = 0

    def run(self) -> None:
        self.milliseconds = None
        self.error_code = 0
        if not IS_WINDOWS:
            self.error_code = 50  # ERROR_NOT_SUPPORTED
            return
        try:
            api = ctypes.WinDLL("iphlpapi", use_last_error=True)
            api.IcmpCreateFile.argtypes = []
            api.IcmpCreateFile.restype = wintypes.HANDLE
            api.IcmpCloseHandle.argtypes = [wintypes.HANDLE]
            api.IcmpSendEcho.argtypes = [
                wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.WORD,
                ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
            ]
            api.IcmpSendEcho.restype = wintypes.DWORD
            handle = api.IcmpCreateFile()
            if handle in (None, ctypes.c_void_p(-1).value):
                self.error_code = ctypes.get_last_error() or 1
                return
            try:
                address = int.from_bytes(socket.inet_aton(self.target), sys.byteorder)
                reply = ctypes.create_string_buffer(256)
                count = api.IcmpSendEcho(handle, address, b"NetSpeed", 8, None,
                                         reply, len(reply), 1000)
                if count:
                    _, status, elapsed = struct.unpack_from("=III", reply)
                    if status == 0:
                        self.milliseconds = elapsed
                    else:
                        self.error_code = status
                else:
                    self.error_code = ctypes.get_last_error() or 1
            finally:
                api.IcmpCloseHandle(handle)
        except (AttributeError, OSError) as exc:
            self.error_code = getattr(exc, "winerror", None) or 1


class NetSpeedWidget(SpeedPanel):
    def __init__(self, store: QSettings | None = None) -> None:
        store = store if store is not None else QSettings(APP_ORGANIZATION, APP_NAME)
        super().__init__(Preferences.load(store))
        self.store = store
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_QuitOnClose, True)
        self.setWindowTitle("سرعت شبکه")
        self.setWindowIcon(app_icon())
        self.settings_requested.connect(self.open_settings)
        self.exit_requested.connect(self.close)
        self.compact_requested.connect(self.toggle_compact)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self.open_settings)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.toggle_compact)
        self.drag_offset: QPoint | None = None
        self.restore_position()

        self.active_adapters = frozenset()
        self.reset_measurement_baseline()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.update_network_stats)
        self.timer.start(UPDATE_INTERVAL_MS)
        self.ping_probe = PingProbe(self)
        self.ping_busy = False
        self.ping_probe.finished.connect(self.finish_ping)
        self.ping_timer = QTimer(self)
        self.ping_timer.timeout.connect(self.start_ping)
        self.configure_ping()

    def configure_ping(self) -> None:
        self.ping_timer.stop()
        self.ping_text = "…"
        self.ping_hint = ""
        if self.prefs.show_ping and not self.prefs.compact:
            self.ping_timer.start(self.prefs.ping_interval * 1000)
            self.start_ping()

    def start_ping(self) -> None:
        if self.ping_timer.isActive() and not self.ping_busy:
            self.ping_busy = True
            self.ping_probe.target = self.prefs.ping_target
            self.ping_probe.start()

    def finish_ping(self) -> None:
        self.ping_busy = False
        if not self.ping_timer.isActive():
            return
        if self.ping_probe.target != self.prefs.ping_target:
            self.start_ping()
            return
        ms = self.ping_probe.milliseconds
        self.ping_hint = ""
        if ms is not None:
            self.ping_text = "<1 ms" if ms == 0 else f"{ms} ms"
        elif self.ping_probe.error_code == 5:
            self.ping_text = "بدون مجوز"
            self.ping_hint = "ویندوز اجازهٔ ارسال پینگ را نداد."
        elif self.ping_probe.error_code == 11010:
            self.ping_text = "بی‌پاسخ"
            self.ping_hint = "در یک ثانیه پاسخی نرسید. ممکن است مقصد به پینگ پاسخ ندهد."
        else:
            self.ping_text = "ناموفق"
            self.ping_hint = "پینگ انجام نشد. اتصال شبکه یا مقصد پینگ را بررسی کنید."
        self.update()

    def stop_ping(self) -> None:
        self.ping_timer.stop()
        self.ping_probe.wait()

    @staticmethod
    def get_adapter_names() -> list[str]:
        try:
            counters = psutil.net_io_counters(pernic=True, nowrap=True) or {}
            return sorted(counters.keys(), key=str.casefold)
        except (psutil.Error, OSError):
            return []

    def read_selected_counters(self) -> Optional[tuple[int, int]]:
        try:
            counters = psutil.net_io_counters(pernic=True, nowrap=True) or {}
        except (psutil.Error, OSError):
            counters = {}
        if self.prefs.adapter != ALL_ADAPTERS:
            item = counters.get(self.prefs.adapter)
            counters = {self.prefs.adapter: item} if item is not None else {}
        self.active_adapters = frozenset(counters)
        if not counters:
            return None
        return (sum(item.bytes_recv for item in counters.values()),
                sum(item.bytes_sent for item in counters.values()))

    def reset_measurement_baseline(self) -> None:
        self.totals = self.read_selected_counters()
        self.last_sample_time = time.perf_counter()
        self.history.clear()
        self.rates = None
        self.update()

    def update_network_stats(self) -> None:
        now = time.perf_counter()
        elapsed = now - self.last_sample_time
        if elapsed <= 0:
            return
        previous = self.totals
        last_adapters = self.active_adapters
        self.totals = self.read_selected_counters()
        self.last_sample_time = now
        # A newly added interface may already have gigabytes on its counter.
        # Reset the baseline so an adapter change cannot cause a false spike.
        if (previous is None or self.totals is None or last_adapters != self.active_adapters
                or elapsed > 5):
            self.rates = None
            self.history.clear()
        else:
            received, sent = self.totals
            self.rates = (max(0, received - previous[0]) / elapsed,
                          max(0, sent - previous[1]) / elapsed)
            self.history.append(self.rates)
        self.setAccessibleDescription(
            f"{self.adapter_caption()}، دانلود {self.display_speed(0)}، آپلود {self.display_speed(1)}"
        )
        self.update()

    def open_settings(self) -> None:
        self.drag_offset = None
        dialog = SettingsDialog(self.prefs, self.get_adapter_names, self)
        area = self.screen().availableGeometry()
        dialog.move(area.center() - dialog.rect().center())
        if dialog.exec() == QDialog.Accepted:
            self.apply_settings(dialog.draft)
        dialog.deleteLater()

    def apply_settings(self, prefs: Preferences) -> None:
        old = self.prefs
        size = self.size()
        position = self.pos()
        area = self.screen().availableGeometry()
        self.set_preferences(prefs)
        if old.adapter != prefs.adapter:
            self.reset_measurement_baseline()
        if (old.show_ping, old.ping_target, old.ping_interval, old.compact) != (
            prefs.show_ping, prefs.ping_target, prefs.ping_interval, prefs.compact
        ):
            self.configure_ping()
        # Keep a widget near the bottom or right edge anchored when resized.
        if position.y() + size.height() // 2 > area.center().y():
            position.setY(position.y() + size.height() - self.height())
        if position.x() + size.width() // 2 > area.center().x():
            position.setX(position.x() + size.width() - self.width())
        self.move_within_screen(position)
        self.save_settings()

    def toggle_compact(self) -> None:
        self.apply_settings(replace(self.prefs, compact=not self.prefs.compact))

    def toggle_lock(self) -> None:
        self.apply_settings(replace(self.prefs, locked=not self.prefs.locked))

    def place_near_clock(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return

        available = screen.availableGeometry()
        x = available.right() - self.width() - 220 + 1
        y = available.bottom() - self.height() - 4 + 1
        self.move_within_screen(QPoint(max(available.left(), x), max(available.top(), y)))
        self.save_settings()

    def restore_position(self) -> None:
        saved_position = self.store.value("position")

        if not isinstance(saved_position, QPoint):
            self.place_near_clock()
            return

        self.move_within_screen(saved_position)

    def move_within_screen(self, saved_position: QPoint) -> None:
        target_screen = next(
            (
                screen
                for screen in QApplication.screens()
                if screen.geometry().contains(saved_position)
            ),
            QApplication.primaryScreen(),
        )

        if target_screen is None:
            self.move(saved_position)
            return

        area = target_screen.availableGeometry()
        max_x = max(area.left(), area.right() - self.width() + 1)
        max_y = max(area.top(), area.bottom() - self.height() + 1)
        x = max(area.left(), min(saved_position.x(), max_x))
        y = max(area.top(), min(saved_position.y(), max_y))
        self.move(x, y)

    def save_settings(self) -> None:
        self.store.setValue("position", self.pos())
        self.prefs.save(self.store)
        self.store.sync()

    def keep_on_top(self) -> None:
        if user32 is None:
            return

        try:
            hwnd = wintypes.HWND(int(self.winId()))
            success = user32.SetWindowPos(
                hwnd,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )
            if not success:
                error_code = ctypes.get_last_error()
                print(f"SetWindowPos failed: Windows error {error_code}")
        except (AttributeError, OSError, TypeError, ValueError) as exc:
            print(f"Could not set window topmost: {exc}")

    def showEvent(self, event) -> None:  # noqa: N802 - Qt event name
        super().showEvent(event)
        QTimer.singleShot(0, self.keep_on_top)

    # --------------------------------------------------------
    # Mouse dragging
    # --------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self.prefs.locked:
            self.drag_offset = event.globalPosition().toPoint() - self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.LeftButton and self.drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self.drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.drag_offset is not None:
            self.drag_offset = None
            self.move_within_screen(self.pos())
            self.save_settings()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.open_settings()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def build_context_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setLayoutDirection(Qt.RightToLeft)
        menu.setFont(font(ui_family(), 14))
        menu.setStyleSheet("""
            QMenu { background: white; color: #233850; border: 1px solid #D6DFEB; padding: 5px; }
            QMenu::item { padding: 7px 30px; border-radius: 5px; }
            QMenu::item:selected { background: #E1F6F1; color: #006C61; }
            QMenu::separator { height: 1px; margin: 4px; background: #E5EAF1; }
        """)

        def item(icon_name, title, slot):
            icon = QIcon(symbol(icon_name, "#405772"))
            menu.addAction(icon, title, slot)

        item("gear", "تنظیمات", self.open_settings)
        if self.prefs.compact:
            item("expand", "نمایش کامل", self.toggle_compact)
        else:
            item("compact", "نمایش فشرده", self.toggle_compact)
        item("lock", "باز کردن قفل ویجت" if self.prefs.locked else "قفل کردن جای ویجت",
             self.toggle_lock)
        item("corner", "انتقال به کنار ساعت", self.place_near_clock)
        item("refresh", "بررسی دوبارهٔ کارت شبکه", self.reset_measurement_baseline)
        menu.addSeparator()
        item("close", "خروج از برنامه", self.close)
        return menu

    def contextMenuEvent(self, event) -> None:
        menu = self.build_context_menu()
        menu.exec(event.globalPos())
        menu.deleteLater()

    def closeEvent(self, event) -> None:
        self.timer.stop()
        self.stop_ping()
        self.save_settings()
        super().closeEvent(event)


def check_installation() -> int:
    """Render the main windows without changing user settings or sending a ping."""
    tmp = QTemporaryDir()
    if not tmp.isValid():
        return 1
    store = QSettings(tmp.filePath("check.ini"), QSettings.IniFormat)
    store.setValue("show_ping", False)
    widget = NetSpeedWidget(store)
    dialog = SettingsDialog(widget.prefs, widget.get_adapter_names, widget)
    valid = not widget.grab().isNull() and not dialog.grab().isNull()
    widget.toggle_compact()
    valid = valid and widget.prefs.compact and not widget.grab().isNull()
    widget.close()
    return 0 if valid else 1


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ORGANIZATION)
    app.setWindowIcon(app_icon())
    translator = QTranslator(app)
    if translator.load("qtbase_fa", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    QToolTip.setFont(font(ui_family(), 14))
    if sys.argv[1:] == ["--check"]:
        sys.exit(check_installation())
    widget = NetSpeedWidget()
    app.aboutToQuit.connect(widget.save_settings)
    app.aboutToQuit.connect(widget.stop_ping)
    widget.show()
    sys.exit(app.exec())
