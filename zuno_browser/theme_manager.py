"""Zuno Browser — менеджер тем: пресеты, редактор цветов, форма (Pixel / Modern), генерация QSS."""
from __future__ import annotations

from string import Template
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QColor, QFontDatabase

COLOR_LABELS: list[tuple[str, str]] = [
    ("window_bg", "Фон окна"),
    ("panel_bg", "Панели и меню"),
    ("tabbar_bg", "Панель вкладок"),
    ("tab_active", "Активная вкладка"),
    ("address_bg", "Адресная строка / поля"),
    ("accent", "Акцент"),
    ("accent2", "Акцент 2"),
    ("border", "Рамки"),
    ("text", "Текст"),
    ("muted", "Приглушённый текст"),
]

PRESETS: dict[str, dict[str, Any]] = {
    "Zuno Ember": {
        "shape": "pixel",
        "radius": 0,
        "colors": {
            "window_bg": "#18090B",
            "panel_bg": "#261013",
            "tabbar_bg": "#120608",
            "tab_active": "#3A1A1C",
            "address_bg": "#14070A",
            "accent": "#FF6B1A",
            "accent2": "#FFA630",
            "border": "#7A3B2A",
            "text": "#FFF3E6",
            "muted": "#C0A18C",
        },
    },
    "Obsidian Minimal": {
        "shape": "modern",
        "radius": 6,
        "colors": {
            "window_bg": "#161616",
            "panel_bg": "#202020",
            "tabbar_bg": "#0F0F0F",
            "tab_active": "#2D2D2D",
            "address_bg": "#101010",
            "accent": "#F2F2F2",
            "accent2": "#BDBDBD",
            "border": "#4A4A4A",
            "text": "#F5F5F5",
            "muted": "#9A9A9A",
        },
    },
    "Retro CRT": {
        "shape": "pixel",
        "radius": 0,
        "colors": {
            "window_bg": "#07140B",
            "panel_bg": "#0C1F11",
            "tabbar_bg": "#040C07",
            "tab_active": "#123A1D",
            "address_bg": "#050F08",
            "accent": "#5FBF6A",
            "accent2": "#A6D98B",
            "border": "#2F6B3A",
            "text": "#BFE8BF",
            "muted": "#6E9E74",
        },
    },
    "Warm Paper": {
        "shape": "modern",
        "radius": 8,
        "colors": {
            "window_bg": "#F3E9D8",
            "panel_bg": "#FBF5E9",
            "tabbar_bg": "#E6D8C0",
            "tab_active": "#FBF5E9",
            "address_bg": "#FFFDF7",
            "accent": "#B5541C",
            "accent2": "#D98324",
            "border": "#BFA98A",
            "text": "#3B2E22",
            "muted": "#7C6A58",
        },
    },
    "Midnight Slate": {
        "shape": "modern",
        "radius": 10,
        "colors": {
            "window_bg": "#131A24",
            "panel_bg": "#1B2432",
            "tabbar_bg": "#0E141C",
            "tab_active": "#27344A",
            "address_bg": "#0E141C",
            "accent": "#6F9BD6",
            "accent2": "#9DB8E0",
            "border": "#3D4D66",
            "text": "#E4EBF5",
            "muted": "#8394AB",
        },
    },
}

DEFAULT_PRESET = "Zuno Ember"

DENSITY: dict[str, dict[str, int]] = {
    "compact": {"pad": 2, "padh": 6, "tab_h": 26, "fs": -1, "gap": 2},
    "standard": {"pad": 5, "padh": 9, "tab_h": 32, "fs": 0, "gap": 4},
    "spacious": {"pad": 9, "padh": 13, "tab_h": 40, "fs": 1, "gap": 7},
}

PIXEL_FONTS = ["Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Menlo", "Courier New", "monospace"]
MODERN_FONTS = ["Segoe UI", "Inter", "Noto Sans", "Helvetica Neue", "Arial", "DejaVu Sans", "sans-serif"]


def mix(a: str, b: str, t: float) -> str:
    ca, cb = QColor(a), QColor(b)
    r = int(ca.red() + (cb.red() - ca.red()) * t)
    g = int(ca.green() + (cb.green() - ca.green()) * t)
    bl = int(ca.blue() + (cb.blue() - ca.blue()) * t)
    return QColor(r, g, bl).name()


def contrast_text(bg: str) -> str:
    return "#1A0B08" if QColor(bg).lightnessF() > 0.55 else "#FFF3E6"


