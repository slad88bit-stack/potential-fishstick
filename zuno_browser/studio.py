"""Zuno Studio — выдвижная панель кастомизации с живым предпросмотром (темы, макет, старт, CSS, файл)."""
from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from config_store import CONFIG_PATH
from theme_manager import COLOR_LABELS, PRESETS
from utils import SEARCH_ENGINES, smart_url
from widgets import ColorButton, SegmentedBar


class Studio(QFrame):
    closeRequested = pyqtSignal()

    def __init__(self, browser: Any) -> None:
        super().__init__()
        self.setObjectName("Drawer")
        self.b = browser
        self.config = browser.config
        self.theme = browser.theme
        self._loading = True
        self.combos: dict[str, QComboBox] = {}
        self.checks: dict[str, QCheckBox] = {}
        self.color_btns: dict[str, ColorButton] = {}
        self.sp_color_btns: dict[str, ColorButton] = {}
        self.sp_checks: dict[str, QCheckBox] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        head = QHBoxLayout()
        title = QLabel("✦ ZUNO STUDIO")
        title.setObjectName("Heading")
        sub = QLabel("изменения применяются сразу")
        sub.setObjectName("Muted")
        close = QToolButton()
        close.setText("✕")
        close.setToolTip("Закрыть панель")
        close.clicked.connect(lambda _c=False: self.closeRequested.emit())
        head.addWidget(title)
        head.addWidget(sub, 1)
        head.addWidget(close)
        root.addLayout(head)

        self.seg = SegmentedBar(["Темы", "Макет", "Старт", "CSS", "Файл"])
        self.stack = QStackedWidget()
        self.seg.changed.connect(self.stack.setCurrentIndex)
        root.addWidget(self.seg)
        root.addWidget(self.stack, 1)

        self._build_themes()
        self._build_layout()
        self._build_start()
        self._build_css()
        self._build_file()
        self.theme.changed.connect(self.refresh)
        self._loading = False
        self.refresh()

    # ------------------------------------------------------------------ вспомогательное
    def _page(self) -> QVBoxLayout:
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 6, 8, 6)
        lay.setSpacing(8)
        sc.setWidget(w)
        self.stack.addWidget(sc)
        return lay

    @staticmethod
    def _h(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("Heading")
        return lbl

    @staticmethod
    def _muted(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("Muted")
        lbl.setWordWrap(True)
        return lbl

    def _combo(self, key: str, items: list[tuple[str, str]], parent_layout: Any, label: str) -> QComboBox:
        cb = QComboBox()
        for text, value in items:
            cb.addItem(text, value)
        cb.currentIndexChanged.connect(lambda _i, k=key, c=cb: self._combo_changed(k, c))
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        row.addWidget(cb, 1)
        parent_layout.addLayout(row)
        self.combos[key] = cb
        return cb

    def _combo_changed(self, key: str, cb: QComboBox) -> None:
        if not self._loading:
            self.b.set_setting(key, cb.currentData())

    def _check(self, key: str, label: str, parent_layout: Any) -> QCheckBox:
        ch = QCheckBox(label)
        ch.toggled.connect(lambda v, k=key: self._check_changed(k, v))
        parent_layout.addWidget(ch)
        self.checks[key] = ch
        return ch

    def _check_changed(self, key: str, value: bool) -> None:
        if not self._loading:
            self.b.set_setting(key, bool(value))

    @staticmethod
    def _swatch(colors: dict[str, str]) -> QIcon:
        pm = QPixmap(56, 18)
        pm.fill(QColor(colors["window_bg"]))
        p = QPainter(pm)
        keys = ["panel_bg", "tab_active", "accent", "accent2", "text"]
        w = 56 // len(keys)
        for i, k in enumerate(keys):
            p.fillRect(i * w, 4, w, 10, QColor(colors[k]))
        p.setPen(QColor(colors["border"]))
        p.drawRect(0, 0, 55, 17)
        p.end()
        return QIcon(pm)

    # ------------------------------------------------------------------ страница «Темы»
    def _build_themes(self) -> None:
        lay = self._page()
        lay.addWidget(self._h("ПРЕСЕТЫ ТЕМ"))
        self.preset_list = QListWidget()
        self.preset_list.setIconSize(QSize(56, 18))
        for name, data in PRESETS.items():
            self.preset_list.addItem(QListWidgetItem(self._swatch(data["colors"]), name))
        self.preset_list.setFixedHeight(len(PRESETS) * 32 + 10)
        self.preset_list.itemClicked.connect(self._preset_clicked)
        lay.addWidget(self.preset_list)
        self.preset_lbl = self._muted("")
        lay.addWidget(self.preset_lbl)

        lay.addWidget(self._h("РЕДАКТОР СВОЕЙ ТЕМЫ"))
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        for row, (key, label) in enumerate(COLOR_LABELS):
            btn = ColorButton("#000000", label)
            btn.colorChanged.connect(lambda c, k=key: self._color_changed(k, c))
            grid.addWidget(QLabel(label), row, 0)
            grid.addWidget(btn, row, 1)
            self.color_btns[key] = btn
        lay.addLayout(grid)

        lay.addWidget(self._h("СТИЛЬ ФОРМЫ"))
        self.shape_seg = SegmentedBar(["Pixel / Retro", "Modern Smooth"])
        self.shape_seg.changed.connect(self._shape_changed)
        lay.addWidget(self.shape_seg)
        self.shape_hint = self._muted("")
        lay.addWidget(self.shape_hint)
        rrow = QHBoxLayout()
        rrow.addWidget(QLabel("Скругление:"))
        self.radius_slider = QSlider(Qt.Orientation.Horizontal)
        self.radius_slider.setRange(0, 16)
        self.radius_slider.valueChanged.connect(self._radius_changed)
        self.radius_lbl = QLabel("0 px")
        rrow.addWidget(self.radius_slider, 1)
        rrow.addWidget(self.radius_lbl)
        lay.addLayout(rrow)
        lay.addStretch(1)

    def _preset_clicked(self, item: QListWidgetItem) -> None:
        self.theme.apply_preset(item.text())
        self.b.sounds.play("mode")

    def _color_changed(self, key: str, color: str) -> None:
        if not self._loading:
            self.theme.set_color(key, color)

    def _shape_changed(self, idx: int) -> None:
        if not self._loading:
            self.theme.set_shape("pixel" if idx == 0 else "modern")

    def _radius_changed(self, value: int) -> None:
        self.radius_lbl.setText(f"{value} px")
        if not self._loading:
            self.theme.set_radius(value)

    # ------------------------------------------------------------------ страница «Макет»
    def _build_layout(self) -> None:
        lay = self._page()
        lay.addWidget(self._h("РАСПОЛОЖЕНИЕ ВКЛАДОК"))
        self._combo(
            "tabs_position",
            [("Сверху", "top"), ("Снизу", "bottom"), ("Вертикально слева", "left")],
            lay,
            "Вкладки:",
        )
        lay.addWidget(self._h("ПЛОТНОСТЬ ИНТЕРФЕЙСА"))
        self._combo(
            "density",
            [("Компактный", "compact"), ("Стандартный", "standard"), ("Просторный", "spacious")],
            lay,
            "Плотность:",
        )
        lay.addWidget(self._h("ВИДИМОСТЬ ЭЛЕМЕНТОВ"))
        self._check("show_bookmarks_bar", "Панель закладок", lay)
        self._check("show_statusbar", "Строка состояния", lay)
        self._check("show_sidebar", "Боковая панель", lay)
        self._check("show_home", "Кнопка «Домой»", lay)
        self._check("show_monitor", "Виджет системного монитора (RAM/CPU)", lay)
        self._check("zuno_style", "Zuno-стиль страниц (цвета Ember на сайтах)", lay)
        self._check("overlay_ui", "Интерфейс поверх страницы (панель плавает над сайтом)", lay)
        lay.addWidget(
            self._muted(
                "Подсказка: Ctrl+Shift+O — панель Zuno поверх страницы, Zen (F11) скрывает все панели, Ctrl+B — боковую панель."
            )
        )
        lay.addStretch(1)

    # ------------------------------------------------------------------ страница «Старт»
    def _build_start(self) -> None:
        lay = self._page()
        lay.addWidget(self._h("ФОН НОВОЙ ВКЛАДКИ"))
        self.bg_combo = QComboBox()
        for text, value in [
            ("Анимированный пиксельный (звёзды + сетка)", "pixels"),
            ("Сплошной цвет", "solid"),
            ("Градиент", "gradient"),
            ("Своя картинка", "image"),
        ]:
            self.bg_combo.addItem(text, value)
        self.bg_combo.currentIndexChanged.connect(self._bg_type_changed)
        lay.addWidget(self.bg_combo)
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        for row, (key, label) in enumerate(
            [("bg_color", "Сплошной цвет"), ("grad1", "Градиент: начало"), ("grad2", "Градиент: конец")]
        ):
            btn = ColorButton("#000000", label)
            btn.colorChanged.connect(lambda c, k=key: self._sp_color(k, c))
            grid.addWidget(QLabel(label), row, 0)
            grid.addWidget(btn, row, 1)
            self.sp_color_btns[key] = btn
        lay.addLayout(grid)
        irow = QHBoxLayout()
        img_btn = QPushButton("Загрузить картинку…")
        img_btn.clicked.connect(lambda _c=False: self._pick_image())
        self.img_lbl = self._muted("")
        irow.addWidget(img_btn)
        irow.addWidget(self.img_lbl, 1)
        lay.addLayout(irow)

        lay.addWidget(self._h("ВИДЖЕТЫ"))
        for key, label in [
            ("clock", "Часы и дата"),
            ("search", "Строка поиска"),
            ("speed_dial", "Плитки быстрого доступа"),
            ("todo", "Список задач (To-Do)"),
        ]:
            ch = QCheckBox(label)
            ch.toggled.connect(lambda v, k=key: self._sp_widget(k, v))
            lay.addWidget(ch)
            self.sp_checks[key] = ch

        lay.addWidget(self._h("SPEED DIAL"))
        self.dial_list = QListWidget()
        self.dial_list.setFixedHeight(130)
        lay.addWidget(self.dial_list)
        self.dial_title = QLineEdit()
        self.dial_title.setPlaceholderText("Название")
        self.dial_url = QLineEdit()
        self.dial_url.setPlaceholderText("Адрес, например example.com")
        self.dial_url.returnPressed.connect(self._dial_add)
        lay.addWidget(self.dial_title)
        lay.addWidget(self.dial_url)
        drow = QHBoxLayout()
        add = QPushButton("Добавить плитку")
        add.setProperty("primary", True)
        add.clicked.connect(lambda _c=False: self._dial_add())
        rem = QPushButton("Удалить выбранную")
        rem.clicked.connect(lambda _c=False: self._dial_remove())
        drow.addWidget(add)
        drow.addWidget(rem)
        lay.addLayout(drow)
        clear_todo = QPushButton("Очистить выполненные задачи")
        clear_todo.clicked.connect(lambda _c=False: self._todo_clear())
        lay.addWidget(clear_todo)
        lay.addStretch(1)

    def _bg_type_changed(self, _i: int) -> None:
        if self._loading:
            return
        self.config.set("start_page.bg_type", self.bg_combo.currentData())
        self.b.refresh_start_pages()

    def _sp_color(self, key: str, color: str) -> None:
        if self._loading:
            return
        self.config.set(f"start_page.{key}", color)
        self.b.refresh_start_pages()

    def _sp_widget(self, key: str, value: bool) -> None:
        if self._loading:
            return
        self.config.set(f"start_page.widgets.{key}", bool(value))
        self.b.refresh_start_pages()

    def _pick_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите фон", "", "Изображения (*.png *.jpg *.jpeg *.bmp *.webp *.gif)"
        )
        if path:
            ok = self.b.set_start_image(path)
            self.img_lbl.setText("Изображение загружено" if ok else "Не удалось открыть файл")
            self._loading = True
            self.bg_combo.setCurrentIndex(self.bg_combo.findData("image"))
            self._loading = False

    def _dial_add(self) -> None:
        url = self.dial_url.text().strip()
        if not url:
            return
        full = smart_url(url, self.config.get("settings.search_engine", "Google"))
        title = self.dial_title.text().strip() or url
        self.config.data["start_page"]["speed_dial"].append({"title": title, "url": full})
        self.config.schedule_save()
        self.dial_title.clear()
        self.dial_url.clear()
        self._fill_dial()
        self.b.refresh_start_pages()

    def _dial_remove(self) -> None:
        row = self.dial_list.currentRow()
        items = self.config.data["start_page"]["speed_dial"]
        if 0 <= row < len(items):
            del items[row]
            self.config.schedule_save()
            self._fill_dial()
            self.b.refresh_start_pages()

    def _todo_clear(self) -> None:
        sp = self.config.data["start_page"]
        sp["todos"] = [t for t in sp["todos"] if not t.get("done")]
        self.config.schedule_save()
        self.b.refresh_start_pages()

    def _fill_dial(self) -> None:
        self.dial_list.clear()
        for it in self.config.data["start_page"]["speed_dial"]:
            self.dial_list.addItem(f"{it.get('title')} — {it.get('url')}")

    # ------------------------------------------------------------------ страница «CSS»
    def _build_css(self) -> None:
        lay = self._page()
        lay.addWidget(self._h("QSS ИНТЕРФЕЙСА БРАУЗЕРА"))
        lay.addWidget(self._muted("Дописывается к теме после основных стилей. Пример: #TabButton[active=\"true\"] { border-bottom: 3px solid #FFA630; }"))
        self.qss_edit = QPlainTextEdit()
        self.qss_edit.setPlaceholderText("/* Ваш QSS */")
        self.qss_edit.setMinimumHeight(170)
        self.qss_edit.setStyleSheet("QPlainTextEdit { font-family: monospace; }")
        lay.addWidget(self.qss_edit)
        row = QHBoxLayout()
        apply_btn = QPushButton("Применить QSS")
        apply_btn.setProperty("primary", True)
        apply_btn.clicked.connect(lambda _c=False: self._apply_qss())
        reset_btn = QPushButton("Очистить")
        reset_btn.clicked.connect(lambda _c=False: self._reset_qss())
        row.addWidget(apply_btn)
        row.addWidget(reset_btn)
        lay.addLayout(row)
        self.qss_status = self._muted("")
        lay.addWidget(self.qss_status)

        lay.addWidget(self._h("CSS ДЛЯ САЙТОВ"))
        lay.addWidget(self._muted("Инъекция в каждую открытую страницу (кроме внутренних zuno://)."))
        self.site_edit = QPlainTextEdit()
        self.site_edit.setPlaceholderText("/* Например: body { font-family: Georgia !important; } */")
        self.site_edit.setMinimumHeight(150)
        self.site_edit.setStyleSheet("QPlainTextEdit { font-family: monospace; }")
        lay.addWidget(self.site_edit)
        row2 = QHBoxLayout()
        apply2 = QPushButton("Применить CSS к сайтам")
        apply2.setProperty("primary", True)
        apply2.clicked.connect(lambda _c=False: self._apply_site_css())
        reset2 = QPushButton("Очистить")
        reset2.clicked.connect(lambda _c=False: self._reset_site_css())
        row2.addWidget(apply2)
        row2.addWidget(reset2)
        lay.addLayout(row2)
        lay.addStretch(1)

    def _apply_qss(self) -> None:
        text = self.qss_edit.toPlainText()
        if text.count("{") != text.count("}"):
            self.qss_status.setText("⚠ Не совпадает количество { и } — QSS не применён.")
            return
        self.b.set_setting("custom_qss", text)
        self.qss_status.setText("✓ QSS применён")

    def _reset_qss(self) -> None:
        self.qss_edit.clear()
        self.b.set_setting("custom_qss", "")
        self.qss_status.setText("QSS очищен")

    def _apply_site_css(self) -> None:
        self.b.set_setting("site_css", self.site_edit.toPlainText())
        self.b.toast("CSS для сайтов применён")

    def _reset_site_css(self) -> None:
        self.site_edit.clear()
        self.b.set_setting("site_css", "")

    # ------------------------------------------------------------------ страница «Файл»
    def _build_file(self) -> None:
        lay = self._page()
        lay.addWidget(self._h("ОБЩИЕ"))
        self._combo("search_engine", [(n, n) for n in SEARCH_ENGINES], lay, "Поисковик:")
        hrow = QHBoxLayout()
        hrow.addWidget(QLabel("Домашняя:"))
        self.home_edit = QLineEdit()
        self.home_edit.setPlaceholderText("zuno://start или https://…")
        self.home_edit.editingFinished.connect(self._home_changed)
        hrow.addWidget(self.home_edit, 1)
        lay.addLayout(hrow)
        self._check("sound", "Звуковые эффекты интерфейса (8-bit)", lay)
        self._check("adblock", "Блокировщик рекламы и трекеров", lay)
        self._check("restore_session", "Восстанавливать вкладки при запуске", lay)

        lay.addWidget(self._h("ЭКСПОРТ / ИМПОРТ ДИЗАЙНА"))
        lay.addWidget(self._muted("В файл .json сохраняются настройки, тема, стартовая страница (вместе с картинкой), закладки и пространства."))
        row = QHBoxLayout()
        exp = QPushButton("Экспорт…")
        exp.setProperty("primary", True)
        exp.clicked.connect(lambda _c=False: self.b.export_design())
        imp = QPushButton("Импорт…")
        imp.clicked.connect(lambda _c=False: self.b.import_design())
        row.addWidget(exp)
        row.addWidget(imp)
        lay.addLayout(row)
        reset = QPushButton("Сбросить тему на Zuno Ember")
        reset.setProperty("danger", True)
        reset.clicked.connect(lambda _c=False: self.theme.apply_preset("Zuno Ember"))
        lay.addWidget(reset)
        lay.addWidget(self._muted(f"Файл конфигурации:\n{CONFIG_PATH}"))
        lay.addStretch(1)

    def _home_changed(self) -> None:
        if self._loading:
            return
        text = self.home_edit.text().strip() or "zuno://start"
        self.b.set_setting("home_url", smart_url(text, self.config.get("settings.search_engine", "Google")))

    # ------------------------------------------------------------------ синхронизация с конфигом
    def refresh(self) -> None:
        self._loading = True
        try:
            t = self.theme.theme
            colors = self.theme.base_colors()
            for key, btn in self.color_btns.items():
                btn.setColor(colors.get(key, "#000000"))
            preset = str(t.get("preset", ""))
            self.preset_list.clearSelection()
            for i in range(self.preset_list.count()):
                if self.preset_list.item(i).text() == preset:  # type: ignore[union-attr]
                    self.preset_list.setCurrentRow(i)
            self.preset_lbl.setText(f"Активная тема: {preset}")
            pixel = self.theme.is_pixel()
            self.shape_seg.set_index(0 if pixel else 1)
            self.shape_hint.setText(
                "Острые углы 0 px, пиксельные рамки 2 px, моноширинный шрифт."
                if pixel
                else "Плавный шрифт без засечек, радиус настраивается ползунком."
            )
            self.radius_slider.setEnabled(not pixel)
            self.radius_slider.setValue(int(t.get("radius", 8)) if not pixel else 0)
            self.radius_lbl.setText(f"{self.radius_slider.value()} px")

            s = self.config.data["settings"]
            for key, cb in self.combos.items():
                idx = cb.findData(s.get(key))
                if idx >= 0:
                    cb.setCurrentIndex(idx)
            for key, ch in self.checks.items():
                ch.setChecked(bool(s.get(key)))
            self.home_edit.setText(str(s.get("home_url", "")))
            if not self.qss_edit.hasFocus():
                self.qss_edit.setPlainText(str(s.get("custom_qss", "")))
            if not self.site_edit.hasFocus():
                self.site_edit.setPlainText(str(s.get("site_css", "")))

            sp = self.config.data["start_page"]
            self.bg_combo.setCurrentIndex(max(0, self.bg_combo.findData(sp.get("bg_type"))))
            for key, btn in self.sp_color_btns.items():
                btn.setColor(str(sp.get(key, "#000000")))
            for key, ch in self.sp_checks.items():
                ch.setChecked(bool(sp.get("widgets", {}).get(key, True)))
            self.img_lbl.setText("Изображение загружено" if sp.get("has_image") else "Картинка не выбрана")
            self._fill_dial()
        finally:
            self._loading = False
