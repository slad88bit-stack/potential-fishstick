"""Zuno Browser — специальные режимы: Pomodoro (Zen), монитор ресурсов (Performance),
панели Split-Screen, инъекции Night / Blue-light / Reader."""
from __future__ import annotations

import json
from typing import Any, Optional

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from widgets import ClickableFrame, ElidedLabel, repolish

try:
    import psutil
except Exception:  # psutil необязателен: без него счётчик покажет подсказку
    psutil = None  # type: ignore[assignment]


# ----------------------------------------------------------------------------------------------
# Pomodoro (появляется в Zen-режиме)
# ----------------------------------------------------------------------------------------------
class PomodoroWidget(QFrame):
    phaseFinished = pyqtSignal(str)  # имя следующей фазы: "focus" | "break"

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Pomodoro")
        self.focus_min = 25
        self.break_min = 5
        self.phase = "focus"
        self.remaining = self.focus_min * 60
        self.running = False
        self.cycles = 0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 10)
        lay.setSpacing(4)
        top = QHBoxLayout()
        self.title = QLabel("POMODORO · ФОКУС")
        self.title.setObjectName("Heading")
        self.cycles_lbl = QLabel("🍅 0")
        self.cycles_lbl.setObjectName("Muted")
        top.addWidget(self.title)
        top.addStretch(1)
        top.addWidget(self.cycles_lbl)
        lay.addLayout(top)
        self.time_lbl = QLabel("25:00")
        self.time_lbl.setObjectName("PomoTime")
        self.time_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.time_lbl)
        row = QHBoxLayout()
        self.play_btn = QToolButton()
        self.play_btn.setText("▶")
        self.play_btn.setToolTip("Старт / пауза")
        self.play_btn.clicked.connect(lambda _c=False: self.toggle())
        reset = QToolButton()
        reset.setText("↺")
        reset.setToolTip("Сбросить фазу")
        reset.clicked.connect(lambda _c=False: self.reset())
        skip = QToolButton()
        skip.setText("⏭")
        skip.setToolTip("Следующая фаза")
        skip.clicked.connect(lambda _c=False: self.next_phase(False))
        for b in (self.play_btn, reset, skip):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(b)
        lay.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.setFixedWidth(210)
        self.hide()

    def _show_time(self) -> None:
        self.time_lbl.setText(f"{self.remaining // 60:02d}:{self.remaining % 60:02d}")

    def toggle(self) -> None:
        self.running = not self.running
        if self.running:
            self.timer.start()
        else:
            self.timer.stop()
        self.play_btn.setText("⏸" if self.running else "▶")

    def reset(self) -> None:
        self.remaining = (self.focus_min if self.phase == "focus" else self.break_min) * 60
        self._show_time()

    def next_phase(self, finished: bool) -> None:
        if self.phase == "focus":
            if finished:
                self.cycles += 1
            self.phase = "break"
        else:
            self.phase = "focus"
        self.title.setText("POMODORO · " + ("ФОКУС" if self.phase == "focus" else "ПЕРЕРЫВ"))
        self.cycles_lbl.setText(f"🍅 {self.cycles}")
        self.reset()
        if finished:
            self.phaseFinished.emit(self.phase)

    def _tick(self) -> None:
        self.remaining -= 1
        if self.remaining <= 0:
            self.next_phase(True)
        else:
            self._show_time()


