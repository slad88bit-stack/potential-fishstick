#!/usr/bin/env python3
"""Zuno Browser — десктопный браузер на PyQt6 + QtWebEngine.

Запуск:  python main.py
"""
from __future__ import annotations

import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qs, urlparse

# QtWebEngine нужно импортировать ДО создания QApplication.
from PyQt6.QtCore import (
    QBuffer,
    QByteArray,
    QEvent,
    QIODevice,
    QPoint,
    QPropertyAnimation,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
)
from PyQt6.QtGui import QCursor, QGuiApplication, QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import (
    QWebEngineProfile,
    QWebEnginePage,
    QWebEngineScript,
    QWebEngineSettings,
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QProgressBar,
    QSlider,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from adblock import AdBlocker
from config_store import DATA_DIR, ConfigStore, import_background_image
from modes import Pane, PomodoroWidget, SystemMonitor, build_injection_js, build_reader_js
from sounds import SoundManager
from start_page import build_start_page
from studio import Studio
from theme_manager import DENSITY, PRESETS, ThemeManager, contrast_text
from utils import SEARCH_ENGINES, is_start_url, smart_url
from widgets import (
    AddressBar,
    BookmarksBar,
    BookmarksDialog,
    CommandPalette,
    DownloadManager,
    DownloadsDialog,
    FindBar,
    HistoryDialog,
    HostFrame,
    SideBar,
    TabButton,
    TabStrip,
    TitleBar,
    Toast,
    WorkspaceDialog,
    repolish,
)

EDGE = 5  # толщина рамки окна, за которую можно менять размер
START_URL = "zuno://start"
LAYOUT_KEYS = {"tabs_position", "show_bookmarks_bar", "show_statusbar", "show_sidebar", "show_home", "show_monitor", "overlay_ui"}


def register_scheme() -> None:
    """Регистрирует внутреннюю схему zuno:// (до создания QApplication)."""
    scheme = QWebEngineUrlScheme(QByteArray(b"zuno"))
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme | QWebEngineUrlScheme.Flag.LocalAccessAllowed)
    QWebEngineUrlScheme.registerScheme(scheme)


# ----------------------------------------------------------------------------------------------
# Web-часть: обработчик схемы, страница, вид
# ----------------------------------------------------------------------------------------------
class ZunoSchemeHandler(QWebEngineUrlSchemeHandler):
    def __init__(self, browser: "Browser", private: bool, parent: Any = None) -> None:
        super().__init__(parent)
        self.browser = browser
        self.private = private

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:
        url = job.requestUrl()
        if url.host() == "start":
            html = self.browser.render_start_page(self.private)
            buf = QBuffer(job)
            buf.setData(QByteArray(html.encode("utf-8")))
            buf.open(QIODevice.OpenModeFlag.ReadOnly)
            job.reply(QByteArray(b"text/html;charset=utf-8"), buf)
        else:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)


class ZunoPage(QWebEnginePage):
    def __init__(self, profile: QWebEngineProfile, parent: Any, browser: "Browser") -> None:
        super().__init__(profile, parent)
        self.browser = browser

    def acceptNavigationRequest(self, url: QUrl, nav_type: QWebEnginePage.NavigationType, is_main_frame: bool) -> bool:
        if url.scheme() == "zuno" and url.host() == "action":
            self.browser.handle_action(url, self)
            return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)

    def javaScriptConsoleMessage(
        self, level: QWebEnginePage.JavaScriptConsoleMessageLevel, message: Optional[str], lineNumber: int, sourceID: Optional[str]
    ) -> None:
        return


class ZunoView(QWebEngineView):
    def __init__(self, browser: "Browser", tab: "BrowserTab", profile: QWebEngineProfile) -> None:
        super().__init__()
        self.browser = browser
        self.tab = tab
        self.setPage(ZunoPage(profile, self, browser))

    def createWindow(self, a0: QWebEnginePage.WebWindowType) -> Optional[QWebEngineView]:
        background = a0 == QWebEnginePage.WebWindowType.WebBrowserBackgroundTab
        new_tab = self.browser.new_tab(
            None, private=self.tab.private, background=background, load=False, workspace=self.tab.workspace
        )
        return new_tab.views[0]


class BrowserTab:
    def __init__(self, workspace: str, private: bool) -> None:
        self.id = uuid.uuid4().hex[:10]
        self.workspace = workspace
        self.private = private
        self.container = QSplitter(Qt.Orientation.Horizontal)
        self.container.setChildrenCollapsible(False)
        self.container.setHandleWidth(4)
        self.panes: list[Pane] = []
        self.views: list[ZunoView] = []
        self.active_pane = 0
        self.sync = False
        self.pinned = False
        self.muted = False
        self.audible = False
        self.title = "Новая вкладка"
        self.loading = False
        self.sleeping = False
        self.last_active = time.time()
        self.pending_url = ""
        self.button: TabButton = TabButton(self.id)

    @property
    def active_view(self) -> ZunoView:
        idx = min(self.active_pane, len(self.views) - 1)
        return self.views[idx]

    def url_string(self) -> str:
        if self.pending_url:
            return self.pending_url
        url = self.views[0].url()
        return url.toString() if not url.isEmpty() else START_URL


class EdgeGrip(QWidget):
    """Невидимая зона по краю окна для изменения размера безрамочного окна."""

    def __init__(self, parent: QWidget, edges: Qt.Edge, cursor: Qt.CursorShape) -> None:
        super().__init__(parent)
        self.edges = edges
        self.setCursor(cursor)

    def mousePressEvent(self, a0: Any) -> None:
        if a0 is not None and a0.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None:
                handle.startSystemResize(self.edges)