def pick_font(candidates: list[str]) -> str:
    families = set(QFontDatabase.families())
    for c in candidates:
        if c in families:
            return c
    return candidates[-1]


QSS_TEMPLATE = Template(
    """
* { font-family: "$font"; font-size: ${fs}px; }
QWidget { color: $text; }
QToolTip { background: $panel_bg; color: $text; border: ${bw}px solid $accent; padding: 4px 6px; }

#Browser { background: $window_bg; border: ${bw}px solid $border; }
QDialog, #Drawer, #CmdPalette { background: $panel_bg; }
#CmdPalette { border: ${bw}px solid $accent; }
QLabel { background: transparent; }

#TitleBar { background: $tabbar_bg; border-bottom: ${bw}px solid $border; }
#ToolBar { background: $panel_bg; border-bottom: ${bw}px solid $border; }
#ToolBar[ghost="true"] { border-bottom: ${bw}px dashed $accent2; background: $ghost_bg; }
#BookmarksBar { background: $window_bg; border-bottom: 1px solid $border; }
#Brand { color: $accent; font-weight: bold; padding: 0 4px; }
#Heading { color: $accent; font-weight: bold; padding: 2px 0; }
#Muted { color: $muted; }
#SecBadge { color: $accent2; font-weight: bold; padding: 0 4px; font-size: ${fs_small}px; }
#SecBadge[sec="http"] { color: #E5736A; }
#GhostBadge { background: $accent2; color: $accent2_text; font-weight: bold; padding: 1px 5px; font-size: ${fs_small}px; border-radius: ${rs}px; }

#TabStrip { background: $tabbar_bg; }
#TabStrip[pos="left"] { border-right: ${bw}px solid $border; }
#TabStrip[pos="bottom"] { border-top: ${bw}px solid $border; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
#TabButton { background: transparent; border: ${bw}px solid transparent; border-radius: ${r}px; }
#TabButton:hover { background: $tab_hover; border: ${bw}px solid $border; }
#TabButton[sleeping="true"] QLabel { color: $muted; }
#TabButton[private="true"] { border-left: 3px dotted $accent2; }
#TabButton[active="true"] { background: $tab_active; border: ${bw}px solid $border; border-bottom: ${bw2}px solid $accent; }
#TabTool { background: transparent; border: none; padding: 0 3px; color: $muted; }
#TabTool:hover { background: $accent; color: $accent_text; border-radius: ${rs}px; }
#NewTabBtn { background: transparent; border: ${bw}px solid transparent; border-radius: ${r}px; padding: 2px 8px; font-weight: bold; color: $accent; }
#NewTabBtn:hover { background: $tab_hover; border-color: $border; }

QToolButton, QPushButton { background: $btn_bg; border: ${bw}px solid $border; border-radius: ${r}px; padding: ${pad}px ${padh}px; }
QToolButton:hover, QPushButton:hover { border-color: $accent; background: $btn_hover; }
QToolButton:pressed, QPushButton:pressed { background: $accent; color: $accent_text; }
QToolButton:checked, QPushButton:checked { background: $accent; color: $accent_text; border-color: $accent; }
QToolButton:disabled, QPushButton:disabled { color: $muted; border-color: $tab_hover; }
QToolButton::menu-indicator { image: none; width: 0px; }
QPushButton[primary="true"] { background: $accent; color: $accent_text; border-color: $accent; font-weight: bold; }
QPushButton[primary="true"]:hover { background: $accent2; border-color: $accent2; color: $accent2_text; }
QPushButton[danger="true"]:hover { background: #B8433A; border-color: #B8433A; color: #FFF3E6; }

#ToolBar QToolButton { background: transparent; border: ${bw}px solid transparent; }
#ToolBar QToolButton:hover { background: $btn_hover; border-color: $border; }
#ToolBar QToolButton:checked { background: $accent; color: $accent_text; border-color: $accent; }
#ToolBar QToolButton:pressed { background: $accent2; color: $accent2_text; }
#ModeBtn { font-weight: bold; }
#ModeBtn[danger="true"]:checked { background: $accent2; color: $accent2_text; }

#WinBtn, #WinClose { background: transparent; border: none; border-radius: 0px; padding: 6px 13px; color: $text; }
#WinBtn:hover, #WinClose:hover { background: $btn_hover; }
#WinClose:hover { background: #C0392B; color: #FFF3E6; }

#AddressFrame { background: $address_bg; border: ${bw}px solid $border; border-radius: ${r}px; }
#AddressFrame[focused="true"] { border-color: $accent; }
#AddressBar { background: transparent; border: none; padding: 2px 4px; selection-background-color: $accent; selection-color: $accent_text; }
#AddressFrame QToolButton { background: transparent; border: none; padding: 0 5px; color: $accent2; font-size: ${fs_big}px; }
#AddressFrame QToolButton:hover { color: $accent; background: transparent; }

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox { background: $address_bg; border: ${bw}px solid $border; border-radius: ${r}px; padding: ${pad}px 6px; selection-background-color: $accent; selection-color: $accent_text; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: $accent; }
QComboBox QAbstractItemView { background: $panel_bg; border: ${bw}px solid $accent; selection-background-color: $accent; selection-color: $accent_text; outline: 0; }
QSpinBox::up-button, QSpinBox::down-button { width: 14px; }

QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QCheckBox::indicator { width: 14px; height: 14px; border: ${bw}px solid $border; background: $address_bg; border-radius: ${rs}px; }
QCheckBox::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QRadioButton::indicator { width: 14px; height: 14px; border: ${bw}px solid $border; background: $address_bg; border-radius: ${rr}px; }
QRadioButton::indicator:checked { background: $accent; border-color: $accent; }

QSlider::groove:horizontal { height: 6px; background: $address_bg; border: 1px solid $border; border-radius: ${rs}px; }
QSlider::sub-page:horizontal { background: $accent; border-radius: ${rs}px; }
QSlider::handle:horizontal { width: 12px; margin: -6px 0; background: $accent2; border: ${bw}px solid $border; border-radius: ${rs}px; }

QListWidget { background: $address_bg; border: ${bw}px solid $border; border-radius: ${r}px; outline: 0; }
QListWidget::item { padding: ${pad}px 6px; border-radius: ${rs}px; }
QListWidget::item:hover { background: $btn_hover; }
QListWidget::item:selected { background: $accent; color: $accent_text; }

QMenu { background: $panel_bg; border: ${bw}px solid $border; padding: 3px; }
QMenu::item { padding: 5px 24px 5px 12px; border-radius: ${rs}px; }
QMenu::item:selected { background: $accent; color: $accent_text; }
QMenu::item:disabled { color: $muted; }
QMenu::separator { height: 1px; background: $border; margin: 4px 6px; }

QProgressBar { background: $address_bg; border: 1px solid $border; border-radius: ${rs}px; text-align: center; min-height: 12px; }
QProgressBar::chunk { background: $accent; border-radius: ${rs}px; }
#LoadBar { background: transparent; border: none; max-height: 3px; min-height: 3px; }
#LoadBar::chunk { background: $accent2; border-radius: 0px; }

QStatusBar { background: $tabbar_bg; border-top: ${bw}px solid $border; }
QStatusBar::item { border: none; }
QStatusBar QLabel { padding: 0 8px; color: $muted; }
QSplitter::handle { background: $border; }
QSplitter::handle:hover { background: $accent; }

#PaneHeader { background: $tabbar_bg; border-bottom: 1px solid $border; }
#PaneHeader[active="true"] { background: $accent; }
#PaneHeader[active="true"] QLabel { color: $accent_text; }
#PaneHeader QToolButton { background: transparent; border: none; padding: 0 4px; }

#Toast { background: $accent; color: $accent_text; border: ${bw}px solid $border; padding: 7px 14px; border-radius: ${r}px; font-weight: bold; }
#Pomodoro { background: $panel_bg; border: ${bw}px solid $accent; border-radius: ${r}px; }
#PomoTime { color: $accent2; font-size: ${fs_huge}px; font-weight: bold; }

#SideBody { background: $panel_bg; border-left: ${bw}px solid $border; }
#SideRail { background: $tabbar_bg; border-left: ${bw}px solid $border; }
#SideRail QToolButton { background: transparent; border: ${bw}px solid transparent; padding: 6px 7px; font-size: ${fs_big}px; }
#SideRail QToolButton:hover { border-color: $border; }
#SideRail QToolButton:checked { background: $accent; color: $accent_text; }
#CalcDisplay { font-size: ${fs_big}px; font-weight: bold; }
#CalcBtn { padding: 6px 0; }
#CalcOp { background: $tab_active; }

#Drawer { border-left: ${bw}px solid $accent; }
#Seg { border-radius: 0px; padding: ${pad}px 6px; border-right-width: 0px; }
#Seg:checked { background: $accent; color: $accent_text; }
#DownloadRow { background: $address_bg; border: ${bw}px solid $border; border-radius: ${r}px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 0; border: none; }
QScrollBar::handle:vertical { background: $border; min-height: 24px; border-radius: ${rs}px; margin: 1px; }
QScrollBar::handle:vertical:hover { background: $accent; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; border: none; }
QScrollBar::handle:horizontal { background: $border; min-width: 24px; border-radius: ${rs}px; margin: 1px; }
QScrollBar::handle:horizontal:hover { background: $accent; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
"""
)


