#!/usr/bin/env python3
"""Офлайн-тест режима «Интерфейс поверх страницы» (overlay_ui)."""
import os
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

errors = []


def check(cond, msg):
    if cond:
        print("OK  ", msg)
    else:
        print("FAIL", msg)
        errors.append(msg)


import main as M  # noqa: E402  (QtWebEngineWidgets должен импортироваться до QApplication)
from config_store import DEFAULT_CONFIG  # noqa: E402
from PyQt6.QtCore import QTimer  # noqa: E402
from PyQt6.QtGui import QShortcut  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

M.register_scheme()
app = QApplication(sys.argv)
b = M.Browser(app)
b.show()

steps = []


def step(name, fn, delay=250):
    steps.append((name, fn, delay))


def run_steps():
    if not steps:
        print("ERRORS:", len(errors), flush=True)
        app.quit()
        sys.exit(1 if errors else 0)
    name, fn, delay = steps.pop(0)
    print("STEP", name, flush=True)
    try:
        fn()
    except Exception:
        traceback.print_exc()
        errors.append(name + ": exception")
    QTimer.singleShot(delay, run_steps)


EDGE = M.EDGE

# --- стартовое состояние: докированная панель
geo0 = []


def record_geo():
    geo0.append(b.geometry())
    print("   geometry recorded:", geo0[0].width(), "x", geo0[0].height(), flush=True)


step("record geometry", record_geo)
step(
    "initial docked",
    lambda: (
        check(b._top_mode == "docked", "по умолчанию режим docked"),
        check(b.root.indexOf(b.top) == 0, "панель в layout окна"),
        check(b.minimumSize().width() > 0, f"мин. размер окна зафиксирован ({b.minimumSize().width()}x{b.minimumSize().height()})"),
    ),
)

# --- включение оверлея
def enable_overlay():
    b.set_setting("overlay_ui", True)
    check(b._top_mode == "overlay", "режим overlay включён")
    check(b.root.indexOf(b.top) == -1, "панель убрана из layout (страница тянется на весь экран)")
    check(b.top.parent() is b, "панель — дочернее окно поверх страницы")
    check(b.top.isVisible(), "панель видна")
    g = b.top.geometry()
    check(g.y() >= 0 and g.height() > 40, f"панель внизу окна, не скрыта (y={g.y()}, h={g.height()})")
    check(g.width() == b.width() - 2 * EDGE, f"ширина панели = окно - рамка ({g.width()})")
    # страница начинается под панелью, а не ниже неё
    check(b.body_w.geometry().y() <= EDGE + 1, "контент тянется от верха окна (не вытеснен вниз)")
    check(b.btn_overlay.isChecked(), "кнопка OVERLAY в тулбаре отмечена")
    check(b.top.grab().save("/tmp/zuno_overlay.png"), "скриншот панели сохранён")
    check(bool(geo0) and b.geometry() == geo0[0], f"окно НЕ изменило размер при включении ({b.geometry().width()}x{b.geometry().height()})")


step("enable overlay", enable_overlay)


# --- имитация «спонтанного» изменения размера окна (WM/платформа) — pin должен вернуть
def spurious_resize():
    QTimer.singleShot(20, lambda: b.resize(1400, 900))


step("spurious resize", spurious_resize)


def pin_restored():
    ok = bool(geo0) and b.geometry() == geo0[0]
    check(ok, f"pin вернул геометрию окна ({b.geometry().width()}x{b.geometry().height()} -> {geo0[0].width()}x{geo0[0].height()})")


step("pin restored window", pin_restored)

# --- панель реагирует на resize (не меньше зафиксированного минимума окна)
step("resize", lambda: b.resize(1200, 750))

def resize_check():
    g = b.top.geometry()
    check(g.width() == 1200 - 2 * EDGE, f"после resize ширина панели ({g.width()} == {1200 - 2 * EDGE})")
    check(b.stack.geometry().height() > 400, f"страница высокая ({b.stack.geometry().height()})")
    check(g.y() == EDGE, f"панель прижата к верхней рамке (y={g.y()})")


step("geometry after resize", resize_check)

# --- Zen переключает режим и возвращает overlay
def zen_roundtrip():
    b.toggle_zen()
    check(b._top_mode == "floating", "Zen → floating")
    b.toggle_zen()
    check(b._top_mode == "overlay", "выход из Zen → снова overlay")
    check(b.top.geometry().y() >= 0, "панель снова поверх страницы")


step("zen roundtrip", zen_roundtrip)

# --- полноэкранное видео прячет панель
def htmlfs_roundtrip():
    b.html_fs = True
    b.apply_chrome()
    check(b._top_mode == "hidden", "html fullscreen → панель скрыта")
    b.html_fs = False
    b.apply_chrome()
    check(b._top_mode == "overlay", "после fullscreen → снова overlay")


step("html fullscreen", htmlfs_roundtrip)

# --- переход на другую вкладку сохраняет overlay и панель поверх
def tab_switch():
    b.new_tab("zuno://start")
    QTimer.singleShot(10, lambda: None)
    check(b._top_mode == "overlay", "новая вкладка не сбрасывает overlay")
    check(b.top.isVisible() and b.top.parent() is b, "панель по-прежнему поверх")


step("new tab", tab_switch)

# --- выключение
def disable_overlay():
    b.toggle_overlay()
    check(b._top_mode == "docked", "выключение → docked")
    check(b.root.indexOf(b.top) == 0, "панель вернулась в layout")
    check(not bool(b.config.get("settings.overlay_ui", True)), "настройка сохранена как False")


step("disable overlay", disable_overlay)

# --- настройка по умолчанию в конфиге
step(
    "defaults",
    lambda: check(DEFAULT_CONFIG["settings"].get("overlay_ui") is False, "overlay_ui по умолчанию False"),
)

# --- Ctrl+Shift+O зарегистрирован
def shortcut_check():
    seqs = [s.key().toString() for s in b.findChildren(QShortcut)]
    check("Ctrl+Shift+O" in seqs, f"shortcut Ctrl+Shift+O зарегистрирован ({seqs.count('Ctrl+Shift+O')} шт.)")


step("shortcut", shortcut_check, delay=300)

# --- Zuno-стиль страниц: по умолчанию включён, переключается
def zuno_style_default():
    check(DEFAULT_CONFIG["settings"].get("zuno_style") is True, "zuno_style по умолчанию True")
    check("#18090B" in b._injection_js(), "инъекция содержит палитру ZUNO_CSS")
    check(getattr(b, "act_zuno_style", None) is not None and b.act_zuno_style.isChecked(), "пункт «Zuno-стиль» в меню EYES отмечен")


step("zuno style default", zuno_style_default)

def zuno_style_toggle():
    b.toggle_zuno_style()
    check(not bool(b.config.get("settings.zuno_style", True)), "toggle выключает стиль")
    check("#18090B" not in b._injection_js(), "после выключения палитры нет в инъекции")
    check(not b.act_zuno_style.isChecked(), "галочка в меню снята")
    b.toggle_zuno_style()
    check(bool(b.config.get("settings.zuno_style", True)), "toggle включает обратно")
    check("#18090B" in b._injection_js(), "после включения палитра вернулась")
    check(b.act_zuno_style.isChecked(), "галочка снова стоит")


step("zuno style toggle", zuno_style_toggle)

QTimer.singleShot(400, run_steps)
sys.exit(app.exec())