# ----------------------------------------------------------------------------------------------
# Главное окно
# ----------------------------------------------------------------------------------------------
class Browser(QWidget):
    def __init__(self, app: QApplication) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.app = app
        self.setWindowTitle("Zuno Browser")
        self.config = ConfigStore()
        self.theme = ThemeManager(self.config)
        self.sounds = SoundManager(self.config)

        self.tabs: list[BrowserTab] = []
        self.current: Optional[BrowserTab] = None
        self.closed_stack: list[dict[str, Any]] = []
        self.loaded_ws: set[str] = set()
        self.ws_last: dict[str, str] = {}
        self.zen = False
        self.html_fs = False
        self.studio_open = False
        self.anim_enabled = True
        self._overlay_shown = False
        self._top_mode = "docked"
        self._strip_pos = ""
        self._top_h = 0
        self._was_maximized = False
        self._top_anim: Optional[QPropertyAnimation] = None
        self._studio_anim: Optional[QPropertyAnimation] = None
        self._dialogs: dict[str, Any] = {}
        ids = [w["id"] for w in self.config.data["workspaces"]]
        self.active_ws: str = self.config.data.get("active_workspace", ids[0])
        if self.active_ws not in ids:
            self.active_ws = ids[0]

        self._setup_profiles()
        self._build_ui()
        self._setup_shortcuts()
        self._setup_timers()

        self.theme.changed.connect(self.apply_theme_debounced)
        self.app.focusChanged.connect(self._on_focus_changed)
        self.app.aboutToQuit.connect(self._shutdown)

        self.apply_theme_now()
        self.apply_all_settings()
        win = self.config.data["window"]
        self.resize(int(win.get("width", 1360)), int(win.get("height", 860)))
        if win.get("maximized"):
            self.showMaximized()
        # Фиксируем минимальный размер окна явно: иначе при переключении Overlay/Zen
        # панель выходит из layout, минимальный размер меняется, и оконный менеджер
        # может «пережать» окно под новые хинты.
        mh = self.minimumSizeHint()
        if mh.width() > 0 and mh.height() > 0:
            self.setMinimumSize(mh)
        self.switch_workspace(self.active_ws)

    # ------------------------------------------------------------------ профили и загрузки
    def _setup_profiles(self) -> None:
        s = self.config.data["settings"]
        self.adblock = AdBlocker(self)
        self.adblock.enabled = bool(s.get("adblock", True))
        self.profile = QWebEngineProfile("ZunoMain", self)
        self.profile.setPersistentStoragePath(str(DATA_DIR / "profile"))
        self.profile.setCachePath(str(DATA_DIR / "cache"))
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)
        self.private_profile = QWebEngineProfile(self)  # без имени = off-the-record (в памяти)
        self.handlers: list[ZunoSchemeHandler] = []
        for prof, private in ((self.profile, False), (self.private_profile, True)):
            prof.setUrlRequestInterceptor(self.adblock)
            handler = ZunoSchemeHandler(self, private, self)
            prof.installUrlSchemeHandler(QByteArray(b"zuno"), handler)
            self.handlers.append(handler)
            prof.downloadRequested.connect(self.on_download_requested)
            st = prof.settings()
            st.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
            st.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
            st.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        self.downloads = DownloadManager(downloads or str(Path.home() / "Downloads"))
        self.downloads.itemFinished.connect(self._on_download_finished)

    def on_download_requested(self, request: Any) -> None:
        self.downloads.handle(request)
        self.toast(f"⇩ Загрузка: {request.downloadFileName()}")
        self.sounds.play("click")

    def _mini_timer_done(self) -> None:
        self.sounds.play("done")
        self.toast("◷ Мини-таймер завершён")

    def _on_download_finished(self, item: Any) -> None:
        if item.state == "done":
            self.sounds.play("done")
            self.toast(f"✔ Загружено: {item.name}")
        elif item.state == "failed":
            self.sounds.play("warn")
            self.toast(f"✖ Ошибка загрузки: {item.name}")

    # ------------------------------------------------------------------ построение интерфейса
    def _tool(self, text: str, tip: str, slot: Optional[Callable[[], Any]], checkable: bool = False, name: str = "") -> QToolButton:
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setCheckable(checkable)
        if name:
            b.setObjectName(name)
        if slot is not None:
            b.clicked.connect(lambda _c=False, f=slot: f())
        return b

    def _build_ui(self) -> None:
        self.setObjectName("Browser")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(EDGE, EDGE, EDGE, EDGE)
        self.root.setSpacing(0)

        # --- верхний контейнер: заголовок + тулбар + закладки
        self.top = QWidget()
        tl = QVBoxLayout(self.top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)

        self.titlebar = TitleBar()
        self.titlebar.setObjectName("TitleBar")
        self.titlebar.doubleClicked.connect(self.toggle_maximize)
        tb = QHBoxLayout(self.titlebar)
        tb.setContentsMargins(8, 0, 0, 0)
        tb.setSpacing(6)
        brand = QLabel("ZUNO▪")
        brand.setObjectName("Brand")
        self.ws_btn = QToolButton()
        self.ws_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.ws_btn.setToolTip("Рабочие пространства")
        self.ws_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ws_menu = QMenu(self)
        self.ws_menu.aboutToShow.connect(self._rebuild_ws_menu)
        self.ws_btn.setMenu(self.ws_menu)
        self.title_slot = QHBoxLayout()
        self.title_slot.setContentsMargins(0, 0, 0, 0)
        self.title_slot.setSpacing(0)
        tb.addWidget(brand)
        tb.addWidget(self.ws_btn)
        tb.addLayout(self.title_slot, 1)
        drag_zone = QWidget()
        drag_zone.setMinimumWidth(44)
        tb.addWidget(drag_zone)
        self.btn_min = self._tool("—", "Свернуть", self.showMinimized, name="WinBtn")
        self.btn_max = self._tool("▢", "Развернуть", self.toggle_maximize, name="WinBtn")
        self.btn_close = self._tool("✕", "Закрыть", self.close, name="WinBtn")
        self.btn_close.setObjectName("WinClose")
        self.btn_close.setProperty("winbtn", True)
        for b in (self.btn_min, self.btn_max, self.btn_close):
            tb.addWidget(b)
        tl.addWidget(self.titlebar)

        self.toolbar = QFrame()
        self.toolbar.setObjectName("ToolBar")
        tbl = QHBoxLayout(self.toolbar)
        tbl.setContentsMargins(8, 5, 8, 5)
        tbl.setSpacing(4)
        self.btn_back = self._tool("◀", "Назад (Alt+←)", self.go_back)
        self.btn_fwd = self._tool("▶", "Вперёд (Alt+→)", self.go_forward)
        self.btn_reload = self._tool("↻", "Обновить (F5) / остановить", self.reload_or_stop)
        self.btn_home = self._tool("⌂", "Домашняя страница", self.go_home)
        for b in (self.btn_back, self.btn_fwd, self.btn_reload, self.btn_home):
            tbl.addWidget(b)

        self.addr_frame = QFrame()
        self.addr_frame.setObjectName("AddressFrame")
        af = QHBoxLayout(self.addr_frame)
        af.setContentsMargins(6, 0, 4, 0)
        af.setSpacing(4)
        self.sec_badge = QLabel("ZUNO")
        self.sec_badge.setObjectName("SecBadge")
        self.ghost_badge = QLabel("GHOST")
        self.ghost_badge.setObjectName("GhostBadge")
        self.ghost_badge.hide()
        self.address = AddressBar()
        self.address.setObjectName("AddressBar")
        self.address.setPlaceholderText("Введите адрес или поисковый запрос…")
        self.address.returnPressed.connect(lambda: self.navigate(self.address.text()))
        self.address.focusChanged.connect(self._address_focus)
        self.star_btn = self._tool("☆", "В закладки (Ctrl+D)", self.toggle_bookmark)
        af.addWidget(self.sec_badge)
        af.addWidget(self.ghost_badge)
        af.addWidget(self.address, 1)
        af.addWidget(self.star_btn)
        tbl.addWidget(self.addr_frame, 1)

        self.btn_sync = self._tool("⇄", "Split: синхронная навигация в обеих панелях", self.toggle_sync, True)
        self.btn_orient = self._tool("⇅", "Split: горизонтально / вертикально", self.toggle_split_orientation)
        self.btn_sync.hide()
        self.btn_orient.hide()
        tbl.addWidget(self.btn_sync)
        tbl.addWidget(self.btn_orient)

        self.btn_zen = self._tool("ZEN", "Zen / Focus режим (F11)", self.toggle_zen, True, "ModeBtn")
        self.btn_overlay = self._tool(
            "OVERLAY",
            "Интерфейс Zuno поверх страницы: панель плавает над сайтом (Ctrl+Shift+O)",
            self.toggle_overlay,
            True,
            "ModeBtn",
        )
        self.btn_split = self._tool("SPLIT", "Разделённый экран (Ctrl+\\)", self.toggle_split, True, "ModeBtn")
        self.btn_ghost = self._tool("GHOST", "Приватный режим", None, True, "ModeBtn")
        self.btn_ghost.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        gm = QMenu(self)
        gm.addAction("Новая приватная вкладка (Ctrl+Shift+N)", self.new_private_tab)
        gm.addAction("Мгновенная очистка (закрыть приватные вкладки + чистка кэша)", self.instant_wipe)
        self.btn_ghost.setMenu(gm)
        self.btn_eyes = self._tool("EYES", "Ночной режим, фильтр синего света, режим чтения", None, True, "ModeBtn")
        self.btn_eyes.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_eyes.setMenu(self._build_eyes_menu())
        self.btn_perf = self._tool("PERF", "Режим производительности (Game Mode)", self.toggle_performance, True, "ModeBtn")
        for b in (self.btn_zen, self.btn_overlay, self.btn_split, self.btn_ghost, self.btn_eyes, self.btn_perf):
            tbl.addWidget(b)

        self.btn_ads = self._tool("ADS 0", "Блокировщик рекламы и трекеров (клик — вкл/выкл)", self.toggle_adblock, True)
        self.monitor_lbl = QLabel("RAM — · CPU —")
        self.monitor_lbl.setObjectName("Muted")
        self.btn_shot = self._tool("◉", "Скриншот видимой области (Ctrl+Shift+S)", self.take_screenshot)
        self.btn_dl = self._tool("⇩", "Загрузки (Ctrl+J)", self.show_downloads)
        self.btn_studio = self._tool("✦", "Zuno Studio — настройки внешнего вида (Ctrl+,)", self.toggle_studio, True)
        self.btn_menu = self._tool("≡", "Меню", None)
        self.btn_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_menu.setMenu(self._build_main_menu())
        tbl.addWidget(self.btn_ads)
        tbl.addWidget(self.monitor_lbl)
        for b in (self.btn_shot, self.btn_dl, self.btn_studio, self.btn_menu):
            tbl.addWidget(b)
        tl.addWidget(self.toolbar)

        self.loadbar = QProgressBar()
        self.loadbar.setObjectName("LoadBar")
        self.loadbar.setRange(0, 100)
        self.loadbar.setTextVisible(False)
        self.loadbar.setFixedHeight(3)
        tl.addWidget(self.loadbar)

        self.bookmarks_bar = BookmarksBar()
        self.bookmarks_bar.openRequested.connect(self.navigate)
        self.bookmarks_bar.removeRequested.connect(self.remove_bookmark)
        self.bookmarks_bar.manageRequested.connect(self.show_bookmarks)
        tl.addWidget(self.bookmarks_bar)
        self.root.addWidget(self.top)

        # --- тело: [вкладки слева] [контент] [боковая панель] [Studio]
        self.body_w = QWidget()
        bl = QHBoxLayout(self.body_w)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        self.left_wrap = QWidget()
        self.left_layout = QVBoxLayout(self.left_wrap)
        self.left_layout.setContentsMargins(0, 0, 0, 0)
        self.left_layout.setSpacing(0)
        content_col = QWidget()
        cl = QVBoxLayout(content_col)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.host = HostFrame()
        hl = QVBoxLayout(self.host)
        hl.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        hl.addWidget(self.stack)
        self.findbar = FindBar()
        self.findbar.findRequested.connect(self.find_text)
        cl.addWidget(self.host, 1)
        cl.addWidget(self.findbar)

        self.sidebar = SideBar(self.config)
        self.sidebar.openRequested.connect(self.navigate)
        self.sidebar.timerFinished.connect(self._mini_timer_done)
        self.sidebar.bookmarks.refresh(self.config.data["bookmarks"])
        self.studio = Studio(self)
        self.studio.closeRequested.connect(lambda: self.set_studio_open(False))
        self.studio.setMaximumWidth(0)
        self.studio.hide()
        bl.addWidget(self.left_wrap)
        bl.addWidget(content_col, 1)
        bl.addWidget(self.sidebar)
        bl.addWidget(self.studio)
        self.root.addWidget(self.body_w, 1)

        self.bottom_wrap = QWidget()
        self.bottom_layout = QVBoxLayout(self.bottom_wrap)
        self.bottom_layout.setContentsMargins(0, 0, 0, 0)
        self.bottom_layout.setSpacing(0)
        self.root.addWidget(self.bottom_wrap)

        self.status = QStatusBar()
        self.status.setSizeGripEnabled(False)
        self.lbl_perf = QLabel("")
        self.lbl_block = QLabel("ADS 0")
        self.lbl_zoom = QLabel("100%")
        self.lbl_mode = QLabel("")
        for w in (self.lbl_mode, self.lbl_perf, self.lbl_block, self.lbl_zoom):
            self.status.addPermanentWidget(w)
        self.root.addWidget(self.status)

        # --- вкладки
        self.strip = TabStrip()
        self.strip.newTabRequested.connect(lambda: self.new_tab())

        # --- плавающие элементы
        self.pomo = PomodoroWidget(self.host)
        self.pomo.phaseFinished.connect(self._pomodoro_phase)
        self.host.resized.connect(self._place_floaters)
        self.toast_w = Toast(self)
        self.palette_w = CommandPalette(self)
        self.monitor = SystemMonitor(self)
        self.monitor.updated.connect(self._monitor_update)

        self.grips: list[EdgeGrip] = []
        C = Qt.Edge
        S = Qt.CursorShape
        for edges, cur in (
            (C.LeftEdge, S.SizeHorCursor),
            (C.RightEdge, S.SizeHorCursor),
            (C.TopEdge, S.SizeVerCursor),
            (C.BottomEdge, S.SizeVerCursor),
            (C.LeftEdge | C.TopEdge, S.SizeFDiagCursor),
            (C.RightEdge | C.BottomEdge, S.SizeFDiagCursor),
            (C.RightEdge | C.TopEdge, S.SizeBDiagCursor),
            (C.LeftEdge | C.BottomEdge, S.SizeBDiagCursor),
        ):
            self.grips.append(EdgeGrip(self, edges, cur))

    def _build_eyes_menu(self) -> QMenu:
        m = QMenu(self)
        self.act_zuno_style = m.addAction("Zuno-стиль страниц (цвета Ember на сайтах)")
        self.act_zuno_style.setCheckable(True)
        self.act_zuno_style.triggered.connect(lambda _c=False: self.toggle_zuno_style())
        self.act_night = m.addAction("Тёмная тема для любых сайтов")
        self.act_night.setCheckable(True)
        self.act_night.triggered.connect(lambda _c=False: self.toggle_night())
        m.addSeparator()
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(12, 4, 12, 6)
        self.blue_lbl = QLabel("Фильтр синего света: 0%")
        self.blue_slider = QSlider(Qt.Orientation.Horizontal)
        self.blue_slider.setRange(0, 100)
        self.blue_slider.setValue(int(self.config.get("settings.blue_light", 0)))
        self.blue_slider.setMinimumWidth(190)
        self.blue_slider.valueChanged.connect(self._blue_changed)
        bl.addWidget(self.blue_lbl)
        bl.addWidget(self.blue_slider)
        wa = QWidgetAction(m)
        wa.setDefaultWidget(box)
        m.addAction(wa)
        m.addSeparator()
        m.addAction("Режим чтения — чистый текст статьи (Ctrl+Shift+R)", self.toggle_reader)
        return m

    def _build_main_menu(self) -> QMenu:
        m = QMenu(self)
        m.addAction("Новая вкладка\tCtrl+T", lambda: self.new_tab())
        m.addAction("Новая приватная вкладка\tCtrl+Shift+N", self.new_private_tab)
        m.addAction("Восстановить закрытую вкладку\tCtrl+Shift+T", self.restore_closed_tab)
        m.addSeparator()
        m.addAction("История\tCtrl+H", self.show_history)
        m.addAction("Менеджер закладок", self.show_bookmarks)
        m.addAction("Загрузки\tCtrl+J", self.show_downloads)
        m.addSeparator()
        m.addAction("Поиск по странице\tCtrl+F", self.open_find)
        m.addAction("Увеличить\tCtrl++", lambda: self.zoom(0.1))
        m.addAction("Уменьшить\tCtrl+-", lambda: self.zoom(-0.1))
        m.addAction("Масштаб 100%\tCtrl+0", lambda: self.zoom(0))
        m.addAction("Скриншот\tCtrl+Shift+S", self.take_screenshot)
        m.addSeparator()
        m.addAction("Zuno Studio\tCtrl+,", self.toggle_studio)
        m.addAction("Командная палитра\tCtrl+K", self.open_palette)
        m.addAction("Боковая панель\tCtrl+B", self.toggle_sidebar)
        m.addAction("Интерфейс поверх страницы\tCtrl+Shift+O", self.toggle_overlay)
        m.addSeparator()
        m.addAction("Выход", self.close)
        return m

    # ------------------------------------------------------------------ горячие клавиши и таймеры
    def _setup_shortcuts(self) -> None:
        def sc(seq: str, fn: Callable[[], Any]) -> None:
            s = QShortcut(QKeySequence(seq), self)
            s.setContext(Qt.ShortcutContext.WindowShortcut)
            s.activated.connect(fn)

        sc("Ctrl+T", lambda: self.new_tab())
        sc("Ctrl+W", self.close_current_tab)
        sc("Ctrl+Shift+T", self.restore_closed_tab)
        sc("Ctrl+Shift+N", self.new_private_tab)
        sc("Ctrl+L", self.focus_address)
        sc("F6", self.focus_address)
        sc("Ctrl+F", self.open_find)
        sc("Ctrl++", lambda: self.zoom(0.1))
        sc("Ctrl+=", lambda: self.zoom(0.1))
        sc("Ctrl+-", lambda: self.zoom(-0.1))
        sc("Ctrl+0", lambda: self.zoom(0))
        sc("F11", self.toggle_zen)
        sc("Ctrl+Shift+O", self.toggle_overlay)
        sc("Ctrl+K", self.open_palette)
        sc("Ctrl+D", self.toggle_bookmark)
        sc("Ctrl+H", self.show_history)
        sc("Ctrl+J", self.show_downloads)
        sc("Ctrl+Shift+S", self.take_screenshot)
        sc("Ctrl+Shift+R", self.toggle_reader)
        sc("Ctrl+,", self.toggle_studio)
        sc("Ctrl+B", self.toggle_sidebar)
        sc("Ctrl+\\", self.toggle_split)
        sc("Ctrl+Tab", lambda: self.cycle_tab(1))
        sc("Ctrl+PgDown", lambda: self.cycle_tab(1))
        sc("Ctrl+Shift+Tab", lambda: self.cycle_tab(-1))
        sc("Ctrl+PgUp", lambda: self.cycle_tab(-1))
        sc("Alt+Left", self.go_back)
        sc("Alt+Right", self.go_forward)
        sc("F5", self.reload_or_stop)
        sc("Ctrl+R", self.reload_or_stop)
        sc("Esc", self._escape)
        for i in range(1, 10):
            sc(f"Ctrl+{i}", lambda n=i: self.goto_tab_number(n))

    def _setup_timers(self) -> None:
        self.hover_timer = QTimer(self)
        self.hover_timer.setInterval(90)
        self.hover_timer.timeout.connect(self._hover_tick)
        self.sleep_timer = QTimer(self)
        self.sleep_timer.setInterval(15000)
        self.sleep_timer.timeout.connect(self.sleep_check)
        self.sleep_timer.start()
        self.stat_timer = QTimer(self)
        self.stat_timer.setInterval(1000)
        self.stat_timer.timeout.connect(self._update_stats)
        self.stat_timer.start()
        self.session_timer = QTimer(self)
        self.session_timer.setInterval(8000)
        self.session_timer.timeout.connect(self.save_session)
        self.session_timer.start()
        self._theme_timer = QTimer(self)
        self._theme_timer.setSingleShot(True)
        self._theme_timer.setInterval(25)
        self._theme_timer.timeout.connect(self.apply_theme_now)
        self._start_timer = QTimer(self)
        self._start_timer.setSingleShot(True)
        self._start_timer.setInterval(300)
        self._start_timer.timeout.connect(self._do_refresh_start)
        self._inject_timer = QTimer(self)
        self._inject_timer.setSingleShot(True)
        self._inject_timer.setInterval(80)
        self._inject_timer.timeout.connect(self.update_injection)

    # ------------------------------------------------------------------ тема и настройки
    def apply_theme_debounced(self) -> None:
        self._theme_timer.start()

    def apply_theme_now(self) -> None:
        self.app.setStyleSheet(self.theme.qss())
        d = DENSITY.get(self.config.get("settings.density", "standard"), DENSITY["standard"])
        self.strip.set_tab_height(d["tab_h"])
        c = self.theme.colors()
        self.ws_btn.setStyleSheet(f"QToolButton {{ color: {c['accent']}; font-weight: bold; background: transparent; border-color: transparent; }}")
        for t in self.tabs:
            t.button.set_height(d["tab_h"])
            repolish(t.button)
        self.sidebar.bookmarks.refresh(self.config.data["bookmarks"])
        self.refresh_start_pages()

    def set_setting(self, key: str, value: Any) -> None:
        self.config.set(f"settings.{key}", value)
        self.on_setting_changed(key)

    def on_setting_changed(self, key: str) -> None:
        if key in LAYOUT_KEYS:
            self.apply_chrome()
            if key == "show_monitor":
                self.apply_monitor()
        elif key in ("density", "custom_qss"):
            self.apply_theme_debounced()
        elif key == "adblock":
            self.adblock.enabled = bool(self.config.get("settings.adblock", True))
        elif key in ("night_mode", "blue_light", "site_css", "zuno_style"):
            self._inject_timer.start()
        elif key == "performance_mode":
            self.apply_performance()
        elif key in ("search_engine", "home_url"):
            self.refresh_start_pages()
        self.sync_mode_buttons()

    def apply_all_settings(self) -> None:
        s = self.config.data["settings"]
        self.adblock.enabled = bool(s.get("adblock", True))
        self.blue_slider.blockSignals(True)
        self.blue_slider.setValue(int(s.get("blue_light", 0)))
        self.blue_slider.blockSignals(False)
        self.blue_lbl.setText(f"Фильтр синего света: {int(s.get('blue_light', 0))}%")
        self.update_injection()
        self.apply_performance()
        self.apply_chrome()
        self.apply_monitor()
        self.bookmarks_bar.set_bookmarks(self.config.data["bookmarks"])
        self.sync_mode_buttons()

    def dur(self, ms: int) -> int:
        return ms if self.anim_enabled else 0

    def toast(self, text: str) -> None:
        self.toast_w.popup(text)

    # ------------------------------------------------------------------ расположение и видимость панелей
    def _place_strip(self, pos: str) -> None:
        for lay in (self.title_slot, self.left_layout, self.bottom_layout):
            lay.removeWidget(self.strip)
        self.strip.hide()
        self.strip.setParent(None)
        target = {"top": self.title_slot, "left": self.left_layout, "bottom": self.bottom_layout}[pos]
        target.addWidget(self.strip)
        self.strip.set_orientation(pos != "left")
        self.strip.setProperty("pos", pos)
        repolish(self.strip)
        self.strip.show()
        self._strip_pos = pos

    def apply_chrome(self) -> None:
        s = self.config.data["settings"]
        pos = str(s.get("tabs_position", "top"))
        if pos not in ("top", "left", "bottom"):
            pos = "top"
        hide_all = self.zen or self.html_fs
        if self._strip_pos != pos:
            self._place_strip(pos)
        self.left_wrap.setVisible(pos == "left" and not hide_all)
        self.bottom_wrap.setVisible(pos == "bottom" and not hide_all)
        self.bookmarks_bar.setVisible(bool(s.get("show_bookmarks_bar", True)))
        self.status.setVisible(bool(s.get("show_statusbar", True)) and not hide_all)
        self.sidebar.setVisible(bool(s.get("show_sidebar", True)) and not hide_all)
        self.btn_home.setVisible(bool(s.get("show_home", True)))
        self.monitor_lbl.setVisible(bool(s.get("show_monitor", False)))
        if hide_all and self.studio_open:
            self.set_studio_open(False)
        overlay = bool(s.get("overlay_ui", False)) and not self.zen
        mode = "hidden" if self.html_fs else ("floating" if self.zen else ("overlay" if overlay else "docked"))
        self._set_top_mode(mode)
        self.update_margins()
        self.refresh_strip()

    def _overlay_geo(self) -> tuple[int, int, int, int]:
        """Геометрия панели, плавающей поверх страницы (внутри рамки окна)."""
        m = 0 if (self.isMaximized() or self.isFullScreen()) else EDGE
        h = self.top.sizeHint().height() or self.top.height()
        self._top_h = h
        return m, m, max(1, self.width() - 2 * m), h

    def _pin_window(self, geo: Any, state: Any, delays: tuple[int, ...] = (0, 80, 300, 700)) -> None:
        """Не даёт окну изменить размер/состояние при переключении режимов панели."""
        fs = Qt.WindowState.WindowFullScreen
        mx = Qt.WindowState.WindowMaximized
        if state & fs:
            return  # переходы в/из fullscreen управляет update_fullscreen

        def pin() -> None:
            try:
                cur = self.windowState()
                if (state & mx) and not (cur & (mx | fs)):
                    self.setWindowState(state)
                if (
                    not (state & mx)
                    and not (self.isMaximized() or self.isFullScreen())
                    and self.geometry() != geo
                ):
                    self.setGeometry(geo)
            except Exception:
                pass

        for ms in delays:
            QTimer.singleShot(ms, pin)

    def _set_top_mode(self, mode: str) -> None:
        if mode == self._top_mode:
            return
        keep_geo = self.geometry()
        keep_state = self.windowState()
        old = self._top_mode
        self._top_mode = mode
        if old == "floating":
            self._overlay_shown = False
        if mode == "docked":
            if self.root.indexOf(self.top) < 0:
                self.root.insertWidget(0, self.top)
            self.top.show()
        elif mode == "hidden":
            self.top.hide()
        elif mode == "overlay":
            # интерфейс Zuno плавает поверх контента страницы
            if self._top_anim is not None:
                self._top_anim.stop()
            self.root.removeWidget(self.top)
            self.top.setParent(self)
            x, y, w, h = self._overlay_geo()
            self.top.setGeometry(x, y, w, h)
            self.top.show()
            self.top.raise_()
            self._overlay_shown = True
        else:  # floating
            if self._top_anim is not None:
                self._top_anim.stop()
            self.root.removeWidget(self.top)
            self.top.setParent(self)
            h = self.top.sizeHint().height()
            self._top_h = h
            self.top.setGeometry(0, -h, self.width(), h)
            self.top.show()
            self.top.raise_()
        self._pin_window(keep_geo, keep_state)

    def update_margins(self) -> None:
        full = self.isMaximized() or self.isFullScreen()
        m = 0 if full else EDGE
        self.root.setContentsMargins(m, m, m, m)
        for g in self.grips:
            g.setVisible(not full)
        self._place_grips()
        if self._top_mode == "overlay":
            x, y, w, h = self._overlay_geo()
            self.top.setGeometry(x, y, w, h)
        self.btn_max.setText("❐" if self.isMaximized() else "▢")

    def _place_grips(self) -> None:
        if not hasattr(self, "grips"):
            return
        w, h, g, c = self.width(), self.height(), EDGE, 12
        geo = [
            (0, c, g, h - 2 * c),
            (w - g, c, g, h - 2 * c),
            (c, 0, w - 2 * c, g),
            (c, h - g, w - 2 * c, g),
            (0, 0, c, c),
            (w - c, h - c, c, c),
            (w - c, 0, c, c),
            (0, h - c, c, c),
        ]
        for grip, (x, y, gw, gh) in zip(self.grips, geo):
            grip.setGeometry(x, y, max(1, gw), max(1, gh))
            grip.raise_()

    def resizeEvent(self, a0: Any) -> None:
        super().resizeEvent(a0)
        if not hasattr(self, "grips"):
            return
        self._place_grips()
        if self._top_mode == "floating":
            self.top.resize(self.width(), self.top.height())
        elif self._top_mode == "overlay":
            x, y, w, h = self._overlay_geo()
            self.top.setGeometry(x, y, w, h)
            self.top.raise_()
        self._place_floaters()

    def changeEvent(self, a0: Any) -> None:
        super().changeEvent(a0)
        if a0 is not None and a0.type() == QEvent.Type.WindowStateChange and hasattr(self, "grips"):
            self.update_margins()

    def _place_floaters(self) -> None:
        self.pomo.adjustSize()
        self.pomo.move(max(0, self.host.width() - self.pomo.width() - 14), max(0, self.host.height() - self.pomo.height() - 14))

    def toggle_maximize(self) -> None:
        if self.isFullScreen():
            return
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # ------------------------------------------------------------------ вкладки
    def tab_by_id(self, tab_id: str) -> Optional[BrowserTab]:
        for t in self.tabs:
            if t.id == tab_id:
                return t
        return None

    def ws_tabs(self, ws_id: Optional[str] = None) -> list[BrowserTab]:
        ws_id = ws_id or self.active_ws
        return [t for t in self.tabs if t.workspace == ws_id]

    def home_url(self) -> str:
        return str(self.config.get("settings.home_url", START_URL)) or START_URL

    def new_tab(
        self,
        url: Optional[str] = None,
        private: bool = False,
        background: bool = False,
        load: bool = True,
        workspace: Optional[str] = None,
        pinned: bool = False,
        pending: bool = False,
        title: str = "",
        sound: bool = True,
    ) -> BrowserTab:
        ws = workspace or self.active_ws
        tab = BrowserTab(ws, private)
        tab.pinned = pinned
        self._add_pane(tab)
        self.tabs.append(tab)
        self.stack.addWidget(tab.container)
        btn = tab.button
        btn.set_private(private)
        btn.set_pinned(pinned)
        btn.set_title(("◌ " if private else "") + (title or "Новая вкладка"))
        btn.clicked.connect(self._tab_clicked)
        btn.closeRequested.connect(self._tab_close_clicked)
        btn.muteRequested.connect(self._tab_mute_clicked)
        btn.contextRequested.connect(self._tab_context)
        if title:
            tab.title = title
        if pending and url:
            tab.pending_url = url
        elif load:
            target = url or self.home_url()
            tab.views[0].load(QUrl.fromUserInput(target))
        self.refresh_strip()
        if not background:
            self.activate_tab(tab)
        if sound:
            self.sounds.play("tab_open")
        self.schedule_session_save()
        return tab

    def new_private_tab(self) -> None:
        self.new_tab(START_URL, private=True)
        self.toast("GHOST: история и cookies не сохраняются")

    def _add_pane(self, tab: BrowserTab) -> ZunoView:
        profile = self.private_profile if tab.private else self.profile
        view = ZunoView(self, tab, profile)
        pane = Pane(view)
        tab.panes.append(pane)
        tab.views.append(view)
        tab.container.addWidget(pane)
        pane.activated.connect(lambda p, t=tab: self.set_active_pane(t, p))
        pane.closeRequested.connect(lambda p, t=tab: self.close_pane(t, p))
        page = view.page()
        if page is not None:
            page.setAudioMuted(tab.muted)
            page.linkHovered.connect(self._on_link_hover)
            page.windowCloseRequested.connect(lambda t=tab: self.close_tab(t))
            page.fullScreenRequested.connect(self._on_fullscreen_request)
            page.recentlyAudibleChanged.connect(lambda a, t=tab: self.on_audible(t, a))
            page.findTextFinished.connect(lambda res, t=tab: self._on_find_result(t, res))
        view.titleChanged.connect(lambda title, t=tab, v=view: self.on_title(t, v, title))
        view.urlChanged.connect(lambda u, t=tab, v=view: self.on_url(t, v, u))
        view.iconChanged.connect(lambda ic, t=tab, v=view: self.on_icon(t, v, ic))
        view.loadStarted.connect(lambda t=tab: self.on_load_started(t))
        view.loadProgress.connect(lambda p, t=tab: self.on_progress(t, p))
        view.loadFinished.connect(lambda ok, t=tab, v=view: self.on_load_finished(t, v, ok))
        return view

    def refresh_strip(self) -> None:
        visible = self.ws_tabs()
        ordered = [t for t in visible if t.pinned] + [t for t in visible if not t.pinned]
        self.strip.set_buttons([t.button for t in ordered], [t.button for t in self.tabs])

    def _tab_clicked(self, tab_id: str) -> None:
        t = self.tab_by_id(tab_id)
        if t:
            self.activate_tab(t)

    def _tab_close_clicked(self, tab_id: str) -> None:
        t = self.tab_by_id(tab_id)
        if t:
            self.close_tab(t)

    def _tab_mute_clicked(self, tab_id: str) -> None:
        t = self.tab_by_id(tab_id)
        if t:
            self.toggle_mute(t)

    def activate_tab(self, tab: BrowserTab) -> None:
        if tab not in self.tabs:
            return
        if tab.workspace != self.active_ws:
            self.ws_last[tab.workspace] = tab.id
            self.switch_workspace(tab.workspace)
            return
        self.current = tab
        tab.last_active = time.time()
        if tab.sleeping:
            self.wake_tab(tab)
        if tab.pending_url:
            url = tab.pending_url
            tab.pending_url = ""
            tab.views[0].load(QUrl.fromUserInput(url))
        self.stack.setCurrentWidget(tab.container)
        if self._top_mode == "overlay":
            self.top.raise_()
        for t in self.tabs:
            t.button.set_active(t is tab)
        self.ws_last[tab.workspace] = tab.id
        self.update_split_ui(tab)
        self.sync_chrome()
        self.schedule_session_save()

    def close_current_tab(self) -> None:
        if self.current:
            self.close_tab(self.current)

    def close_tab(self, tab: BrowserTab, record: bool = True) -> None:
        if tab not in self.tabs:
            return
        if record and not tab.private:
            url = tab.url_string()
            if url and not url.startswith("zuno://"):
                self.closed_stack.append({"url": url, "pinned": tab.pinned, "workspace": tab.workspace, "title": tab.title})
                del self.closed_stack[:-30]
        siblings = self.ws_tabs(tab.workspace)
        idx = siblings.index(tab)
        was_current = tab is self.current
        self.tabs.remove(tab)
        self.stack.removeWidget(tab.container)
        tab.container.deleteLater()
        tab.button.hide()
        tab.button.deleteLater()
        if was_current:
            self.current = None
        remaining = self.ws_tabs(tab.workspace)
        if not remaining:
            if tab.workspace == self.active_ws:
                self.new_tab(sound=False)
        elif was_current:
            self.refresh_strip()
            self.activate_tab(remaining[min(idx, len(remaining) - 1)])
        self.refresh_strip()
        self.sounds.play("tab_close")
        self.schedule_session_save()

    def restore_closed_tab(self) -> None:
        if not self.closed_stack:
            self.toast("Нет закрытых вкладок")
            return
        info = self.closed_stack.pop()
        ws = info["workspace"] if any(w["id"] == info["workspace"] for w in self.config.data["workspaces"]) else self.active_ws
        self.new_tab(info["url"], workspace=ws, pinned=bool(info.get("pinned")))

    def cycle_tab(self, step: int) -> None:
        tabs = self.ws_tabs()
        ordered = [t for t in tabs if t.pinned] + [t for t in tabs if not t.pinned]
        if len(ordered) < 2 or self.current not in ordered:
            return
        i = ordered.index(self.current)
        self.activate_tab(ordered[(i + step) % len(ordered)])

    def goto_tab_number(self, n: int) -> None:
        tabs = self.ws_tabs()
        ordered = [t for t in tabs if t.pinned] + [t for t in tabs if not t.pinned]
        if not ordered:
            return
        self.activate_tab(ordered[-1] if n == 9 else ordered[min(n, len(ordered)) - 1])

    def toggle_pin(self, tab: BrowserTab) -> None:
        tab.pinned = not tab.pinned
        tab.button.set_pinned(tab.pinned)
        self.refresh_strip()
        self.schedule_session_save()

    def duplicate_tab(self, tab: BrowserTab) -> None:
        self.new_tab(tab.url_string(), private=tab.private, workspace=tab.workspace)

    def toggle_mute(self, tab: BrowserTab) -> None:
        tab.muted = not tab.muted
        for v in tab.views:
            page = v.page()
            if page is not None:
                page.setAudioMuted(tab.muted)
        tab.button.set_audio(tab.audible, tab.muted)

    def on_audible(self, tab: BrowserTab, audible: bool) -> None:
        tab.audible = audible
        tab.button.set_audio(audible, tab.muted)

    def _tab_context(self, tab_id: str, pos: QPoint) -> None:
        tab = self.tab_by_id(tab_id)
        if not tab:
            return
        m = QMenu(self)
        m.addAction("Открепить" if tab.pinned else "Закрепить (Pin)", lambda: self.toggle_pin(tab))
        m.addAction("Дублировать", lambda: self.duplicate_tab(tab))
        m.addAction("Включить звук" if tab.muted else "Выключить звук вкладки", lambda: self.toggle_mute(tab))
        m.addAction("Обновить", lambda: tab.views[0].reload())
        m.addSeparator()
        sub = m.addMenu("Переместить в пространство")
        for ws in self.config.data["workspaces"]:
            if ws["id"] != tab.workspace:
                sub.addAction(f"{ws['icon']} {ws['name']}", lambda w=ws["id"]: self.move_tab_to_ws(tab, w))
        m.addSeparator()
        m.addAction("Закрыть", lambda: self.close_tab(tab))
        m.addAction("Закрыть остальные", lambda: self.close_others(tab))
        m.exec(pos)

    def close_others(self, keep: BrowserTab) -> None:
        for t in list(self.ws_tabs(keep.workspace)):
            if t is not keep and not t.pinned:
                self.close_tab(t)

    def move_tab_to_ws(self, tab: BrowserTab, ws_id: str) -> None:
        old_ws = tab.workspace
        was_current = tab is self.current
        tab.workspace = ws_id
        if ws_id not in self.loaded_ws:
            tab.pending_url = tab.url_string()
        if was_current:
            rest = self.ws_tabs(old_ws)
            if rest:
                self.activate_tab(rest[0])
            else:
                self.new_tab(sound=False)
        self.refresh_strip()
        self.toast("Вкладка перемещена")

    # ------------------------------------------------------------------ события страниц
    def on_title(self, tab: BrowserTab, view: ZunoView, title: str) -> None:
        if tab.views and view is tab.views[0]:
            tab.title = title or "Новая вкладка"
            tab.button.set_title(("◌ " if tab.private else "") + tab.title)
        if tab is self.current:
            self.setWindowTitle(f"{tab.title} — Zuno")
        for i, v in enumerate(tab.views):
            if v is view and len(tab.views) > 1:
                tab.panes[i].set_label("AB"[i] if i < 2 else "?", title)

    def on_url(self, tab: BrowserTab, view: ZunoView, url: QUrl) -> None:
        if tab is self.current:
            self.update_address()
            self.update_nav_buttons()
            self.update_star()

    def on_icon(self, tab: BrowserTab, view: ZunoView, icon: Any) -> None:
        if view is tab.views[0] and not tab.loading:
            tab.button.set_icon(icon)

    def on_load_started(self, tab: BrowserTab) -> None:
        tab.loading = True
        tab.button.set_loading(True)
        if tab is self.current:
            self.btn_reload.setText("✕")
            self.loadbar.setValue(6)

    def on_progress(self, tab: BrowserTab, p: int) -> None:
        if tab is self.current:
            self.loadbar.setValue(p)

    def on_load_finished(self, tab: BrowserTab, view: ZunoView, ok: bool) -> None:
        tab.loading = False
        tab.button.set_icon(tab.views[0].icon())
        if tab is self.current:
            self.btn_reload.setText("↻")
            self.loadbar.setValue(0)
            self.update_nav_buttons()
        url = view.url()
        if ok and not tab.private and url.scheme() in ("http", "https"):
            hist = self.config.data["history"]
            last = hist[-1] if hist else None
            if not last or last.get("url") != url.toString():
                hist.append({"title": view.title() or url.host(), "url": url.toString(), "time": time.time()})
                del hist[:-3000]
                self.config.schedule_save()
        page = view.page()
        if page is not None and not url.scheme() == "zuno":
            page.runJavaScript(self._injection_js())

    def _on_link_hover(self, url: str) -> None:
        self.status.showMessage(url, 4000) if url else self.status.clearMessage()

    def _on_fullscreen_request(self, request: Any) -> None:
        request.accept()
        self.html_fs = bool(request.toggleOn())
        self.apply_chrome()
        self.update_fullscreen()

    def _on_focus_changed(self, old: Any, new: Any) -> None:
        # плавающая панель всегда остаётся поверх веб-контента
        if self._top_mode == "overlay" and new is not None and (new is self.stack or self.stack.isAncestorOf(new)):
            self.top.raise_()
        t = self.current
        if not t or len(t.views) < 2 or new is None:
            return
        for i, v in enumerate(t.views):
            if new is v or v.isAncestorOf(new):
                if t.active_pane != i:
                    self.set_active_pane(t, t.panes[i])
                break

    # ------------------------------------------------------------------ адресная строка и навигация
    def navigate(self, text: str, new_tab: bool = False) -> None:
        url = smart_url(text, str(self.config.get("settings.search_engine", "Google")))
        if not url or not self.current:
            return
        if new_tab:
            self.new_tab(url)
            return
        tab = self.current
        tab.pending_url = ""
        views = tab.views if (tab.sync and len(tab.views) > 1) else [tab.active_view]
        for v in views:
            v.load(QUrl.fromUserInput(url))
        tab.active_view.setFocus()

    def focus_address(self) -> None:
        if self._top_mode == "floating":
            self._show_overlay()
        self.address.setFocus()
        self.address.selectAll()

    def _address_focus(self, focused: bool) -> None:
        self.addr_frame.setProperty("focused", focused)
        repolish(self.addr_frame)
        if focused:
            self._update_completer()
        else:
            self.update_address()

    def _update_completer(self) -> None:
        from PyQt6.QtCore import QStringListModel
        from PyQt6.QtWidgets import QCompleter

        seen: list[str] = []
        for b in self.config.data["bookmarks"]:
            seen.append(str(b.get("url", "")))
        for h in reversed(self.config.data["history"][-300:]):
            u = str(h.get("url", ""))
            if u not in seen:
                seen.append(u)
        completer = QCompleter(QStringListModel(seen[:400]), self.address)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.activated.connect(lambda text: self.navigate(text))
        self.address.setCompleter(completer)

    def update_address(self) -> None:
        t = self.current
        if not t:
            return
        url = QUrl(t.pending_url) if t.pending_url else t.active_view.url()
        if url.isEmpty() or is_start_url(url):
            text, badge, kind = "", "ZUNO", "zuno"
        elif url.scheme() == "https":
            text, badge, kind = url.toString(), "HTTPS", "https"
        elif url.scheme() == "http":
            text, badge, kind = url.toString(), "HTTP !", "http"
        elif url.scheme() == "file":
            text, badge, kind = url.toString(), "FILE", "file"
        else:
            text, badge, kind = url.toString(), url.scheme().upper() or "?", "other"
        self.sec_badge.setText(badge)
        self.sec_badge.setProperty("sec", kind)
        repolish(self.sec_badge)
        if not self.address.hasFocus():
            self.address.setText(text)
            self.address.setCursorPosition(0)

    def update_nav_buttons(self) -> None:
        t = self.current
        if not t:
            return
        h = t.active_view.history()
        if h is not None:
            self.btn_back.setEnabled(h.canGoBack())
            self.btn_fwd.setEnabled(h.canGoForward())

    def _nav_views(self) -> list[ZunoView]:
        t = self.current
        if not t:
            return []
        return t.views if (t.sync and len(t.views) > 1) else [t.active_view]

    def go_back(self) -> None:
        for v in self._nav_views():
            v.back()

    def go_forward(self) -> None:
        for v in self._nav_views():
            v.forward()

    def reload_or_stop(self) -> None:
        t = self.current
        if not t:
            return
        if t.pending_url:
            self.activate_tab(t)
            return
        for v in self._nav_views():
            if t.loading:
                v.stop()
            else:
                v.reload()

    def go_home(self) -> None:
        self.navigate(self.home_url())

    def sync_chrome(self) -> None:
        t = self.current
        if not t:
            return
        self.update_address()
        self.update_nav_buttons()
        self.btn_reload.setText("✕" if t.loading else "↻")
        self.toolbar.setProperty("ghost", t.private)
        repolish(self.toolbar)
        self.ghost_badge.setVisible(t.private)
        self.lbl_zoom.setText(f"{int(round(t.active_view.zoomFactor() * 100))}%")
        self.setWindowTitle(f"{t.title} — Zuno")
        self.update_star()
        self.sync_mode_buttons()

    # ------------------------------------------------------------------ закладки
    def current_page_info(self) -> tuple[str, str]:
        t = self.current
        if not t:
            return "", ""
        url = t.url_string()
        return (t.active_view.title() or t.title), url

    def update_star(self) -> None:
        _title, url = self.current_page_info()
        marked = any(b.get("url") == url for b in self.config.data["bookmarks"])
        self.star_btn.setText("★" if marked else "☆")

    def toggle_bookmark(self) -> None:
        title, url = self.current_page_info()
        if not url or url.startswith("zuno://"):
            self.toast("Откройте сайт, чтобы добавить закладку")
            return
        bms = self.config.data["bookmarks"]
        existing = [b for b in bms if b.get("url") == url]
        if existing:
            for b in existing:
                bms.remove(b)
            self.toast("☆ Закладка удалена")
        else:
            bms.append({"title": title or url, "url": url})
            self.toast("★ Добавлено в закладки")
            self.sounds.play("click")
        self.bookmarks_changed()

    def remove_bookmark(self, idx: int) -> None:
        bms = self.config.data["bookmarks"]
        if 0 <= idx < len(bms):
            del bms[idx]
            self.bookmarks_changed()

    def bookmarks_changed(self) -> None:
        self.config.schedule_save()
        self.bookmarks_bar.set_bookmarks(self.config.data["bookmarks"])
        self.sidebar.bookmarks.refresh(self.config.data["bookmarks"])
        self.update_star()

    # ------------------------------------------------------------------ диалоги
    def _show_dialog(self, key: str, factory: Callable[[], Any]) -> None:
        dlg = self._dialogs.get(key)
        if dlg is None:
            dlg = factory()
            self._dialogs[key] = dlg
        else:
            if hasattr(dlg, "populate"):
                dlg.populate()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def show_history(self) -> None:
        self._show_dialog("history", lambda: HistoryDialog(self.config, lambda u: self.new_tab(u), self))

    def show_bookmarks(self) -> None:
        def make() -> BookmarksDialog:
            d = BookmarksDialog(self.config, lambda u: self.new_tab(u), self.current_page_info, self)
            d.changed.connect(self.bookmarks_changed)
            return d

        self._show_dialog("bookmarks", make)

    def show_downloads(self) -> None:
        self._show_dialog("downloads", lambda: DownloadsDialog(self.downloads, self))

    # ------------------------------------------------------------------ поиск, масштаб, скриншот
    def open_find(self) -> None:
        self.findbar.open_bar()

    def find_text(self, text: str, backward: bool, case: bool) -> None:
        if not self.current:
            return
        flags = QWebEnginePage.FindFlag(0)
        if backward:
            flags |= QWebEnginePage.FindFlag.FindBackward
        if case:
            flags |= QWebEnginePage.FindFlag.FindCaseSensitively
        if not text:
            self.current.active_view.findText("")
            self.findbar.set_result(0, 0)
            return
        self.current.active_view.findText(text, flags)

    def _on_find_result(self, tab: BrowserTab, result: Any) -> None:
        if tab is self.current:
            self.findbar.set_result(int(result.activeMatch()), int(result.numberOfMatches()))

    def zoom(self, delta: float) -> None:
        if not self.current:
            return
        v = self.current.active_view
        z = 1.0 if delta == 0 else max(0.25, min(5.0, round(v.zoomFactor() + delta, 2)))
        v.setZoomFactor(z)
        self.lbl_zoom.setText(f"{int(round(z * 100))}%")
        self.toast(f"Масштаб {int(round(z * 100))}%")

    def take_screenshot(self) -> None:
        if not self.current:
            return
        view = self.current.active_view
        pix = view.grab()
        if pix.isNull():
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                from PyQt6 import sip

                tl = view.mapToGlobal(QPoint(0, 0))
                pix = screen.grabWindow(sip.voidptr(0), tl.x(), tl.y(), view.width(), view.height())
        folder = Path(self.downloads.directory)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / time.strftime("zuno_screenshot_%Y%m%d_%H%M%S.png")
        if not pix.isNull() and pix.save(str(path), "PNG"):
            self.sounds.play("done")
            self.toast(f"◉ Скриншот сохранён: {path.name}")
        else:
            self.sounds.play("warn")
            self.toast("Не удалось сделать скриншот")

    # ------------------------------------------------------------------ рабочие пространства
    def ws_by_id(self, ws_id: str) -> Optional[dict[str, Any]]:
        for w in self.config.data["workspaces"]:
            if w["id"] == ws_id:
                return w
        return None

    def load_workspace(self, ws: dict[str, Any]) -> None:
        self.loaded_ws.add(ws["id"])
        saved = [t for t in ws.get("tabs", []) if isinstance(t, dict) and t.get("url")]
        if not self.config.get("settings.restore_session", True) or not saved:
            tab = self.new_tab(workspace=ws["id"], background=True, sound=False)
            self.ws_last[ws["id"]] = tab.id
            return
        created: list[BrowserTab] = []
        for item in saved:
            created.append(
                self.new_tab(
                    str(item["url"]),
                    workspace=ws["id"],
                    background=True,
                    pinned=bool(item.get("pinned")),
                    pending=True,
                    title=str(item.get("title", "")),
                    sound=False,
                )
            )
        idx = int(ws.get("active", 0))
        self.ws_last[ws["id"]] = created[idx if 0 <= idx < len(created) else 0].id

    def switch_workspace(self, ws_id: str) -> None:
        ws = self.ws_by_id(ws_id)
        if not ws:
            return
        self.active_ws = ws_id
        self.config.data["active_workspace"] = ws_id
        if ws_id not in self.loaded_ws:
            self.load_workspace(ws)
        self.theme.set_accent_override(str(ws.get("color", "")))
        self.update_ws_button()
        self.refresh_strip()
        tabs = self.ws_tabs(ws_id)
        target = self.tab_by_id(self.ws_last.get(ws_id, ""))
        if target is None or target.workspace != ws_id:
            target = tabs[0] if tabs else None
        if target is None:
            target = self.new_tab(workspace=ws_id, background=True, sound=False)
        self.activate_tab(target)
        self.config.schedule_save()

    def update_ws_button(self) -> None:
        ws = self.ws_by_id(self.active_ws)
        if ws:
            self.ws_btn.setText(f"{ws['icon']} {ws['name']} ▾")

    def _rebuild_ws_menu(self) -> None:
        m = self.ws_menu
        m.clear()
        for ws in self.config.data["workspaces"]:
            label = f"{ws['icon']}  {ws['name']}" + ("   ✔" if ws["id"] == self.active_ws else "")
            m.addAction(label, lambda w=ws["id"]: self.switch_workspace(w))
        m.addSeparator()
        m.addAction("+ Новое пространство…", self.add_workspace)
        m.addAction("✎ Изменить текущее…", self.edit_workspace)
        m.addAction("🗑 Удалить текущее", self.delete_workspace)

    def add_workspace(self) -> None:
        data = WorkspaceDialog.ask(None, self.theme.colors()["accent"], self)
        if not data:
            return
        ws = {"id": uuid.uuid4().hex[:6], **data, "tabs": [], "active": 0}
        self.config.data["workspaces"].append(ws)
        self.config.schedule_save()
        self.switch_workspace(ws["id"])

    def edit_workspace(self) -> None:
        ws = self.ws_by_id(self.active_ws)
        if not ws:
            return
        data = WorkspaceDialog.ask(ws, self.theme.colors()["accent"], self)
        if data:
            ws.update(data)
            self.theme.set_accent_override(str(ws.get("color", "")))
            self.update_ws_button()
            self.config.schedule_save()

    def delete_workspace(self) -> None:
        wss = self.config.data["workspaces"]
        if len(wss) <= 1:
            self.toast("Нельзя удалить последнее пространство")
            return
        ws = self.ws_by_id(self.active_ws)
        if not ws:
            return
        if QMessageBox.question(self, "Zuno", f"Удалить пространство «{ws['name']}» и закрыть его вкладки?") != QMessageBox.StandardButton.Yes:
            return
        for t in list(self.ws_tabs(ws["id"])):
            self.tabs.remove(t)
            self.stack.removeWidget(t.container)
            t.container.deleteLater()
            t.button.hide()
            t.button.deleteLater()
        self.current = None
        wss.remove(ws)
        self.loaded_ws.discard(ws["id"])
        self.switch_workspace(wss[0]["id"])

    # ------------------------------------------------------------------ сессия
    def schedule_session_save(self) -> None:
        self.config.schedule_save()

    def save_session(self) -> None:
        for ws in self.config.data["workspaces"]:
            if ws["id"] not in self.loaded_ws:
                continue
            tabs = [t for t in self.tabs if t.workspace == ws["id"] and not t.private]
            ordered = [t for t in tabs if t.pinned] + [t for t in tabs if not t.pinned]
            ws["tabs"] = [{"url": t.url_string(), "pinned": t.pinned, "title": t.title} for t in ordered]
            last = self.ws_last.get(ws["id"])
            ws["active"] = next((i for i, t in enumerate(ordered) if t.id == last), 0)
        self.config.data["active_workspace"] = self.active_ws
        self.config.schedule_save()

    def _shutdown(self) -> None:
        """Сохраняет всё и освобождает страницы до удаления профилей (без предупреждений Qt)."""
        self._flush_all()
        from PyQt6 import sip

        for t in list(self.tabs):
            try:
                sip.delete(t.container)
            except Exception:
                pass
        self.tabs.clear()
        self.current = None

    def _flush_all(self) -> None:
        self.sidebar.notes.flush()
        self.save_session()
        self.config.save()

    def closeEvent(self, a0: Any) -> None:
        win = self.config.data["window"]
        win["maximized"] = self.isMaximized()
        if not self.isMaximized() and not self.isFullScreen():
            win["width"], win["height"] = self.width(), self.height()
        self._flush_all()
        self.palette_w.close()
        for dlg in self._dialogs.values():
            dlg.close()
        super().closeEvent(a0)

    # ------------------------------------------------------------------ Split-Screen
    def toggle_split(self) -> None:
        t = self.current
        if not t:
            return
        if len(t.views) == 1:
            view = self._add_pane(t)
            view.load(QUrl.fromUserInput(self.home_url()))
            t.container.setSizes([1, 1])
            t.active_pane = 1
            self.toast("Split: перетащите границу мышью; ⇄ — синхронная навигация")
        else:
            self.close_pane(t, t.panes[1])
            return
        self.sounds.play("mode")
        self.update_split_ui(t)
        self.sync_chrome()

    def close_pane(self, tab: BrowserTab, pane: Pane) -> None:
        if len(tab.panes) < 2 or pane not in tab.panes:
            return
        idx = tab.panes.index(pane)
        view = tab.views[idx]
        tab.panes.pop(idx)
        tab.views.pop(idx)
        pane.setParent(None)
        pane.deleteLater()
        del view
        tab.active_pane = 0
        tab.sync = False
        tab.title = tab.views[0].title() or tab.title
        tab.button.set_title(("◌ " if tab.private else "") + tab.title)
        self.update_split_ui(tab)
        self.sync_chrome()
        self.sounds.play("mode")

    def set_active_pane(self, tab: BrowserTab, pane: Pane) -> None:
        if pane in tab.panes:
            tab.active_pane = tab.panes.index(pane)
            self.update_split_ui(tab)
            if tab is self.current:
                self.update_address()
                self.update_nav_buttons()
                self.update_star()

    def update_split_ui(self, tab: BrowserTab) -> None:
        split = len(tab.views) > 1
        for i, pane in enumerate(tab.panes):
            pane.set_split(split)
            pane.set_active(split and i == tab.active_pane)
            pane.set_label("AB"[i] if i < 2 else "?", tab.views[i].title() or "Новая вкладка")
        if tab is self.current:
            self.btn_split.setChecked(split)
            self.btn_sync.setVisible(split)
            self.btn_orient.setVisible(split)
            self.btn_sync.setChecked(tab.sync)

    def toggle_sync(self) -> None:
        t = self.current
        if t and len(t.views) > 1:
            t.sync = not t.sync
            self.btn_sync.setChecked(t.sync)
            self.toast("Адресная строка: " + ("синхронно в обеих панелях" if t.sync else "только активная панель"))

    def toggle_split_orientation(self) -> None:
        t = self.current
        if t and len(t.views) > 1:
            horizontal = t.container.orientation() == Qt.Orientation.Horizontal
            t.container.setOrientation(Qt.Orientation.Vertical if horizontal else Qt.Orientation.Horizontal)

    # ------------------------------------------------------------------ Интерфейс поверх страницы (Overlay)
    def toggle_overlay(self) -> None:
        on = not bool(self.config.get("settings.overlay_ui", False))
        self.set_setting("overlay_ui", on)
        self.sounds.play("mode")
        self.toast(
            "Интерфейс поверх страницы: включён — панель Zuno плавает над сайтом"
            if on
            else "Интерфейс поверх страницы: выключен — панель снова сверху у страницы"
        )

    # ------------------------------------------------------------------ Zen / Focus
    def toggle_zen(self) -> None:
        self.zen = not self.zen
        if self.zen:
            self.pomo.show()
            self.pomo.raise_()
            self.hover_timer.start()
            self.toast("ZEN: наведите курсор на верхний край, чтобы показать панель · F11 — выход")
        else:
            self.pomo.hide()
            self.hover_timer.stop()
        self.apply_chrome()
        self.update_fullscreen()
        self._place_floaters()
        self.sync_mode_buttons()
        self.sounds.play("mode")

    def update_fullscreen(self) -> None:
        want = self.zen or self.html_fs
        if want and not self.isFullScreen():
            self._was_maximized = self.isMaximized()
            self.showFullScreen()
        elif not want and self.isFullScreen():
            if getattr(self, "_was_maximized", False):
                self.showMaximized()
            else:
                self.showNormal()
        self.update_margins()

    def _show_overlay(self) -> None:
        if self._overlay_shown or self._top_mode != "floating":
            return
        self._overlay_shown = True
        h = self.top.sizeHint().height()
        self._top_h = h
        self.top.resize(self.width(), h)
        self.top.raise_()
        self._animate_top(0)

    def _hide_overlay(self) -> None:
        if not self._overlay_shown:
            return
        self._overlay_shown = False
        self._animate_top(-self._top_h)

    def _animate_top(self, end_y: int) -> None:
        if self._top_anim is not None:
            self._top_anim.stop()
        d = self.dur(160)
        if d == 0:
            self.top.move(0, end_y)
            return
        anim = QPropertyAnimation(self.top, b"pos", self)
        anim.setDuration(d)
        anim.setStartValue(self.top.pos())
        anim.setEndValue(QPoint(0, end_y))
        anim.start()
        self._top_anim = anim

    def _hover_tick(self) -> None:
        if self._top_mode != "floating" or not self.isActiveWindow():
            return
        lp = self.mapFromGlobal(QCursor.pos())
        inside = self.rect().contains(lp)
        if not self._overlay_shown:
            if inside and lp.y() <= 3:
                self._show_overlay()
        else:
            busy = QApplication.activePopupWidget() is not None or self.address.hasFocus()
            if not busy and (not inside or lp.y() > self._top_h + 8):
                self._hide_overlay()

    def _pomodoro_phase(self, phase: str) -> None:
        self.sounds.play("done")
        self.toast("🍅 Время фокуса!" if phase == "focus" else "☕ Перерыв — отдохните")

    def _escape(self) -> None:
        if self.findbar.isVisible():
            self.findbar.close_bar()
        elif self.html_fs and self.current:
            self.current.active_view.page().triggerAction(QWebEnginePage.WebAction.ExitFullScreen)  # type: ignore[union-attr]
        elif self.zen:
            self.toggle_zen()

    # ------------------------------------------------------------------ Ghost / приватный режим
    def instant_wipe(self, silent: bool = False) -> None:
        for t in [t for t in self.tabs if t.private]:
            self.close_tab(t, record=False)
        self.private_profile.clearHttpCache()
        self.private_profile.clearAllVisitedLinks()
        store = self.private_profile.cookieStore()
        if store is not None:
            store.deleteAllCookies()
        if not silent:
            self.sounds.play("mode")
            self.toast("GHOST: приватные вкладки закрыты, кэш и cookies очищены")
            self.sync_mode_buttons()

    # ------------------------------------------------------------------ Night / Reader
    def _injection_js(self) -> str:
        s = self.config.data["settings"]
        return build_injection_js(
            bool(s.get("night_mode")),
            int(s.get("blue_light", 0)),
            str(s.get("site_css", "")),
            bool(s.get("zuno_style", True)),
        )

    def update_injection(self) -> None:
        js = self._injection_js()
        for prof in (self.profile, self.private_profile):
            coll = prof.scripts()
            for old in coll.find("zuno-inject"):
                coll.remove(old)
            script = QWebEngineScript()
            script.setName("zuno-inject")
            script.setSourceCode(js)
            script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            script.setRunsOnSubFrames(False)
            coll.insert(script)
        for t in self.tabs:
            if t.sleeping or t.pending_url:
                continue
            for v in t.views:
                page = v.page()
                if page is not None and v.url().scheme() != "zuno":
                    page.runJavaScript(js)
        self.blue_lbl.setText(f"Фильтр синего света: {int(self.config.get('settings.blue_light', 0))}%")

    def toggle_night(self) -> None:
        on = not bool(self.config.get("settings.night_mode", False))
        self.set_setting("night_mode", on)
        self.sounds.play("mode")
        self.toast("Ночной режим сайтов: " + ("включён" if on else "выключен"))

    def toggle_zuno_style(self) -> None:
        on = not bool(self.config.get("settings.zuno_style", True))
        self.set_setting("zuno_style", on)
        self.sounds.play("mode")
        self.toast(
            "Zuno-стиль страниц: включён — сайты в цветах Ember"
            if on
            else "Zuno-стиль страниц: выключен — сайты в своих цветах"
        )

    def _blue_changed(self, value: int) -> None:
        self.blue_lbl.setText(f"Фильтр синего света: {value}%")
        self.set_setting("blue_light", int(value))

    def toggle_reader(self) -> None:
        if not self.current:
            return
        url = self.current.active_view.url()
        if url.scheme() not in ("http", "https", "file"):
            self.toast("Режим чтения работает на обычных страницах")
            return
        page = self.current.active_view.page()
        if page is not None:
            page.runJavaScript(build_reader_js(self.theme.colors()))
        self.sounds.play("mode")

    # ------------------------------------------------------------------ Performance / Game mode
    def toggle_performance(self) -> None:
        on = not bool(self.config.get("settings.performance_mode", False))
        self.set_setting("performance_mode", on)
        self.sounds.play("mode")
        self.toast("PERF: " + ("анимации выключены, фоновые вкладки засыпают" if on else "обычный режим"))

    def apply_performance(self) -> None:
        perf = bool(self.config.get("settings.performance_mode", False))
        self.anim_enabled = not perf
        for prof in (self.profile, self.private_profile):
            prof.settings().setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, not perf)
        self.lbl_perf.setVisible(perf)
        self.apply_monitor()
        self.refresh_start_pages()
        if not perf:
            self.lbl_mode.setText("")

    def apply_monitor(self) -> None:
        perf = bool(self.config.get("settings.performance_mode", False))
        if perf or bool(self.config.get("settings.show_monitor", False)):
            self.monitor.start()
        else:
            self.monitor.stop()

    def _monitor_update(self, text: str) -> None:
        self.monitor_lbl.setText(text)
        sleeping = sum(1 for t in self.tabs if t.sleeping)
        self.lbl_perf.setText(f"⚡ {text} · сон: {sleeping}")

    def sleep_check(self) -> None:
        if not self.config.get("settings.performance_mode", False):
            return
        limit = int(self.config.get("settings.sleep_after_sec", 120))
        now = time.time()
        for t in self.tabs:
            if t is self.current or t.sleeping or t.audible or t.loading or t.pending_url:
                continue
            if now - t.last_active > limit:
                self.sleep_tab(t)

    def sleep_tab(self, tab: BrowserTab) -> None:
        tab.sleeping = True
        tab.button.set_sleeping(True)
        for v in tab.views:
            page = v.page()
            if page is None:
                continue
            try:
                page.setLifecycleState(QWebEnginePage.LifecycleState.Frozen)
            except Exception:
                continue
            QTimer.singleShot(400, lambda t=tab, p=page: self._discard(t, p))

    def _discard(self, tab: BrowserTab, page: QWebEnginePage) -> None:
        try:
            if tab.sleeping and tab is not self.current:
                page.setLifecycleState(QWebEnginePage.LifecycleState.Discarded)
        except RuntimeError:
            pass

    def wake_tab(self, tab: BrowserTab) -> None:
        tab.sleeping = False
        tab.button.set_sleeping(False)
        for v in tab.views:
            page = v.page()
            if page is not None:
                page.setLifecycleState(QWebEnginePage.LifecycleState.Active)

    def _update_stats(self) -> None:
        n = self.adblock.blocked
        self.btn_ads.setText(f"ADS {n}")
        self.lbl_block.setText(f"Заблокировано: {n}")

    def toggle_adblock(self) -> None:
        on = not bool(self.config.get("settings.adblock", True))
        self.set_setting("adblock", on)
        self.toast("Блокировщик рекламы: " + ("включён" if on else "выключен"))

    def toggle_sidebar(self) -> None:
        self.set_setting("show_sidebar", not bool(self.config.get("settings.show_sidebar", True)))

    def sync_mode_buttons(self) -> None:
        s = self.config.data["settings"]
        t = self.current
        self.btn_zen.setChecked(self.zen)
        self.btn_overlay.setChecked(bool(s.get("overlay_ui", False)))
        self.btn_perf.setChecked(bool(s.get("performance_mode")))
        self.btn_ads.setChecked(bool(s.get("adblock", True)))
        self.btn_studio.setChecked(self.studio_open)
        night = bool(s.get("night_mode"))
        blue = int(s.get("blue_light", 0)) > 0
        zuno_style = bool(s.get("zuno_style", True))
        self.act_night.setChecked(night)
        self.act_zuno_style.setChecked(zuno_style)
        self.btn_eyes.setChecked(night or blue or zuno_style)
        if t:
            self.btn_ghost.setChecked(t.private)
            self.btn_split.setChecked(len(t.views) > 1)
        modes = []
        if self.zen:
            modes.append("ZEN")
        if t and t.private:
            modes.append("GHOST")
        if t and len(t.views) > 1:
            modes.append("SPLIT")
        if s.get("performance_mode"):
            modes.append("PERF")
        if self._top_mode == "overlay":
            modes.append("OVERLAY")
        if night:
            modes.append("NIGHT")
        self.lbl_mode.setText(" · ".join(modes))

    # ------------------------------------------------------------------ Zuno Studio
    def toggle_studio(self) -> None:
        self.set_studio_open(not self.studio_open)

    def set_studio_open(self, open_: bool) -> None:
        if open_ == self.studio_open:
            return
        if open_ and (self.zen or self.html_fs):
            self.btn_studio.setChecked(False)
            return
        self.studio_open = open_
        self.btn_studio.setChecked(open_)
        width = 410
        if self._studio_anim is not None:
            self._studio_anim.stop()
        self.studio.setMinimumWidth(0)
        if open_:
            self.studio.refresh()
            self.studio.show()
        d = self.dur(180)
        if d == 0:
            if open_:
                self.studio.setFixedWidth(width)
            else:
                self.studio.setMaximumWidth(0)
                self.studio.hide()
            return
        anim = QPropertyAnimation(self.studio, b"maximumWidth", self)
        anim.setDuration(d)
        anim.setStartValue(self.studio.maximumWidth() if open_ else width)
        anim.setEndValue(width if open_ else 0)

        def done() -> None:
            if open_:
                self.studio.setFixedWidth(width)
            else:
                self.studio.hide()

        anim.finished.connect(done)
        if open_:
            self.studio.setMaximumWidth(0)
            anim.setStartValue(0)
        anim.start()
        self._studio_anim = anim

    def refresh_start_pages(self) -> None:
        self._start_timer.start()

    def _do_refresh_start(self) -> None:
        for t in self.tabs:
            if t.sleeping or t.pending_url:
                continue
            for v in t.views:
                if is_start_url(v.url()):
                    page = v.page()
                    if page is not None:
                        page.triggerAction(QWebEnginePage.WebAction.Reload)

    def set_start_image(self, path: str) -> bool:
        if import_background_image(path):
            self.config.set("start_page.has_image", True)
            self.config.set("start_page.bg_type", "image")
            self.refresh_start_pages()
            return True
        return False

    def render_start_page(self, private: bool) -> str:
        c = self.theme.colors()
        return build_start_page(
            self.config.data,
            c,
            self.theme.is_pixel(),
            self.theme.radius(),
            self.theme.font_family(),
            str(self.config.get("settings.search_engine", "Google")),
            private,
            self.anim_enabled,
            contrast_text(c["accent"]),
            contrast_text(c["accent2"]),
        )

    def handle_action(self, url: QUrl, page: QWebEnginePage) -> None:
        parsed = urlparse(url.toString())
        name = parsed.path.strip("/")
        q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        sp = self.config.data["start_page"]
        engine = str(self.config.get("settings.search_engine", "Google"))

        def idx() -> int:
            try:
                return int(q.get("i", "-1"))
            except ValueError:
                return -1

        def load_in_page(target: str) -> None:
            try:
                page.load(QUrl.fromUserInput(target))
            except RuntimeError:
                pass

        def reload_page() -> None:
            try:
                page.triggerAction(QWebEnginePage.WebAction.Reload)
            except RuntimeError:
                pass

        if name == "search":
            target = smart_url(q.get("q", ""), engine)
            if target:
                QTimer.singleShot(0, lambda: load_in_page(target))
            return
        if name == "dial_add":
            link = smart_url(q.get("url", ""), engine)
            if link:
                sp["speed_dial"].append({"title": q.get("title", "").strip() or q.get("url", ""), "url": link})
        elif name == "dial_del":
            i = idx()
            if 0 <= i < len(sp["speed_dial"]):
                del sp["speed_dial"][i]
        elif name == "todo_add":
            text = q.get("text", "").strip()
            if text:
                sp["todos"].append({"text": text, "done": False})
        elif name == "todo_toggle":
            i = idx()
            if 0 <= i < len(sp["todos"]):
                sp["todos"][i]["done"] = not sp["todos"][i].get("done")
        elif name == "todo_del":
            i = idx()
            if 0 <= i < len(sp["todos"]):
                del sp["todos"][i]
        self.config.schedule_save()
        QTimer.singleShot(0, reload_page)

    # ------------------------------------------------------------------ экспорт / импорт
    def export_design(self) -> None:
        self.config.save()
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт дизайна Zuno", str(Path.home() / "zuno_design.json"), "Дизайн Zuno (*.json)"
        )
        if not path:
            return
        try:
            self.config.export_design(path)
            self.toast("Дизайн экспортирован")
        except OSError as exc:
            QMessageBox.warning(self, "Zuno", f"Не удалось сохранить файл:\n{exc}")

    def import_design(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Импорт дизайна Zuno", str(Path.home()), "Дизайн Zuno (*.json)")
        if not path:
            return
        try:
            self.config.import_design(path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Zuno", f"Не удалось импортировать:\n{exc}")
            return
        ids = [w["id"] for w in self.config.data["workspaces"]]
        if self.active_ws not in ids:
            self.active_ws = ids[0]
        self.sidebar.notes.edit.setPlainText(str(self.config.data.get("notes", "")))
        self.apply_theme_now()
        self.apply_all_settings()
        self.update_ws_button()
        ws = self.ws_by_id(self.active_ws)
        self.theme.set_accent_override(str(ws.get("color", "")) if ws else "")
        self.studio.refresh()
        self.sidebar.bookmarks.refresh(self.config.data["bookmarks"])
        self.toast("Дизайн импортирован")
        self.sounds.play("done")

    # ------------------------------------------------------------------ командная палитра
    def open_palette(self) -> None:
        self.palette_w.open_with(self.build_commands(), self)

    def build_commands(self) -> list[tuple[str, str, Callable[[], Any]]]:
        cmds: list[tuple[str, str, Callable[[], Any]]] = []

        def add(cat: str, label: str, fn: Callable[[], Any]) -> None:
            cmds.append((cat, label, fn))

        for t in self.tabs:
            ws = self.ws_by_id(t.workspace)
            where = f" · {ws['name']}" if ws else ""
            add("Вкладка", f"{t.title}{where}", lambda t=t: self.activate_tab(t))
        for b in self.config.data["bookmarks"]:
            add("Закладка", f"{b.get('title')} — {b.get('url')}", lambda u=str(b.get("url")): self.navigate(u))
        for name in PRESETS:
            add("Тема", name, lambda n=name: self.theme.apply_preset(n))
        add("Форма", "Pixel / Retro режим", lambda: self.theme.set_shape("pixel"))
        add("Форма", "Modern Smooth режим", lambda: self.theme.set_shape("modern"))
        for ws in self.config.data["workspaces"]:
            add("Пространство", f"{ws['icon']} {ws['name']}", lambda w=ws["id"]: self.switch_workspace(w))
        add("Режим", "Zen / Focus (F11)", self.toggle_zen)
        add("Режим", "Интерфейс поверх страницы (Ctrl+Shift+O)", self.toggle_overlay)
        add("Режим", "Zuno-стиль страниц (цвета Ember на сайтах)", self.toggle_zuno_style)
        add("Режим", "Split-Screen: включить / выключить", self.toggle_split)
        add("Режим", "Ghost: новая приватная вкладка", self.new_private_tab)
        add("Режим", "Ghost: мгновенная очистка", self.instant_wipe)
        add("Режим", "Ночная тема для сайтов", self.toggle_night)
        add("Режим", "Режим чтения (чистый текст)", self.toggle_reader)
        add("Режим", "Performance / Game Mode", self.toggle_performance)
        for label, val in (("выкл", 0), ("слабый", 25), ("средний", 50), ("сильный", 80)):
            add("Глаза", f"Фильтр синего света: {label}", lambda v=val: (self.blue_slider.setValue(v)))
        for lbl, pos in (("сверху", "top"), ("снизу", "bottom"), ("слева (вертикально)", "left")):
            add("Макет", f"Вкладки {lbl}", lambda p=pos: self.set_setting("tabs_position", p))
        for lbl, dens in (("компактный", "compact"), ("стандартный", "standard"), ("просторный", "spacious")):
            add("Макет", f"Плотность: {lbl}", lambda d=dens: self.set_setting("density", d))
        for eng in SEARCH_ENGINES:
            add("Поиск", f"Поисковик по умолчанию: {eng}", lambda e=eng: self.set_setting("search_engine", e))
        add("Команда", "Новая вкладка", lambda: self.new_tab())
        add("Команда", "Закрыть вкладку", self.close_current_tab)
        add("Команда", "Восстановить закрытую вкладку", self.restore_closed_tab)
        add("Команда", "Закрепить / открепить вкладку", lambda: self.current and self.toggle_pin(self.current))
        add("Команда", "Дублировать вкладку", lambda: self.current and self.duplicate_tab(self.current))
        add("Команда", "Выключить / включить звук вкладки", lambda: self.current and self.toggle_mute(self.current))
        add("Команда", "Поиск по странице", self.open_find)
        add("Команда", "Скриншот страницы", self.take_screenshot)
        add("Команда", "История", self.show_history)
        add("Команда", "Менеджер закладок", self.show_bookmarks)
        add("Команда", "Загрузки", self.show_downloads)
        add("Команда", "Добавить / убрать закладку", self.toggle_bookmark)
        add("Команда", "Zuno Studio (настройки внешнего вида)", self.toggle_studio)
        add("Команда", "Боковая панель: показать / скрыть", self.toggle_sidebar)
        add("Команда", "Блокировщик рекламы: вкл / выкл", self.toggle_adblock)
        add("Команда", "Звуки интерфейса: вкл / выкл", lambda: self.set_setting("sound", not bool(self.config.get("settings.sound", True))))
        add("Команда", "Экспорт дизайна…", self.export_design)
        add("Команда", "Импорт дизайна…", self.import_design)
        add("Команда", "Увеличить масштаб", lambda: self.zoom(0.1))
        add("Команда", "Уменьшить масштаб", lambda: self.zoom(-0.1))
        add("Команда", "Сбросить масштаб", lambda: self.zoom(0))
        add("Команда", "Выход", self.close)
        return cmds


def main() -> int:
    register_scheme()
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    app = QApplication(sys.argv)
    app.setApplicationName("Zuno Browser")
    app.setOrganizationName("Zuno")
    window = Browser(app)
    if not window.isMaximized():
        window.show()
    else:
        window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
