"""The desktop monitor and its settings preview share the same renderer."""
from __future__ import annotations

from collections import deque
from functools import lru_cache

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QIcon, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QToolButton, QToolTip, QWidget

from speed_settings import ALL_ADAPTERS, PING_TARGETS, Preferences, fa, format_bytes, format_rate


# The symbols are paths on a 24 x 24 grid, so they also work without an icon font.
PATHS = {
    "pulse": "M2 12h5l3-9 4 18 3-9h5",
    "down": "M12 3v17m-7-7 7 7 7-7",
    "up": "M12 21V4m-7 7 7-7 7 7",
    "chevron": "m6 9 6 6 6-6",
    "close": "m6 6 12 12M6 18 18 6",
    "compact": "M4 12h16M8 3l4 4 4-4M8 21l4-4 4 4",
    "expand": "M4 12h16M8 7l4-4 4 4M8 17l4 4 4-4",
    "gear": ("M9.5 4 10 2h4l.5 2 2.4 1.4 2.1-.6 2 3.5-1.6 1.5v4.4l1.6 1.5-2 3.5-2.1-.6"
             "-2.4 1.4-.5 2h-4l-.5-2-2.4-1.4-2.1.6-2-3.5 1.6-1.5V9.8L3 8.3l2-3.5 2.1.6Z "
             "M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0"),
    "network": "M4 20v-3m5 3v-7m5 7V9m5 11V4",
    "clock": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
    "lock": "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3m-4 4v3",
    "reset": "M3 4v6h6M3 10a9 9 0 1 1 2 8",
    "refresh": "M3 5v5h5m8 4h5v5M3 10a9 9 0 0 1 17-2M21 14a9 9 0 0 1-17 2",
    "eye": ("M2 12Q12 -3 22 12 12 27 2 12Z"
            "M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0"),
    "corner": "M4 4h7a9 9 0 0 1 9 9v7M4 20h9m-9 0v-9",
    "sliders": ("M3 7h3m6 0h9M3 17h9m6 0h3M12 7a3 3 0 1 1-6 0 3 3 0 1 1 6 0"
                "M18 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0"),
}


@lru_cache(maxsize=128)
def symbol(name: str, color: str, size: int = 18) -> QPixmap:
    width = 2.5 if name in {"network", "pulse", "up", "down"} else 1.8
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path fill="none" stroke="{color}" stroke-width="{width}" '
           f'stroke-linejoin="round" stroke-linecap="round" d="{PATHS[name]}"/></svg>')
    pm = QPixmap(size * 3, size * 3)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    pm.setDevicePixelRatio(3)
    return pm


# The same artwork is rendered into the Windows ICO and the running Qt windows.
_APP_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
<defs>
 <linearGradient id="frame" x1="0.15" y1="0" x2="0.7" y2="1">
  <stop stop-color="#6574bb"/><stop offset=".44" stop-color="#233558"/><stop offset="1" stop-color="#050d23"/>
 </linearGradient>
 <linearGradient id="base" x1="0.2" y1="0" x2=".8" y2="1">
  <stop stop-color="#283869"/><stop offset=".54" stop-color="#121e40"/><stop offset="1" stop-color="#09112c"/>
 </linearGradient>
 <linearGradient id="gauge" x1="0" y1=".4" x2="1" y2=".38">
  <stop stop-color="#c29eff"/><stop offset=".23" stop-color="#9576ff"/><stop offset=".58" stop-color="#539bff"/><stop offset="1" stop-color="#4efad3"/>
 </linearGradient>
 <linearGradient id="needle" x1="0" y1="1" x2="1" y2=".1">
  <stop stop-color="#cef0ff"/><stop offset=".6" stop-color="#ffffff"/>
 </linearGradient>
</defs>
<rect x="1" y="1" width="126" height="126" rx="31" fill="url(#frame)"/>
<rect x="2.5" y="2.6" width="123" height="120.5" rx="29.5" fill="url(#base)"/>
<path d="M25 92 A45 45 0 1 1 103 92" fill="none" stroke="#01092a" stroke-width="16" stroke-linecap="round" transform="translate(0 3)"/>
<path d="M25 92 A45 45 0 1 1 103 92" fill="none" stroke="url(#gauge)" stroke-width="14" stroke-linecap="round"/>
{ticks}
<path d="M58 56.9 L87.6 44.6 Q90.2 43.5 89.2 46.2 L76.8 75.7 A14.3 14.3 0 1 1 58 56.9Z" fill="#060d2a" transform="translate(0 2)"/>
<path d="M58 56.9 L87.6 44.6 Q90.2 43.5 89.2 46.2 L76.8 75.7 A14.3 14.3 0 1 1 58 56.9Z" fill="url(#needle)"/>
<circle cx="64" cy="70" r="5.6" fill="#18284e"/>
<g fill="none" stroke-width="7" stroke-linecap="round" stroke-linejoin="round">
 <path d="M49 109V93M41 101L49 93L57 101" stroke="#bc99ff"/>
 <path d="M79 93V109M71 101L79 109L87 101" stroke="#4cf6cf"/>