# ----------------------------------------------------------------------------------------------
# Монитор RAM / CPU (Performance Mode и виджет системного монитора)
# ----------------------------------------------------------------------------------------------
class SystemMonitor(QObject):
    updated = pyqtSignal(str)

    def __init__(self, parent: Optional[QObject] = None, interval_ms: int = 2000) -> None:
        super().__init__(parent)
        self._procs: dict[int, Any] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self.sample)
        self.last_text = "RAM — · CPU —"

    def start(self) -> None:
        if not self._timer.isActive():
            self.sample()
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def sample(self) -> None:
        if psutil is None:
            self.last_text = "RAM/CPU: pip install psutil"
            self.updated.emit(self.last_text)
            return
        try:
            me = psutil.Process()
            procs = [me] + me.children(recursive=True)
        except Exception:
            return
        rss = 0
        cpu = 0.0
        alive: set[int] = set()
        for p in procs:
            alive.add(p.pid)
            cached = self._procs.get(p.pid)
            if cached is None:
                self._procs[p.pid] = p
                cached = p
            try:
                rss += cached.memory_info().rss
                cpu += cached.cpu_percent(None)
            except Exception:
                continue
        for pid in list(self._procs):
            if pid not in alive:
                del self._procs[pid]
        cores = psutil.cpu_count() or 1
        self.last_text = f"RAM {rss / 1048576:.0f} МБ · CPU {cpu / cores:.0f}%"
        self.updated.emit(self.last_text)


