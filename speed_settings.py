"""Widget preferences, compatible with the original Windows settings store."""
from __future__ import annotations

from dataclasses import dataclass, field, fields

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QFontDatabase


APP_ORGANIZATION = "NetSpeedTools"
APP_NAME = "NetSpeedWidgetV2_2"
ALL_ADAPTERS = "__all_adapters__"
PING_TARGETS = {
    "1.1.1.1": "Cloudflare",
    "8.8.8.8": "Google",
    "9.9.9.9": "Quad9",
    "127.0.0.1": "همین رایانه",
}


def ui_family() -> str:
    # Use an installed Persian typeface when available. No font downloads.
    for family in ("Vazirmatn", "Vazir", "Shabnam", "Segoe UI"):
        if QFontDatabase.hasFamily(family):
            return family
    return "Tahoma"


def fa(value: object) -> str:
    return str(value).translate(str.maketrans("0123456789%", "۰۱۲۳۴۵۶۷۸۹٪"))


DARK = dict(
    background_color="#101827", text_color="#F3F7FF",
    download_color="#46E2C1", upload_color="#BAA3FF",
    border_color="#FFFFFF", border_opacity=15, background_opacity=100,
)
PRESETS = {
    "dark": DARK,
    "glass": dict(DARK, background_color="#061423", background_opacity=78, border_opacity=30),
    "light": dict(
        background_color="#F9FBFF", text_color="#15243B",
        download_color="#007E6D", upload_color="#7041BD",
        border_color="#536684", border_opacity=26, background_opacity=100,
    ),
}


@dataclass
class Preferences:
    adapter: str = ALL_ADAPTERS
    compact: bool = False
    bits: bool = False
    show_chart: bool = True
    chart_points: int = 60
    show_totals: bool = True
    locked: bool = False
    show_ping: bool = True
    ping_target: str = "1.1.1.1"
    ping_interval: int = 5
    size_scale: int = 100
    font_family: str = field(default_factory=ui_family)
    font_size: int = 10
    corner_radius: int = 16
    background_style: str = "dark"
    background_color: str = DARK["background_color"]
    text_color: str = DARK["text_color"]
    download_color: str = DARK["download_color"]
    upload_color: str = DARK["upload_color"]
    border_color: str = DARK["border_color"]
    border_opacity: int = DARK["border_opacity"]
    background_opacity: int = DARK["background_opacity"]

    @classmethod
    def load(cls, store: QSettings) -> Preferences:
        prefs = cls()
        for item in fields(prefs):
            key = item.name
            default = getattr(prefs, key)
            if not store.contains(key):
                continue
            raw = store.value(key)
            if isinstance(default, bool):
                if str(raw).lower() in {"true", "false", "0", "1"}:
                    setattr(prefs, key, str(raw).lower() in {"true", "1"})
            elif key in LIMITS:
                try:
                    lo, hi = LIMITS[key]
                    setattr(prefs, key, max(lo, min(hi, int(raw))))
                except (TypeError, ValueError, OverflowError):
                    pass
            elif key.endswith("_color"):
                color = QColor(str(raw))
                if color.isValid():
                    setattr(prefs, key, color.name().upper())
            elif isinstance(raw, str) and raw.strip():
                setattr(prefs, key, raw)
        if prefs.background_style not in (*PRESETS, "custom"):
            prefs.background_style = "custom"
        if prefs.ping_target not in PING_TARGETS:
            prefs.ping_target = "1.1.1.1"
        return prefs

    def save(self, store: QSettings) -> None:
        for item in fields(self):
            store.setValue(item.name, getattr(self, item.name))


LIMITS = {
    "size_scale": (80, 160), "font_size": (8, 18), "corner_radius": (0, 30),
    "chart_points": (20, 180), "ping_interval": (1, 60),
    "background_opacity": (10, 100), "border_opacity": (0, 100),
}


def format_rate(bytes_per_second: float, bits: bool = False) -> str:
    value = max(0.0, float(bytes_per_second))
    if bits:
        value *= 8
        units, step = ("bps", "Kbps", "Mbps", "Gbps", "Tbps"), 1000
    else:
        units, step = ("B/s", "KB/s", "MB/s", "GB/s", "TB/s"), 1024
    for i, unit in enumerate(units):
        decimals = min(i, 2)
        if round(value, decimals) < step or unit == units[-1]:
            return f"{value:.{decimals}f} {unit}"
        value /= step


def format_bytes(value: int) -> str:
    amount = float(max(0, value))
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if round(amount, 2) < 1024 or unit == "PB":
            return f"{amount:.{0 if unit == 'B' else 2}f} {unit}"
        amount /= 1024