class ThemeManager(QObject):
    """Хранит активную тему в config["theme"], отдаёт цвета и QSS, уведомляет UI об изменениях."""

    changed = pyqtSignal()

    def __init__(self, config: Any) -> None:
        super().__init__()
        self.config = config
        self.accent_override = ""

    # ---- данные темы ----
    @property
    def theme(self) -> dict[str, Any]:
        return self.config.data["theme"]  # type: ignore[no-any-return]

    def base_colors(self) -> dict[str, str]:
        merged = dict(PRESETS[DEFAULT_PRESET]["colors"])
        merged.update(self.theme.get("colors", {}))
        return merged

    def colors(self) -> dict[str, str]:
        c = self.base_colors()
        if self.accent_override:
            c["accent"] = self.accent_override
        return c

    def is_pixel(self) -> bool:
        return self.theme.get("shape", "pixel") == "pixel"

    def radius(self) -> int:
        if self.is_pixel():
            return 0
        return max(0, min(16, int(self.theme.get("radius", 8))))

    def border_width(self) -> int:
        return 2 if self.is_pixel() else 1

    def font_family(self) -> str:
        return pick_font(PIXEL_FONTS if self.is_pixel() else MODERN_FONTS)

    def preset_names(self) -> list[str]:
        return list(PRESETS.keys())

    # ---- изменения ----
    def _commit(self) -> None:
        self.config.schedule_save()
        self.changed.emit()

    def apply_preset(self, name: str) -> None:
        preset = PRESETS.get(name)
        if not preset:
            return
        t = self.theme
        t["preset"] = name
        t["colors"] = dict(preset["colors"])
        t["shape"] = preset["shape"]
        t["radius"] = preset["radius"]
        self._commit()

    def set_color(self, key: str, value: str) -> None:
        t = self.theme
        t.setdefault("colors", {})[key] = value
        t["preset"] = "Custom"
        self._commit()

    def set_shape(self, shape: str) -> None:
        self.theme["shape"] = "pixel" if shape == "pixel" else "modern"
        if self.theme["shape"] == "modern" and int(self.theme.get("radius", 0)) == 0:
            self.theme["radius"] = 8
        self._commit()

    def set_radius(self, radius: int) -> None:
        self.theme["radius"] = max(0, min(16, int(radius)))
        self._commit()

    def set_accent_override(self, color: str) -> None:
        if color == self.accent_override:
            return
        self.accent_override = color
        self.changed.emit()

    def reload(self) -> None:
        self.changed.emit()

    # ---- генерация QSS ----
    def qss(self) -> str:
        c = self.colors()
        settings = self.config.data["settings"]
        d = DENSITY.get(settings.get("density", "standard"), DENSITY["standard"])
        pixel = self.is_pixel()
        r = self.radius()
        bw = self.border_width()
        base_fs = (12 if pixel else 13) + d["fs"]
        light = QColor(c["window_bg"]).lightnessF() > 0.55
        v: dict[str, Any] = dict(c)
        v.update(
            {
                "font": self.font_family(),
                "fs": base_fs,
                "fs_small": max(9, base_fs - 2),
                "fs_big": base_fs + 3,
                "fs_huge": base_fs + 16,
                "bw": bw,
                "bw2": bw + 1,
                "r": r,
                "rs": min(r, 3),
                "rr": 0 if pixel else 8,
                "pad": d["pad"],
                "padh": d["padh"],
                "accent_text": contrast_text(c["accent"]),
                "accent2_text": contrast_text(c["accent2"]),
                "btn_bg": mix(c["panel_bg"], c["text"], 0.07),
                "btn_hover": mix(c["panel_bg"], c["accent"], 0.22),
                "tab_hover": mix(c["tabbar_bg"], c["text"], 0.09 if not light else 0.12),
                "ghost_bg": mix(c["panel_bg"], c["accent2"], 0.12),
            }
        )
        qss = QSS_TEMPLATE.safe_substitute(v)
        custom = str(settings.get("custom_qss", ""))
        if custom.strip():
            qss += "\n/* --- пользовательский QSS --- */\n" + custom
        return qss
