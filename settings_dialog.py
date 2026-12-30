"""Right-to-left settings editor with an isolated, non-networked preview."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QTabBar,
    QStyle, QStyleOptionComboBox, QStylePainter, QVBoxLayout, QWidget,
)

from speed_panel import SpeedPanel, font, symbol, with_alpha
from speed_settings import (
    ALL_ADAPTERS, LIMITS, PING_TARGETS, PRESETS, Preferences, fa, ui_family,
)


STYLE = """
QDialog#settings, QWidget#page, QScrollArea, QStackedWidget { background: white; border: 0; }
QWidget { color: #17283F; }
QLabel { background: transparent; }
QLabel#hint { color: #50637D; font-size: 14px; }
QLabel#warning { color: #AE4319; font-size: 14px; }
QLabel#number { color: #006E67; font-size: 13px; font-weight: 600;
    background: #E8F7F4; border-radius: 6px; padding: 3px 4px; }
QFrame#line { background: #E5EAF1; border: 0; }
QTabBar { background: #F0F4F8; border-radius: 10px; }
QTabBar::tab { background: transparent; color: #53647C; font-weight: 500;
    font-size: 14px; padding: 6px 6px; margin: 4px; border-radius: 7px; }
QTabBar::tab:hover { color: #006D63; background: #E0EBF0; }
QTabBar::tab:selected { background: white; border: 1px solid #DCE4EB;
    color: #006D63; font-weight: bold; padding: 5px 5px; }
QTabBar::tab:focus { border: 1px solid #00877C; }
QTabBar::tear { width: 0; }
QTabBar::scroller { width: 22px; }
QPushButton, QComboBox { background: white; color: #273B55; border: 1px solid #CFD9E5;
    border-radius: 8px; padding: 6px 12px; min-height: 23px; font-size: 14px; }
QPushButton:hover, QComboBox:hover { background: #F2FBFA; border-color: #78B9B2; }
QPushButton:focus, QComboBox:focus { border: 2px solid #138D82; padding: 5px 11px; }
QPushButton:pressed { background: #DAF3EE; }
QPushButton:disabled, QComboBox:disabled, QLabel:disabled, QLabel#number:disabled,
QLabel#hint:disabled { color: #8796A8; }
QPushButton#save { color: white; background: #00796F; border-color: #00796F;
    padding: 8px 20px; font-weight: bold; }
QPushButton#save:hover { background: #006A60; }
QPushButton#save:focus { border: 2px solid #044D48; padding: 7px 19px; }
QPushButton#cancel { padding: 8px 20px; }
QPushButton#reset { color: #52657D; border-color: transparent; padding: 8px 6px; }
QPushButton#reset:hover { color: #26435D; background: #F1F4F8; }
QPushButton#reset:focus { border-color: #00796F; }
QPushButton#refresh { padding: 6px 4px; }
QPushButton#theme { padding: 6px 4px; }
QPushButton#theme:checked { background: #E8F7F4; color: #006E64; border-color: #009183; }
QPushButton#color { font-family: "Segoe UI"; font-size: 13px; font-weight: 600; }
QComboBox { padding-left: 26px; }
QComboBox:focus { padding-left: 25px; }
QComboBox::drop-down { border: none; width: 0; }
QComboBox QAbstractItemView { background: white; color: #1D304B;
    outline: none; selection-background-color: #DCF4EF; selection-color: #00635B;
    border: 1px solid #CDDAE3; padding: 3px; }
QComboBox QAbstractItemView::item { min-height: 31px; padding: 0 6px; }
QSlider::groove:horizontal { height: 5px; border-radius: 2px; background: #E0E7EF; }
QSlider::sub-page:horizontal { background: #009B8B; border-radius: 2px; }
QSlider::handle:horizontal { background: white; border: 2px solid #008478; margin: -6px 0;
    width: 13px; border-radius: 8px; }
QSlider::handle:horizontal:focus, QSlider::handle:horizontal:hover { background: #B7F4EC; }
QSlider::sub-page:horizontal:disabled { background: #CCD5E0; }
QSlider::handle:horizontal:disabled { border-color: #B6C2D0; }
QScrollBar:vertical { width: 6px; margin: 0; background: transparent; }
QScrollBar::handle:vertical { background: #C0CFDC; min-height: 26px; border-radius: 3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


class Switch(QCheckBox):
    """Keep the native check box semantics and keyboard behavior."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.setText(title)
        self.setFont(font(ui_family(), 15, QFont.Medium))
        self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(29)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#17283F" if self.isEnabled() else "#8796A8"))
        p.drawText(self.rect().adjusted(52, 0, 0, 0),
                   Qt.AlignAbsolute | Qt.AlignRight | Qt.AlignVCenter, self.text())
        if not self.isEnabled():
            p.setOpacity(.45)
        active = self.isChecked()
        color = QColor("#008578" if active else "#879AB1")
        if self.underMouse():
            color = color.darker(110)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(3, 3, 40, 22), 11, 11)
        p.setBrush(Qt.white)
        p.drawEllipse(QPointF(32 if active else 14, 14), 8, 8)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#00796F"), 1.4))
            p.drawRoundedRect(QRectF(1, 1, 44, 26), 13, 13)
        p.end()


class Combo(QComboBox):
    """Draw a consistent chevron on the left, including on Windows 11."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMaxVisibleItems(12)
        self.setMinimumWidth(128)
        self.currentTextChanged.connect(self.setToolTip)

    def paintEvent(self, event) -> None:
        p = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        p.drawComplexControl(QStyle.CC_ComboBox, option)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(10, (self.height() - 16) // 2, symbol("chevron", "#577087", 16))
        p.setPen(QColor("#273B55" if self.isEnabled() else "#8796A8"))
        rect = self.rect().adjusted(35, 0, -13, 0)
        text = self.fontMetrics().elidedText(self.currentText(), Qt.ElideMiddle, rect.width())
        p.drawText(rect, Qt.AlignAbsolute | Qt.AlignRight | Qt.AlignVCenter, text)
        p.end()

    def wheelEvent(self, event) -> None:
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()


class Preview(QWidget):
    """A fixed sample makes differences in color, units and scale easy to see."""

    def __init__(self, prefs: Preferences, parent: QWidget) -> None:
        super().__init__(parent)
        self.setMinimumWidth(242)
        self.setAccessibleName("پیش‌نمایش ویجت با داده‌های نمونه")
        self.panel = SpeedPanel(prefs, self)
        self.panel.hide()
        self.panel.totals = (round(2.48 * 1024**3), round(384.6 * 1024**2))
        self.panel.rates = (round(12.48 * 1024**2), round(1.86 * 1024**2))
        self.refresh(prefs)

    def refresh(self, prefs: Preferences) -> None:
        self.panel.set_preferences(prefs)
        self.panel.ping_text = "<1 ms" if prefs.ping_target == "127.0.0.1" else "28 ms"
        # Speeds are only illustrative. Never run network probes from this view.
        down = (3, 4, 4, 7, 9, 8, 13, 14, 9, 8, 7, 8, 6, 5, 6, 4, 4, 5, 7, 8,
                7, 11, 12, 10, 14, 18, 15, 16, 11, 9, 8, 9, 6, 4, 6, 7, 5, 6, 5,
                6, 8, 10, 9, 13, 11, 10, 9, 6, 7, 6, 4, 5, 7, 9, 8, 10, 14, 15, 11, 12.48)
        up = (1, 1.5, 2.5, 2, 1, 1.5, 3, 5, 4, 6, 4, 3, 2.6, 1, 1.7, 1.2, 2, 3,
              2.7, 2, 1.5, 2, 3, 4, 6, 3, 3.2, 2.1, 1.5, 1.86)
        self.panel.history.clear()
        for i in range(-prefs.chart_points, 0):
            self.panel.history.append((down[i % len(down)], up[i % len(up)]))
        self.image = self.panel.grab()
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setLayoutDirection(Qt.LeftToRight)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        bg = QLinearGradient(0, 0, w * .6, h)
        bg.setColorAt(0, QColor("#E8F6F7"))
        bg.setColorAt(.55, QColor("#E6EFFB"))
        bg.setColorAt(1, QColor("#DEE4FC"))
        p.fillRect(self.rect(), bg)
        # Soft desktop-like background to make translucency visible.
        p.setPen(Qt.NoPen)
        for index in range(3):
            u = index * .085
            ribbon = QPainterPath(QPointF(0, h * (.52 + u)))
            ribbon.cubicTo(w*.37, h*(.75 + u), w*.56, h*(.31 + u), w, h*(.45 + u))
            ribbon.lineTo(w, h)
            ribbon.lineTo(0, h)
            ribbon.closeSubpath()
            p.fillPath(ribbon, with_alpha("#81A4E9", .115))
        factor = min(1., (w - 32) / self.panel.width(), (h - 102) / self.panel.height())
        target = QRectF(0, 0, round(factor*self.panel.width()), round(factor*self.panel.height()))
        target.moveCenter(QPointF(w // 2, h // 2))
        r = self.panel.prefs.corner_radius * self.panel.scale * factor
        shadow = target.translated(0, 6)
        for spread in range(2, 21, 2):
            p.setBrush(with_alpha("#183358", .018))
            p.drawRoundedRect(shadow.adjusted(-spread, -spread, spread, spread), r+spread, r+spread)
        p.drawPixmap(target, self.image, QRectF(self.image.rect()))
        p.setFont(font(ui_family(), 15, QFont.DemiBold))
        p.setPen(QColor("#344C68"))
        p.drawPixmap(w - 43, 26, symbol("eye", "#425D73", 20))
        p.drawText(QRectF(20, 17, w-71, 38), Qt.AlignVCenter | Qt.AlignRight, "پیش‌نمایش")
        p.setFont(font(ui_family(), 13))
        note = "اعداد و نمودار نمونه‌اند." if self.panel.prefs.show_chart and not self.panel.prefs.compact else "اعداد نمونه‌اند."
        if factor < 1:
            note += "  •  مقیاس پیش‌نمایش " + fa(f"{factor:.0%}")
        p.drawText(QRectF(6, h-49, w-12, 32), Qt.AlignCenter, note)
        p.end()


def button(text: str, name: str, callback) -> QPushButton:
    control = QPushButton(text)
    control.setObjectName(name)
    control.setCursor(Qt.PointingHandCursor)
    control.setAutoDefault(False)
    control.clicked.connect(callback)
    return control


def line() -> QFrame:
    frame = QFrame()
    frame.setObjectName("line")
    frame.setFixedHeight(1)
    return frame


class SettingsDialog(QDialog):
    def __init__(self, prefs: Preferences, adapter_names, parent: QWidget) -> None:
        super().__init__(parent)
        self.draft = replace(prefs)
        self.adapter_names = adapter_names
        self.controls = {}
        self.rows = {}
        self.swatches = {}
        self.themes = {}
        self.loading = True
        self.setWindowTitle("تنظیمات سرعت شبکه")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setObjectName("settings")
        self.setFont(font(ui_family(), 15))
        self.setStyleSheet(STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        body = QHBoxLayout()
        body.setSpacing(0)
        root.addLayout(body, 1)
        form = QVBoxLayout()
        form.setContentsMargins(26, 19, 26, 0)
        form.setSpacing(14)
        body.addLayout(form, 54)
        self.preview = Preview(self.draft, self)
        body.addWidget(self.preview, 46)

        heading = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(symbol("sliders", "#00796F", 23))
        heading.addWidget(icon)
        title = QLabel("تنظیمات ویجت")
        title.setFont(font(ui_family(), 21, QFont.Bold))
        heading.addWidget(title)
        heading.addStretch()
        form.addLayout(heading)
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(True)
        self.tabs.setCursor(Qt.PointingHandCursor)
        form.addWidget(self.tabs)
        self.pages = QStackedWidget()
        form.addWidget(self.pages, 1)
        self.tabs.currentChanged.connect(self.pages.setCurrentIndex)
        for caption, populate in (
            ("نمایش", self._display_page), ("شبکه و پینگ", self._network_page),
            ("ظاهر", self._style_page), ("رنگ‌ها", self._colors_page),
        ):
            scroll = QScrollArea()
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            page = QWidget()
            page.setObjectName("page")
            layout = QVBoxLayout(page)
            layout.setContentsMargins(2, 5, 2, 20)
            layout.setSpacing(16)
            populate(layout)
            layout.addStretch()
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
            self.tabs.addTab(caption)

        root.addWidget(line())
        actions = QHBoxLayout()
        actions.setContentsMargins(22, 14, 26, 14)
        actions.setSpacing(10)
        self.save = button("ذخیرهٔ تغییرات", "save", self.accept)
        self.save.setDefault(True)
        actions.addWidget(self.save)
        actions.addWidget(button("انصراف", "cancel", self.reject))
        actions.addStretch()
        self.reset = button(" بازگشت به پیش‌فرض‌ها", "reset", self._reset)
        self.reset.setIcon(QIcon(symbol("reset", "#536781")))
        self.reset.setToolTip("تا وقتی ذخیره نکنید، تنظیمات قبلی حفظ می‌شوند.")
        actions.addWidget(self.reset)
        root.addLayout(actions)
        self._load()
        area = self.screen().availableGeometry()
        self.resize(min(880, area.width() - 24), min(612, area.height() - 52))
        self.setMinimumSize(min(706, area.width() - 16), min(410, area.height() - 44))

    def _row(self, layout, key, title, control, hint="", expand=False) -> None:
        row = QWidget()
        inner = QVBoxLayout(row)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(10)
        if not isinstance(control, Switch):
            label = QLabel(title)
            label.setFont(font(ui_family(), 15, QFont.Medium))
            label.setBuddy(self.controls.get(key, control))
            top.addWidget(label, 0 if expand else 1)
            if expand:
                label.setMinimumWidth(118)
        top.addWidget(control, 1 if expand else 0)
        inner.addLayout(top)
        note = QLabel(hint)
        note.setObjectName("hint")
        note.setWordWrap(True)
        note.setVisible(bool(hint))
        inner.addWidget(note)
        layout.addWidget(row)
        self.rows[key] = row
        if key == "adapter":
            self.adapter_hint = note

    def _switch(self, layout, key, title, hint="") -> None:
        control = self.controls[key] = Switch(title)
        control.setAccessibleDescription(hint)
        control.toggled.connect(lambda value: self._change(key, value))
        self._row(layout, key, title, control, hint)

    def _slider(self, layout, key, title, suffix, hint="") -> None:
        box = QWidget()
        group = QHBoxLayout(box)
        group.setContentsMargins(0, 0, 0, 0)
        group.setSpacing(10)
        value = QLabel()
        value.setObjectName("number")
        value.setAlignment(Qt.AlignCenter)
        value.setFixedWidth(82)
        slider = self.controls[key] = QSlider(Qt.Horizontal)
        slider.setAccessibleName(title)
        slider.setCursor(Qt.PointingHandCursor)
        slider.setLayoutDirection(Qt.LeftToRight)
        slider.setFixedHeight(30)
        transparency = key == "background_opacity"
        lo, hi = LIMITS[key]
        if transparency:
            lo, hi = 100 - hi, 100 - lo
        slider.setRange(lo, hi)
        slider.setPageStep(1 if key == "font_size" else 5)
        group.addWidget(slider, 1)
        group.addWidget(value)

        def changed(n):
            value.setText(fa(f"{n}{suffix}"))
            self._change(key, 100-n if transparency else n)

        slider.valueChanged.connect(changed)
        changed(slider.value())
        self._row(layout, key, title, box, hint, True)

    def _combo(self, layout, key, title, choices, hint="") -> None:
        control = self.controls[key] = Combo(title)
        for text, data in choices:
            control.addItem(text, data)
        control.currentIndexChanged.connect(lambda _: self._change(key, control.currentData()))
        if key == "adapter":
            box = QWidget()
            group = QHBoxLayout(box)
            group.setContentsMargins(0, 0, 0, 0)
            group.addWidget(control, 1)
            refresh = button("", "refresh", self.refresh_adapters)
            refresh.setIcon(QIcon(symbol("refresh", "#00796F")))
            refresh.setFixedWidth(38)
            refresh.setAccessibleName("به‌روزرسانی فهرست کارت‌ها")
            refresh.setToolTip(refresh.accessibleName())
            group.addWidget(refresh)
            self._row(layout, key, title, box, hint, True)
        else:
            self._row(layout, key, title, control, hint, True)

    def _display_page(self, layout) -> None:
        self._switch(layout, "compact", "حالت فشرده",
                     "فقط سرعت دانلود و آپلود را در یک نوار باریک نشان می‌دهد.")
        self._combo(layout, "bits", "واحد سرعت", [
            ("\u202bبایت بر ثانیه  (MB/s)\u202c", False),
            ("\u202bبیت بر ثانیه  (Mbps)\u202c", True)
        ])
        layout.addWidget(line())
        self._switch(layout, "show_chart", "نمایش نمودار سرعت")
        self._slider(layout, "chart_points", "بازهٔ نمودار", " ثانیه")
        self._switch(layout, "show_totals", "حجم کل دانلود و آپلود",
                     "با راه‌اندازی دوبارهٔ رایانه ممکن است شمارنده صفر شود.")
        layout.addWidget(line())
        self._switch(layout, "locked", "قفل کردن جای ویجت",
                     "با کشیدن ماوس، ویجت جابه‌جا نمی‌شود.")

    def _network_page(self, layout) -> None:
        self._combo(layout, "adapter", "کارت شبکه", [])
        layout.addWidget(line())
        self._switch(layout, "show_ping", "نمایش پینگ",
                     "پینگ زمان رفت‌وبرگشت داده تا مقصد را به میلی‌ثانیه نشان می‌دهد.")
        self._combo(layout, "ping_target", "مقصد پینگ", [
            (f"{name}   \u2066{address}\u2069", address) for address, name in PING_TARGETS.items()
        ])
        self._slider(layout, "ping_interval", "فاصلهٔ پینگ‌ها", " ثانیه")
        self.ping_hint = QLabel()
        self.ping_hint.setObjectName("hint")
        self.ping_hint.setWordWrap(True)
        layout.addWidget(self.ping_hint)

    def _style_page(self, layout) -> None:
        self._slider(layout, "size_scale", "اندازهٔ ویجت", "%")
        families = QFontDatabase.families(QFontDatabase.WritingSystem.Arabic)
        suggested = [self.draft.font_family, ui_family(), "Vazir", "Shabnam", "Estedad",
                     "Dana", "Samim", "Segoe UI", "Tahoma"]
        preferred = [name for name in suggested if name in families or name == self.draft.font_family]
        families = dict.fromkeys(preferred + families)
        self._combo(layout, "font_family", "قلم فارسی", [(name, name) for name in families])
        self._slider(layout, "font_size", "اندازهٔ متن", "")
        layout.addWidget(line())
        self._slider(layout, "corner_radius", "گردی گوشه‌ها", " پیکسل")
        self._slider(layout, "background_opacity", "شفافیت زمینه", "%",
                     "شفافیت فقط روی پس‌زمینه اثر دارد و نوشته‌ها را محو نمی‌کند.")
        self._slider(layout, "border_opacity", "شدت حاشیه", "%",
                     "برای حذف حاشیه، مقدار را روی صفر بگذارید.")

    def _colors_page(self, layout) -> None:
        layout.setSpacing(12)
        presets = QHBoxLayout()
        presets.setSpacing(8)
        for key, name in [("dark", "تیره"), ("glass", "شیشه‌ای"), ("light", "روشن")]:
            choice = button(f"  {name}  ", "theme", lambda _, k=key: self._preset(k))
            choice.setCheckable(True)
            choice.setIcon(self._color_icon(PRESETS[key]["background_color"]))
            self.themes[key] = choice
            presets.addWidget(choice, 1)
        layout.addLayout(presets)
        note = QLabel("یک پوسته انتخاب کنید یا رنگ‌های دلخواهتان را بسازید.")
        note.setObjectName("hint")
        layout.addWidget(note)
        layout.addWidget(line())
        for key, title in (
            ("download_color", "دانلود"), ("upload_color", "آپلود"),
            ("background_color", "پس‌زمینه"), ("text_color", "نوشته‌ها"),
            ("border_color", "حاشیه"),
        ):
            control = button("", "color", lambda _, k=key, t=title: self._choose_color(k, t))
            control.setFixedWidth(142)
            control.setIconSize(QSize(20, 20))
            control.setAccessibleName("انتخاب رنگ " + title)
            control.setToolTip(control.accessibleName())
            control.setLayoutDirection(Qt.LeftToRight)
            self.swatches[key] = control
            self._row(layout, key, title, control)

    @staticmethod
    def _color_icon(color: str) -> QIcon:
        pm = QPixmap(48, 48)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(with_alpha("#41597B", .24), 2))
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(1, 1, 46, 46), 12, 12)
        p.end()
        return QIcon(pm)

    def refresh_adapters(self) -> None:
        combo = self.controls["adapter"]
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("همهٔ کارت‌های شبکه", ALL_ADAPTERS)
        self.available = self.adapter_names()
        for name in self.available:
            combo.addItem(name, name)
        if self.draft.adapter != ALL_ADAPTERS and self.draft.adapter not in self.available:
            combo.addItem(self.draft.adapter, self.draft.adapter)
        combo.setCurrentIndex(combo.findData(self.draft.adapter))
        combo.setToolTip(combo.currentText())
        combo.blockSignals(False)
        if not self.loading:
            self._update_state()

    def _load(self) -> None:
        self.loading = True
        self.refresh_adapters()
        for key, control in self.controls.items():
            value = getattr(self.draft, key)
            if isinstance(control, QCheckBox):
                control.setChecked(value)
            elif isinstance(control, QSlider):
                control.setValue(100-value if key == "background_opacity" else value)
            elif isinstance(control, QComboBox):
                control.setCurrentIndex(control.findData(value))
        self.loading = False
        self._update_state()

    def _reset(self) -> None:
        self.draft = Preferences()
        self._load()

    def _preset(self, style: str) -> None:
        self.draft = replace(self.draft, background_style=style, **PRESETS[style])
        self._load()

    def _choose_color(self, key: str, title: str) -> None:
        chosen = QColorDialog.getColor(QColor(getattr(self.draft, key)), self, "رنگ " + title)
        if chosen.isValid():
            self._change(key, chosen.name().upper())

    def _change(self, key: str, value) -> None:
        if self.loading or value is None:
            return
        setattr(self.draft, key, value)
        if key in PRESETS["dark"]:
            self.draft.background_style = "custom"
        self._update_state()

    def _update_state(self) -> None:
        cfg = self.draft
        for key in ("show_chart", "show_totals", "show_ping"):
            self.rows[key].setEnabled(not cfg.compact)
        self.rows["chart_points"].setEnabled(cfg.show_chart and not cfg.compact)
        for key in ("ping_target", "ping_interval"):
            self.rows[key].setEnabled(cfg.show_ping and not cfg.compact)
        if cfg.compact:
            self.ping_hint.setText("در حالت فشرده، اندازه‌گیری پینگ متوقف می‌شود.")
        elif not cfg.show_ping:
            self.ping_hint.setText("وقتی نمایش پینگ خاموش است، برنامه درخواست پینگ نمی‌فرستد.")
        elif cfg.ping_target == "127.0.0.1":
            self.ping_hint.setText("این گزینه فقط پاسخ همین رایانه را می‌سنجد و به اینترنت نیازی ندارد.")
        else:
            self.ping_hint.setText("ویندوز مسیر پینگ را انتخاب می‌کند. انتخاب کارت شبکه فقط روی سرعت و حجم اثر دارد.")
        missing = cfg.adapter != ALL_ADAPTERS and cfg.adapter not in self.available
        if missing:
            hint = "این کارت در دسترس نیست. کارت دیگری انتخاب کنید یا فهرست را به‌روز کنید."
        elif not self.available:
            hint = "کارت شبکه‌ای پیدا نشد. اتصال را بررسی و فهرست را به‌روز کنید."
        elif cfg.adapter == ALL_ADAPTERS:
            hint = "با VPN ممکن است ترافیک یک بار در هر کارت شمرده شود."
        else:
            hint = "فقط سرعت و حجم همین کارت شبکه نمایش داده می‌شود."
        self.adapter_hint.setText(hint)
        self.adapter_hint.show()
        self.adapter_hint.setObjectName("warning" if missing or not self.available else "hint")
        self.adapter_hint.style().polish(self.adapter_hint)
        for name, theme in self.themes.items():
            theme.setChecked(name == cfg.background_style)
        for key, swatch in self.swatches.items():
            color = getattr(cfg, key)
            label = "\u2066  " + color + "\u2069"
            if swatch.text() != label:
                swatch.setText(label)
                swatch.setIcon(self._color_icon(color))
        self.preview.refresh(cfg)