# ----------------------------------------------------------------------------------------------
# Панель Split-Screen
# ----------------------------------------------------------------------------------------------
class Pane(QFrame):
    activated = pyqtSignal(object)
    closeRequested = pyqtSignal(object)

    def __init__(self, view: QWidget, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.view = view
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.header = ClickableFrame()
        self.header.setObjectName("PaneHeader")
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(8, 2, 4, 2)
        self.letter = QLabel("A")
        self.letter.setObjectName("Heading")
        self.caption = ElidedLabel("")
        close = QToolButton()
        close.setText("✕")
        close.setToolTip("Закрыть эту панель")
        close.clicked.connect(lambda _c=False: self.closeRequested.emit(self))
        hl.addWidget(self.letter)
        hl.addWidget(self.caption, 1)
        hl.addWidget(close)
        self.header.clicked.connect(lambda: self.activated.emit(self))
        self.header.hide()
        lay.addWidget(self.header)
        lay.addWidget(view, 1)

    def set_split(self, on: bool) -> None:
        self.header.setVisible(on)

    def set_active(self, on: bool) -> None:
        self.header.setProperty("active", on)
        repolish(self.header)
        repolish(self.letter)

    def set_label(self, letter: str, caption: str) -> None:
        self.letter.setText(letter)
        self.caption.setFullText(caption)


# ----------------------------------------------------------------------------------------------
# JS-инъекции: Night mode, Blue light filter, пользовательский CSS сайтов
# ----------------------------------------------------------------------------------------------
NIGHT_CSS = """
html { filter: invert(1) hue-rotate(180deg) !important; background: #ffffff !important; }
img, video, picture, canvas, svg image, iframe, [style*="background-image"] {
  filter: invert(1) hue-rotate(180deg) !important;
}
"""

_INJECT_TEMPLATE = r"""
(function () {
  try {
    var internal = location.protocol === 'zuno:';
    var css = __CSS__;
    var blue = __BLUE__;
    var root = document.documentElement;
    if (!root) { return; }
    if (internal) { css = ''; }
    var st = document.getElementById('zuno-inject-style');
    if (css) {
      if (!st) {
        st = document.createElement('style');
        st.id = 'zuno-inject-style';
        (document.head || root).appendChild(st);
      }
      st.textContent = css;
    } else if (st) {
      st.remove();
    }
    var ov = document.getElementById('zuno-bluelight');
    if (blue > 0) {
      if (!ov) {
        ov = document.createElement('div');
        ov.id = 'zuno-bluelight';
        ov.style.cssText = 'position:fixed;left:0;top:0;right:0;bottom:0;pointer-events:none;z-index:2147483647;';
        root.appendChild(ov);
      }
      ov.style.background = 'rgb(255,140,40)';
      ov.style.opacity = (blue / 100 * 0.45).toFixed(2);
    } else if (ov) {
      ov.remove();
    }
  } catch (e) {}
})();
"""


# Полный «Zuno-стиль» для любых сайтов: фон, текст, ссылки, поля и скроллбары
# перекрашиваются в палитру Ember. Картинки и видео не трогаем.
ZUNO_CSS = """
:root {
  --zuno-bg: #18090B; --zuno-panel: #261013; --zuno-field: #14070A;
  --zuno-border: #7A3B2A; --zuno-text: #FFF3E6; --zuno-muted: #C0A18C;
  --zuno-accent: #FF6B1A; --zuno-accent2: #FFA630;
}
html, body {
  background: #18090B !important; color: #FFF3E6 !important;
  font-family: 'DejaVu Sans Mono', 'Cascadia Mono', Consolas, 'Courier New', monospace !important;
}
body * {
  background-color: transparent !important;
  color: #FFF3E6 !important;
  border-color: #7A3B2A !important;
  box-shadow: none !important;
}
h1, h2, h3, h4, h5, h6 { color: #FFA630 !important; }
a, a span, a div, a b, a strong, a em { color: #FFA630 !important; }
a:visited, a:visited * { color: #FF6B1A !important; }
a:hover { color: #FF6B1A !important; }
input, textarea, select, button, [role=button], [role=menuitem], [role=tab], [role=option] {
  background: #14070A !important; color: #FFF3E6 !important;
  border: 2px solid #7A3B2A !important; border-radius: 0 !important;
}
input::placeholder, textarea::placeholder { color: #C0A18C !important; }
img, video, picture, canvas, iframe, svg { background-color: transparent !important; box-shadow: none !important; }
code, pre, kbd, samp { background: #14070A !important; color: #FFA630 !important; border-color: #7A3B2A !important; }
hr { background: #7A3B2A !important; border: none !important; height: 2px !important; }
::selection { background: #FF6B1A !important; color: #1A0B08 !important; }
::-webkit-scrollbar { width: 12px; height: 12px; }
::-webkit-scrollbar-track { background: #18090B !important; }
::-webkit-scrollbar-thumb { background: #7A3B2A !important; border: 2px solid #18090B !important; }
::-webkit-scrollbar-thumb:hover { background: #FF6B1A !important; }
header, nav, footer, [role=banner], [role=navigation] {
  background: #120608 !important; border-color: #7A3B2A !important;
}
/* карточки результатов Google — панели Ember */
#search .g {
  background: #261013 !important;
  border: 2px solid #7A3B2A !important;
  padding: 14px !important; margin: 0 0 14px !important;
}
#main, #rcnt, #cnt, #center_col, #res { background: #18090B !important; }
"""


def build_injection_js(night: bool, blue_light: int, site_css: str, zuno: bool = False) -> str:
    parts: list[str] = []
    if zuno:
        parts.append(ZUNO_CSS)
    if night:
        parts.append(NIGHT_CSS)
    if site_css.strip():
        parts.append(site_css)
    css = "\n".join(parts)
    return _INJECT_TEMPLATE.replace("__CSS__", json.dumps(css)).replace("__BLUE__", str(max(0, min(100, int(blue_light)))))


# ----------------------------------------------------------------------------------------------
# Режим чтения (чистый текст статьи)
# ----------------------------------------------------------------------------------------------
_READER_TEMPLATE = r"""
(function () {
  if (document.getElementById('zuno-reader')) { location.reload(); return 'off'; }
  var BG = '__BG__', FG = '__FG__', ACC = '__ACC__', MUTED = '__MUTED__', BORDER = '__BORDER__';
  var best = null, bestScore = 0;
  document.querySelectorAll('body *').forEach(function (el) {
    var s = 0;
    for (var i = 0; i < el.children.length; i++) {
      if (el.children[i].tagName === 'P') { s += el.children[i].innerText.length; }
    }
    if (s > bestScore) { bestScore = s; best = el; }
  });
  var art = null;
  if (best) { art = best.closest('article, main, [role=main]') || best; }
  if (!art || art.innerText.length < 200) {
    art = document.querySelector('article') || document.querySelector('main') || document.body;
  }
  var nodes = Array.prototype.slice.call(art.querySelectorAll('h1,h2,h3,h4,p,ul,ol,blockquote,pre,figure,img'));
  nodes = nodes.filter(function (n) {
    var p = n.parentElement;
    while (p && p !== art) {
      if (nodes.indexOf(p) !== -1) { return false; }
      p = p.parentElement;
    }
    return true;
  });
  var wrap = document.createElement('div');
  wrap.id = 'zuno-reader';
  var bar = document.createElement('div');
  bar.className = 'zr-bar';
  bar.innerHTML = '<span>ZUNO READER</span>';
  var exit = document.createElement('a');
  exit.textContent = '× выйти из режима чтения';
  exit.href = '#';
  exit.onclick = function (e) { e.preventDefault(); location.reload(); };
  bar.appendChild(exit);
  wrap.appendChild(bar);
  var h1 = document.createElement('h1');
  h1.textContent = document.title;
  wrap.appendChild(h1);
  nodes.forEach(function (n) {
    var c;
    if (n.tagName === 'IMG') {
      if (!n.src) { return; }
      c = document.createElement('img');
      c.src = n.src;
    } else {
      c = n.cloneNode(true);
      c.querySelectorAll('script,style,iframe,form,button,nav,aside,noscript').forEach(function (x) { x.remove(); });
      c.querySelectorAll('*').forEach(function (x) {
        x.removeAttribute('style'); x.removeAttribute('class'); x.removeAttribute('id');
        Array.prototype.slice.call(x.attributes).forEach(function (a) {
          if (a.name.indexOf('on') === 0) { x.removeAttribute(a.name); }
        });
      });
      c.removeAttribute('style'); c.removeAttribute('class'); c.removeAttribute('id');
      if (!c.innerText || !c.innerText.trim()) { if (!c.querySelector('img')) { return; } }
    }
    wrap.appendChild(c);
  });
  Array.prototype.slice.call(document.querySelectorAll('link[rel=stylesheet], style')).forEach(function (e) {
    if (e.id !== 'zuno-inject-style') { e.remove(); }
  });
  document.body.innerHTML = '';
  document.body.removeAttribute('style');
  document.body.className = '';
  document.documentElement.style.background = BG;
  var css = document.createElement('style');
  css.textContent =
    'body{margin:0;background:' + BG + ';color:' + FG + ';}' +
    '#zuno-reader{max-width:720px;margin:0 auto;padding:24px 22px 80px;font:19px/1.75 Georgia,"Times New Roman",serif;}' +
    '#zuno-reader .zr-bar{display:flex;justify-content:space-between;font:12px monospace;color:' + MUTED + ';border-bottom:2px solid ' + BORDER + ';padding-bottom:8px;margin-bottom:24px;letter-spacing:1px;}' +
    '#zuno-reader .zr-bar a{color:' + ACC + ';text-decoration:none;}' +
    '#zuno-reader h1{font-size:34px;line-height:1.25;margin:0 0 24px;color:' + ACC + ';}' +
    '#zuno-reader h2,#zuno-reader h3,#zuno-reader h4{line-height:1.3;margin:1.6em 0 .5em;}' +
    '#zuno-reader a{color:' + ACC + ';}' +
    '#zuno-reader img{max-width:100%;height:auto;display:block;margin:1.2em auto;}' +
    '#zuno-reader blockquote{border-left:4px solid ' + ACC + ';margin:1.2em 0;padding:.2em 1em;color:' + MUTED + ';}' +
    '#zuno-reader pre{background:rgba(127,127,127,.15);padding:12px;overflow:auto;font-size:14px;}';
  document.head.appendChild(css);
  document.body.appendChild(wrap);
  window.scrollTo(0, 0);
  return 'on';
})();
"""


def build_reader_js(colors: dict[str, str]) -> str:
    js = _READER_TEMPLATE
    for key, token in (
        ("window_bg", "__BG__"),
        ("text", "__FG__"),
        ("accent", "__ACC__"),
        ("muted", "__MUTED__"),
        ("border", "__BORDER__"),
    ):
        js = js.replace(token, colors.get(key, "#888888"))
    return js