</g></svg>"""
_DIAL_MARKS = ('<path d="M31 70h5m5-23 3.5 3.5M64 37v5m28 28h5" fill="none" '
               'stroke="#9bbceb" stroke-width="3.5" stroke-linecap="round"/>')


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256):
        # Omit dial markings at small sizes to keep the needle and arrows clear.
        svg = _APP_ICON_SVG.format(ticks=_DIAL_MARKS if size >= 40 else "")
        pm = QPixmap(size * 4, size * 4)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        QSvgRenderer(svg.encode()).render(p)
        p.end()
        icon.addPixmap(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return icon


def with_alpha(color: str, opacity: float) -> QColor:
    result = QColor(color)
    result.setAlphaF(opacity)
    return result


def font(family: str, pixels: int, weight=QFont.Normal) -> QFont:
    result = QFont(family)
    result.setPixelSize(pixels)
    result.setWeight(weight)
    result.setHintingPreference(QFont.PreferNoHinting)
    return result


class SpeedPanel(QWidget):
    """Draw in logical coordinates, keeping the numeric values in LTR order."""

    settings_requested = Signal()
    compact_requested = Signal()
    exit_requested = Signal()
    WIDTH = 324

    def __init__(self, prefs: Preferences, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.prefs = prefs
        self.history = deque(maxlen=prefs.chart_points)
        self.rates = None
        self.totals = None
        self.ping_text = "…"
        self.ping_hint = ""
        self.setMouseTracking(True)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setAccessibleName("سرعت شبکه")
        self.buttons = []
        for action in (self.exit_requested, self.settings_requested, self.compact_requested):
            button = QToolButton(self)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(action.emit)
            self.buttons.append(button)
        self.set_preferences(prefs)

    def set_preferences(self, prefs: Preferences) -> None:
        self.prefs = cfg = prefs
        if self.history.maxlen != cfg.chart_points:
            self.history = deque(self.history, maxlen=cfg.chart_points)
        # Reserve extra room for large type without making the controls huge.
        self.scale = cfg.size_scale / 100 * (1 + (cfg.font_size - 10) * .065)
        self.type_scale = cfg.font_size / (10 * (1 + (cfg.font_size - 10) * .065))
        self.chart_top = 132 if cfg.show_totals else 108
        self.footer_top = self.chart_top + (62 if cfg.show_chart else 4)
        self.panel_height = 48 if cfg.compact else self.footer_top + 42
        self.setFixedSize(round(self.WIDTH * self.scale), round(self.panel_height * self.scale))
        self.setCursor(Qt.ArrowCursor if cfg.locked else Qt.SizeAllCursor)
        self.buttons[0].setObjectName("exit")
        self.setStyleSheet(
            "QToolButton {background: transparent; border: 0; border-radius: 6px;}"
            "QToolButton:hover, QToolButton:focus {background: rgba(130,150,180,48);}"
            "QToolButton:pressed {background: rgba(130,150,180,82);}"
            "QToolButton#exit:hover {background: rgba(245,95,105,98);}"
        )
        self.buttons[0].setVisible(not cfg.compact)
        specs = [
            ("close", "خروج از برنامه"),
            ("gear", "تنظیمات"),
            ("expand", "نمایش کامل") if cfg.compact else ("compact", "نمایش فشرده"),
        ]
        for i, (button, (name, hint)) in enumerate(zip(self.buttons, specs)):
            x = 10 + (i - int(cfg.compact)) * 30
            button.setGeometry(round(x*self.scale), round(10*self.scale),
                               round(28*self.scale), round(28*self.scale))
            button.setIcon(QIcon(symbol(name, cfg.text_color, 22)))
            button.setIconSize(QSize(17, 17) * self.scale)
            shortcut = ("", "    (Ctrl+,)", "    (Ctrl+M)")[i]
            button.setToolTip(hint + shortcut)
            button.setAccessibleName(hint)
        self.update()

    def display_speed(self, index: int) -> str:
        return "—" if self.rates is None else format_rate(self.rates[index], self.prefs.bits)

    def adapter_caption(self) -> str:
        if self.totals is None:
            return "کارت در دسترس نیست"
        return "همهٔ کارت‌ها" if self.prefs.adapter == ALL_ADAPTERS else self.prefs.adapter

    def paintEvent(self, event) -> None:
        cfg = self.prefs
        p = QPainter(self)
        # A Persian Qt translator can set the *application* direction to RTL.
        # The panel uses absolute positions, even when hosted by an RTL dialog.
        p.setLayoutDirection(Qt.LeftToRight)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(self.width() / self.WIDTH, self.height() / self.panel_height)
        rect = QRectF(0.5, 0.5, self.WIDTH - 1, self.panel_height - 1)
        p.setBrush(with_alpha(cfg.background_color, cfg.background_opacity / 100))
        p.setPen(QPen(with_alpha(cfg.border_color, cfg.border_opacity / 100), 1))
        p.drawRoundedRect(rect, cfg.corner_radius, cfg.corner_radius)

        self.ink = QColor(cfg.text_color)
        self.muted = with_alpha(cfg.text_color, .76)
        self.divider = QPen(with_alpha(cfg.text_color, .13), 1)
        if cfg.compact:
            for i, x in enumerate((259, 133)):
                self._draw_column(p, i, x)
            p.setPen(self.divider)
            p.drawLine(196, 13, 196, 35)
        else:
            self._draw_heading(p)
            self._draw_column(p, 0, 239)
            self._draw_column(p, 1, 85)
            p.setPen(self.divider)
            p.drawLine(162, 55, 162, self.chart_top - 16)
            if cfg.show_chart:
                self._draw_chart(p)
            self._draw_footer(p)
        p.end()

    def _type(self, size, weight=QFont.Normal, numeric=False):
        family = "Segoe UI" if numeric else self.prefs.font_family
        return font(family, round(size * self.type_scale), weight)

    def _draw_heading(self, p: QPainter) -> None:
        cfg = self.prefs
        p.drawPixmap(285, 12, symbol("pulse", cfg.download_color, 24))
        p.setFont(self._type(16, QFont.Bold))
        p.setPen(self.ink)
        p.drawText(QRectF(130, 4, 147, 40), Qt.AlignVCenter | Qt.AlignRight, "سرعت شبکه")
        if cfg.locked:
            x = 256 - p.fontMetrics().horizontalAdvance("سرعت شبکه")
            p.drawPixmap(x, 17, symbol("lock", cfg.text_color, 14))

    def _draw_column(self, p: QPainter, i: int, x: int) -> None:
        cfg = self.prefs
        color = cfg.upload_color if i else cfg.download_color
        arrow = "up" if i else "down"
        label = "آپلود" if i else "دانلود"
        if cfg.compact:
            p.drawPixmap(x + 38, 16, symbol(arrow, color, 16))
        else:
            p.setFont(self._type(14, QFont.DemiBold))
            p.setPen(QColor(color))
            w = p.fontMetrics().horizontalAdvance(label)
            p.drawText(QRectF(x - 70, 46, 120, 26), Qt.AlignCenter, label)
            p.drawPixmap(x - 6 + w // 2, 51, symbol(arrow, color, 16))

        # Paint both parts on the same baseline. Persian labels should never
        # change the order of the number and its Latin unit.
        number, _, unit = self.display_speed(i).partition(" ")
        unit_font = self._type(11 if cfg.compact else 13, QFont.DemiBold, True)
        unit_width = QFontMetricsF(unit_font).horizontalAdvance(unit)
        size = 17 if cfg.compact else 25
        gap = 4 if cfg.compact else 5
        max_width = 92 if cfg.compact else 142
        while True:
            digits = self._type(size, QFont.DemiBold, True)
            value_width = QFontMetricsF(digits).horizontalAdvance(number)
            width = value_width + (gap + unit_width if unit else 0)
            if width <= max_width or size <= 10:
                break
            size -= 1
        start = x - (10 if cfg.compact else 0) - width / 2
        y = 30 if cfg.compact else 95
        p.setFont(digits)
        p.setPen(self.ink)
        p.drawText(QPointF(start, y), number)
        p.setFont(unit_font)
        p.setPen(self.muted)
        p.drawText(QPointF(start + value_width + gap, y), unit)
        if cfg.show_totals and not cfg.compact:
            value = format_bytes(self.totals[i]) if self.totals is not None else "—"
            p.setFont(self._type(12))
            p.drawText(QRectF(x - 75, 101, 150, 25), Qt.AlignCenter, f"\u202bمجموع  \u2066{value}\u2069\u202c")

    def chart_span(self) -> int:
        # Expand the time axis as new points arrive after launching the app.
        return max(10, len(self.history)) - 1

    def _draw_chart(self, p: QPainter) -> None:
        cfg = self.prefs
        y = self.chart_top
        if not self.history:
            p.setFont(self._type(13))
            p.setPen(self.muted)
            message = ("در حال اندازه‌گیری سرعت…" if self.totals is not None
                       else "کارت شبکه را در تنظیمات بررسی کنید.")
            p.drawText(QRectF(8, y, self.WIDTH - 16, 48), Qt.AlignCenter,
                       f"\u202b{message}\u202c")
            return
        pen = QPen(with_alpha(cfg.text_color, .15), 1)
        pen.setDashPattern([3, 5])
        p.setPen(pen)
        for offset in (3, 25, 47):
            p.drawLine(17, y + offset, 307, y + offset)
        peak = max(1.0, max(max(pair) for pair in self.history))
        spacing = 290 / self.chart_span()
        for i, color in ((0, cfg.download_color), (1, cfg.upload_color)):
            points = [
                QPointF(307 - spacing * (len(self.history) - n - 1), y + 48 - 45 * pair[i] / peak)
                for n, pair in enumerate(self.history)
            ]
            path = QPainterPath(points[0])
            for a, b in zip(points, points[1:]):
                dx = spacing * .34
                path.cubicTo(a.x() + dx, a.y(), b.x() - dx, b.y(), b.x(), b.y())
            area = QPainterPath(path)
            area.lineTo(307, y + 53)
            area.lineTo(points[0].x(), y + 53)
            area.closeSubpath()
            gradient = QLinearGradient(0, y, 0, y + 53)
            gradient.setColorAt(0, with_alpha(color, .28))
            gradient.setColorAt(1, with_alpha(color, 0))
            p.fillPath(area, gradient)
            p.strokePath(path, QPen(QColor(color), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setPen(Qt.NoPen)
            p.setBrush(with_alpha(color, .2))
            p.drawEllipse(points[-1], 5.2, 5.2)
            p.setBrush(QColor(color))
            p.drawEllipse(points[-1], 2.7, 2.7)

    def _draw_footer(self, p: QPainter) -> None:
        cfg = self.prefs
        y = self.footer_top
        p.setPen(self.divider)
        p.drawLine(16, y, 308, y)
        p.drawPixmap(291, y + 12, symbol("network", cfg.text_color, 17))
        p.setPen(self.muted)
        p.setFont(self._type(13, QFont.Medium))
        start = 16
        if cfg.show_ping:
            ping = f"\u202bپینگ  \u2066{self.ping_text}\u2069\u202c"
            p.drawPixmap(16, y + 12, symbol("clock", cfg.text_color, 17))
            p.drawText(QRectF(39, y, 141, 40), Qt.AlignVCenter | Qt.AlignLeft, ping)
            start = 52 + p.fontMetrics().horizontalAdvance(ping)
        width = 278 - start + 6
        name = p.fontMetrics().elidedText(self.adapter_caption(), Qt.ElideMiddle, width)
        p.drawText(QRectF(start, y, width, 40), Qt.AlignVCenter | Qt.AlignRight, name)

    def event(self, event) -> bool:
        if event.type() == QEvent.ToolTip:
            x, y = event.pos().x() / self.scale, event.pos().y() / self.scale
            cfg = self.prefs
            hint = "برای تنظیمات دوبار کلیک کنید."
            if not cfg.locked:
                hint += "\nبرای جابه‌جایی، ویجت را بکشید."
            if cfg.compact:
                hint = "دانلود و آپلود\n" + hint
            elif y >= self.footer_top:
                if cfg.show_ping and x < 150:
                    name = PING_TARGETS[cfg.ping_target]
                    hint = f"زمان رفت‌وبرگشت تا {name}  ({cfg.ping_target})"
                    if self.ping_hint:
                        hint += "\n" + self.ping_hint
                else:
                    hint = "همهٔ کارت‌های شبکه" if cfg.adapter == ALL_ADAPTERS else cfg.adapter
                    if self.totals is None:
                        hint += "\nکارت شبکه را در تنظیمات بررسی کنید."
            elif cfg.show_chart and y >= self.chart_top:
                offset = round((307 - x) / 290 * self.chart_span())
                if 0 <= offset < len(self.history):
                    down, up = self.history[-offset-1]
                    when = f"{fa(offset)} ثانیه پیش" if offset else "اکنون"
                    hint = (f"{when}\nدانلود   \u2066{format_rate(down, cfg.bits)}\u2069"
                            f"\nآپلود   \u2066{format_rate(up, cfg.bits)}\u2069")
                else:
                    hint = f"سرعت دانلود و آپلود در {fa(cfg.chart_points)} ثانیهٔ اخیر"
            elif cfg.show_totals and y > 100:
                hint = "حجم کل بر اساس شمارندهٔ کارت شبکه است. با راه‌اندازی دوباره ممکن است صفر شود."
            elif y > 44:
                hint = "بیت بر ثانیه" if cfg.bits else "بایت بر ثانیه"
            QToolTip.showText(event.globalPos(), hint, self)
            return True
        return super().event(event)
