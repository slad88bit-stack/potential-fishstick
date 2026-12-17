import sys
import traceback

errors = []


def hook(t, v, tb):
    errors.append("".join(traceback.format_exception(t, v, tb)))
    print("EXC:", errors[-1], flush=True)


sys.excepthook = hook

import main as M  # noqa: E402
from PyQt6.QtCore import QTimer, QUrl  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

M.register_scheme()
app = QApplication(sys.argv)
b = M.Browser(app)
b.show()
steps = []


def shot(name):
    b.grab().save("/tmp/shot_%s.png" % name)


def step(name, fn, delay):
    steps.append((name, fn, delay))


def run_steps():
    if not steps:
        print("ERRORS:", len(errors), flush=True)
        app.quit()
        return
    name, fn, delay = steps.pop(0)
    print("STEP", name, flush=True)
    try:
        fn()
    except Exception:
        hook(*sys.exc_info())
    QTimer.singleShot(delay, run_steps)


step("shot ember", lambda: shot("ember"), 200)
step("start page loaded?", lambda: print("tabs", len(b.tabs), b.current.active_view.url().toString()), 2500)
step("new tab", lambda: b.new_tab(), 500)
step("private", lambda: b.new_private_tab(), 1500)
step("private page", lambda: print("private url", b.current.active_view.url().toString(), b.current.private), 100)
step("split", b.toggle_split, 800)
step("shot split", lambda: shot("split"), 100)
step("sync+orient", lambda: (b.toggle_sync(), b.toggle_split_orientation()), 300)
step("split off", b.toggle_split, 300)
step("pin", lambda: b.toggle_pin(b.current), 100)
step("mute", lambda: b.toggle_mute(b.current), 100)
step("studio open", b.toggle_studio, 600)
step("preset CRT", lambda: b.theme.apply_preset("Retro CRT"), 600)
step("shot crt", lambda: shot("crt"), 100)
step("preset paper", lambda: b.theme.apply_preset("Warm Paper"), 600)
step("shot paper", lambda: shot("paper"), 100)
step("color", lambda: b.theme.set_color("accent", "#336699"), 400)
step("shape pixel", lambda: b.theme.set_shape("pixel"), 300)
step("tabs left", lambda: b.set_setting("tabs_position", "left"), 800)
step("shot left", lambda: shot("left"), 100)
step("tabs bottom", lambda: b.set_setting("tabs_position", "bottom"), 500)
step("tabs top", lambda: b.set_setting("tabs_position", "top"), 500)
step("density", lambda: b.set_setting("density", "compact"), 300)
step("density2", lambda: b.set_setting("density", "spacious"), 300)
step("toggles", lambda: [b.set_setting(k, False) for k in ("show_bookmarks_bar", "show_statusbar", "show_sidebar", "show_home")], 300)
step("toggles on", lambda: [b.set_setting(k, True) for k in ("show_bookmarks_bar", "show_statusbar", "show_sidebar", "show_home", "show_monitor")], 300)
step("shot studio", lambda: shot("studio"), 100)
step("studio close", b.toggle_studio, 400)
step("preset ember", lambda: b.theme.apply_preset("Zuno Ember"), 300)
step("zen on", b.toggle_zen, 600)
step("zen overlay", b._show_overlay, 600)
step("shot zen", lambda: shot("zen"), 100)
step("zen off", b.toggle_zen, 500)
step("perf on", b.toggle_performance, 500)
step("perf off", b.toggle_performance, 300)
step("night", b.toggle_night, 300)
step("night off", b.toggle_night, 100)
step("blue", lambda: b.set_setting("blue_light", 40), 200)
step("palette", b.open_palette, 300)
step("palette cmds", lambda: print("cmds", len(b.build_commands())), 100)
step("history dlg", b.show_history, 200)
step("bookmarks dlg", b.show_bookmarks, 200)
step("downloads dlg", b.show_downloads, 200)
step("bookmark toggle", b.toggle_bookmark, 100)
step("ws switch", lambda: b.switch_workspace("work"), 800)
step("ws switch2", lambda: b.switch_workspace("main"), 600)
step("find", b.open_find, 200)
step("zoom", lambda: b.zoom(0.1), 100)
step("screenshot", b.take_screenshot, 300)
step("restore closed", lambda: (b.close_current_tab(), b.restore_closed_tab()), 400)
step("action dial_add", lambda: b.handle_action(QUrl("zuno://action/dial_add?title=T&url=example.com"), b.current.active_view.page()), 400)
step("action todo", lambda: b.handle_action(QUrl("zuno://action/todo_add?text=hello"), b.current.active_view.page()), 800)
step("wipe", b.instant_wipe, 300)
step("export", lambda: b.config.export_design("/tmp/zuno_design_test.json"), 100)
step("import", lambda: b.config.import_design("/tmp/zuno_design_test.json"), 100)
step("save session", b.save_session, 100)
step("render start", lambda: print("start html len", len(b.render_start_page(False)), len(b.render_start_page(True))), 100)
QTimer.singleShot(200, run_steps)
QTimer.singleShot(60000, lambda: (print("TIMEOUT"), app.quit()))
rc = app.exec()
print("rc", rc)
