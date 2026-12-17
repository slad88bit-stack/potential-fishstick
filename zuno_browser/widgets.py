"""Zuno Browser — собственные виджеты: заголовок окна, вкладки, адресная строка, боковая панель, диалоги."""
from __future__ import annotations

import ast
import operator
import os
import time
from typing import Any, Callable, Optional

from PyQt6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QContextMenuEvent, QDesktopServices, QIcon, QKeyEvent, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from utils import human_size

QWIDGETSIZE_MAX = 16777215


def repolish(w: QWidget) -> None:
    """Принудительно пересчитывает QSS-стиль после смены dynamic-property."""
    st = w.style()
    if st is not None:
        st.unpolish(w)
        st.polish(w)
    w.update()


# ----------------------------------------------------------------------------------------------
# Базовые мелкие виджеты
# ----------------------------------------------------------------------------------------------
class ElidedLabel(QLabel):
    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self._refresh()

    def setFullText(self, text: str) -> None:
        self._full = text
        self._refresh()

    def fullText(self) -> str:
        return self._full

    def _refresh(self) -> None:
        elided = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(8, self.width()))
        super().setText(elided)

    def resizeEvent(self, a0: Any) -> None:
        super().resizeEvent(a0)
        self._refresh()


class ClickableFrame(QFrame):
    clicked = pyqtSignal()

    def mousePressEvent(self, a0: Any) -> None:
        if a0 is not None and a0.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(a0)


class HostFrame(QFrame):
    resized = pyqtSignal()

    def resizeEvent(self, a0: Any) -> None:
        super().resizeEvent(a0)
        self.resized.emit()


class ColorButton(QPushButton):
    """Кнопка-образец цвета: открывает QColorDialog с живым предпросмотром."""

    colorChanged = pyqtSignal(str)

    def __init__(self, color: str = "#000000", title: str = "Выберите цвет", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._color = color
        self._title = title
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self._pick)
        self._paint()

    def color(self) -> str:
        return self._color

    def setColor(self, color: str) -> None:
        self._color = QColor(color).name().upper() if QColor(color).isValid() else self._color
        self._paint()

    def _paint(self) -> None:
        c = QColor(self._color)
        fg = "#101010" if c.lightnessF() > 0.55 else "#F5F5F5"
        self.setText(self._color.upper())
        self.setStyleSheet(f"QPushButton {{ background: {self._color}; color: {fg}; }}")

    def _pick(self, _checked: bool = False) -> None:
        original = self._color
        dlg = QColorDialog(QColor(original), self)
        dlg.setWindowTitle(self._title)
        dlg.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)

        def live(col: QColor) -> None:
            if col.isValid():
                self.setColor(col.name())
                self.colorChanged.emit(self._color)

        dlg.currentColorChanged.connect(live)
        if dlg.exec():
            live(dlg.currentColor())
        else:
            self.setColor(original)
            self.colorChanged.emit(self._color)


class SegmentedBar(QFrame):
    """Горизонтальный переключатель из нескольких взаимоисключающих кнопок."""

    changed = pyqtSignal(int)

    def __init__(self, labels: list[str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: list[QPushButton] = []
        for i, text in enumerate(labels):
            b = QPushButton(text)
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, idx=i: self.changed.emit(idx))
            self.group.addButton(b, i)
            lay.addWidget(b)
            self.buttons.append(b)
        if self.buttons:
            self.buttons[0].setChecked(True)

    def set_index(self, idx: int) -> None:
        if 0 <= idx < len(self.buttons):
            self.buttons[idx].setChecked(True)

    def index(self) -> int:
        return max(0, self.group.checkedId())


class Toast(QLabel):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def popup(self, text: str, ms: int = 2600) -> None:
        self.setText(text)
        self.adjustSize()
        p = self.parentWidget()
        if p is not None:
            self.move(max(0, (p.width() - self.width()) // 2), max(0, p.height() - self.height() - 56))
        self.show()
        self.raise_()
        self._timer.start(ms)


# ----------------------------------------------------------------------------------------------
# Кастомный заголовок окна
# ----------------------------------------------------------------------------------------------
class TitleBar(QFrame):
    doubleClicked = pyqtSignal()

    def mousePressEvent(self, a0: Any) -> None:
        if a0 is not None and a0.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None:
                handle.startSystemMove()
                a0.accept()
                return
        super().mousePressEvent(a0)

    def mouseDoubleClickEvent(self, a0: Any) -> None:
        if a0 is not None and a0.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
        super().mouseDoubleClickEvent(a0)


# ----------------------------------------------------------------------------------------------
# Вкладки
# ----------------------------------------------------------------------------------------------
class TabButton(QFrame):
    clicked = pyqtSignal(str)
    closeRequested = pyqtSignal(str)
    muteRequested = pyqtSignal(str)
    contextRequested = pyqtSignal(str, QPoint)

    def __init__(self, tab_id: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.tab_id = tab_id
        self.setObjectName("TabButton")
        self._pinned = False
        self._horizontal = True
        self._full_title = "Новая вкладка"
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 4, 0)
        lay.setSpacing(6)
        self.icon_lbl = QLabel("✦")
        self.icon_lbl.setFixedSize(18, 18)
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.title = ElidedLabel(self._full_title)
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.audio = QToolButton()
        self.audio.setObjectName("TabTool")
        self.audio.setText("♪")
        self.audio.setCursor(Qt.CursorShape.PointingHandCursor)
        self.audio.clicked.connect(lambda _c=False: self.muteRequested.emit(self.tab_id))
        self.audio.hide()
        self.close_btn = QToolButton()
        self.close_btn.setObjectName("TabTool")
        self.close_btn.setText("✕")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(lambda _c=False: self.closeRequested.emit(self.tab_id))
        lay.addWidget(self.icon_lbl)
        lay.addWidget(self.title, 1)
        lay.addWidget(self.audio)
        lay.addWidget(self.close_btn)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._apply_width()

    # ---- состояние ----
    def set_title(self, text: str) -> None:
        self._full_title = text
        self.title.setFullText(text)
        self.setToolTip(text)

    def set_icon(self, icon: Optional[QIcon]) -> None:
        if icon is not None and not icon.isNull():
            self.icon_lbl.setText("")
            self.icon_lbl.setPixmap(icon.pixmap(16, 16))
        else:
            self.icon_lbl.setPixmap(QPixmap())
            self.icon_lbl.setText("✦")

    def set_loading(self, loading: bool) -> None:
        if loading:
            self.icon_lbl.setPixmap(QPixmap())
            self.icon_lbl.setText("…")

    def set_active(self, active: bool) -> None:
        self.setProperty("active", active)
        repolish(self)

    def set_private(self, private: bool) -> None:
        self.setProperty("private", private)
        repolish(self)

    def set_sleeping(self, sleeping: bool) -> None:
        self.setProperty("sleeping", sleeping)
        repolish(self)

    def set_pinned(self, pinned: bool) -> None:
        self._pinned = pinned
        self.title.setVisible(not pinned)
        self.close_btn.setVisible(not pinned)
        self._apply_width()

    def set_audio(self, audible: bool, muted: bool) -> None:
        self.audio.setVisible(audible or muted)
        self.audio.setText("✖♪" if muted else "♪")
        self.audio.setToolTip("Включить звук вкладки" if muted else "Выключить звук вкладки")

    def set_horizontal(self, horizontal: bool) -> None:
        self._horizontal = horizontal
        self._apply_width()

    def set_height(self, h: int) -> None:
        self.setFixedHeight(h)

    def _apply_width(self) -> None:
        if self._pinned:
            self.setMinimumWidth(40)
            self.setMaximumWidth(44 if self._horizontal else 56)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        else:
            self.setMinimumWidth(52 if self._horizontal else 0)
            self.setMaximumWidth(230 if self._horizontal else QWIDGETSIZE_MAX)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    # ---- события ----
    def mousePressEvent(self, a0: Any) -> None:
        if a0 is None:
            return
        if a0.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.tab_id)
        elif a0.button() == Qt.MouseButton.MiddleButton:
            self.closeRequested.emit(self.tab_id)
        super().mousePressEvent(a0)

    def contextMenuEvent(self, a0: Optional[QContextMenuEvent]) -> None:
        if a0 is not None:
            self.contextRequested.emit(self.tab_id, a0.globalPos())


class TabStrip(QFrame):
    """Полоса вкладок. Умеет быть горизонтальной (сверху/снизу) и вертикальной (слева)."""

    newTabRequested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("TabStrip")
        self._horizontal = True
        self._tab_h = 32
        self.outer = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.outer.setContentsMargins(6, 4, 6, 0)
        self.outer.setSpacing(4)
        self.scroller = QScrollArea()
        self.scroller.setWidgetResizable(True)
        self.scroller.setFrameShape(QFrame.Shape.NoFrame)
        self.inner = QWidget()
        self.inner_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.inner)
        self.inner_layout.setContentsMargins(0, 0, 0, 0)
        self.inner_layout.setSpacing(4)
        self.scroller.setWidget(self.inner)
        self.new_btn = QToolButton()
        self.new_btn.setObjectName("NewTabBtn")
        self.new_btn.setText("+")
        self.new_btn.setToolTip("Новая вкладка (Ctrl+T)")
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.clicked.connect(lambda _c=False: self.newTabRequested.emit())
        self.outer.addWidget(self.scroller, 1)
        self.outer.addWidget(self.new_btn)
        self.buttons: list[TabButton] = []
        self.set_orientation(True)

    def set_orientation(self, horizontal: bool) -> None:
        self._horizontal = horizontal
        d = QBoxLayout.Direction.LeftToRight if horizontal else QBoxLayout.Direction.TopToBottom
        self.outer.setDirection(d)
        self.inner_layout.setDirection(d)
        if horizontal:
            self.outer.setContentsMargins(6, 4, 6, 0)
            self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroller.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setMinimumWidth(0)
            self.setMaximumWidth(QWIDGETSIZE_MAX)
            self.new_btn.setText("+")
            self.new_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        else:
            self.outer.setContentsMargins(6, 6, 6, 6)
            self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroller.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.setFixedWidth(228)
            self.new_btn.setText("+  Новая вкладка")
            self.new_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.set_tab_height(self._tab_h)
        for b in self.buttons:
            b.set_horizontal(horizontal)

    def set_tab_height(self, h: int) -> None:
        self._tab_h = h
        if self._horizontal:
            self.setFixedHeight(h + 8)
        else:
            self.setMinimumHeight(0)
            self.setMaximumHeight(QWIDGETSIZE_MAX)
        self.new_btn.setFixedHeight(h)
        if self._horizontal:
            self.new_btn.setFixedWidth(h + 4)
        else:
            self.new_btn.setMinimumWidth(0)
            self.new_btn.setMaximumWidth(QWIDGETSIZE_MAX)
        for b in self.buttons:
            b.set_height(h)

    def set_buttons(self, ordered: list[TabButton], all_buttons: list[TabButton]) -> None:
        """Показывает только ordered (в указанном порядке), остальные скрывает."""
        while self.inner_layout.count():
            self.inner_layout.takeAt(0)
        self.buttons = all_buttons
        visible = set(id(b) for b in ordered)
        for b in all_buttons:
            if id(b) not in visible:
                b.hide()
        for b in ordered:
            if b.parentWidget() is not self.inner:
                b.setParent(self.inner)
            b.set_horizontal(self._horizontal)
            b.set_height(self._tab_h)
            self.inner_layout.addWidget(b, 1 if self._horizontal else 0)
            b.show()
        self.inner_layout.addStretch(0 if self._horizontal else 1)


# ----------------------------------------------------------------------------------------------
# Адресная строка, поиск, закладки
# ----------------------------------------------------------------------------------------------
class AddressBar(QLineEdit):
    focusChanged = pyqtSignal(bool)

    def focusInEvent(self, a0: Any) -> None:
        super().focusInEvent(a0)
        self.focusChanged.emit(True)
        QTimer.singleShot(0, self.selectAll)

    def focusOutEvent(self, a0: Any) -> None:
        super().focusOutEvent(a0)
        self.focusChanged.emit(False)

    def mousePressEvent(self, a0: Any) -> None:
        had_focus = self.hasFocus()
        super().mousePressEvent(a0)
        if not had_focus:
            self.selectAll()


class FindBar(QFrame):
    findRequested = pyqtSignal(str, bool, bool)  # текст, назад?, учитывать регистр?
    closed = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("FindBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(6)
        lay.addWidget(QLabel("Найти:"))
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Поиск по странице…")
        self.edit.textChanged.connect(lambda t: self.findRequested.emit(t, False, self.case.isChecked()))
        self.edit.returnPressed.connect(lambda: self.findRequested.emit(self.edit.text(), False, self.case.isChecked()))
        lay.addWidget(self.edit, 1)
        self.prev_btn = QToolButton()
        self.prev_btn.setText("▲")
        self.prev_btn.clicked.connect(lambda _c=False: self.findRequested.emit(self.edit.text(), True, self.case.isChecked()))
        self.next_btn = QToolButton()
        self.next_btn.setText("▼")
        self.next_btn.clicked.connect(lambda _c=False: self.findRequested.emit(self.edit.text(), False, self.case.isChecked()))
        self.case = QCheckBox("Aa")
        self.case.setToolTip("Учитывать регистр")
        self.case.toggled.connect(lambda _v: self.findRequested.emit(self.edit.text(), False, self.case.isChecked()))
        self.result = QLabel("")
        self.result.setObjectName("Muted")
        close = QToolButton()
        close.setText("✕")
        close.clicked.connect(lambda _c=False: self.close_bar())
        for w in (self.prev_btn, self.next_btn, self.case, self.result, close):
            lay.addWidget(w)
        self.hide()

    def open_bar(self) -> None:
        self.show()
        self.edit.setFocus()
        self.edit.selectAll()

    def close_bar(self) -> None:
        self.hide()
        self.findRequested.emit("", False, False)
        self.closed.emit()

    def set_result(self, active: int, total: int) -> None:
        if not self.edit.text():
            self.result.setText("")
        elif total == 0:
            self.result.setText("Не найдено")
        else:
            self.result.setText(f"{active}/{total}")

    def keyPressEvent(self, a0: Optional[QKeyEvent]) -> None:
        if a0 is not None and a0.key() == Qt.Key.Key_Escape:
            self.close_bar()
            return
        super().keyPressEvent(a0)


class BookmarksBar(QFrame):
    openRequested = pyqtSignal(str)
    removeRequested = pyqtSignal(int)
    manageRequested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("BookmarksBar")
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(8, 2, 8, 2)
        self.lay.setSpacing(4)

    def set_bookmarks(self, items: list[dict[str, Any]]) -> None:
        while self.lay.count():
            it = self.lay.takeAt(0)
            if it is not None and it.widget() is not None:
                it.widget().deleteLater()  # type: ignore[union-attr]
        if not items:
            hint = QLabel("Нет закладок — нажмите ☆ в адресной строке (Ctrl+D)")
            hint.setObjectName("Muted")
            self.lay.addWidget(hint)
        for i, b in enumerate(items):
            title = str(b.get("title") or b.get("url", ""))
            btn = QToolButton()
            btn.setText(title if len(title) <= 24 else title[:23] + "…")
            btn.setToolTip(str(b.get("url", "")))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            btn.clicked.connect(lambda _c=False, u=str(b.get("url", "")): self.openRequested.emit(u))
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(lambda pos, idx=i, w=btn: self._menu(idx, w, pos))
            self.lay.addWidget(btn)
        self.lay.addStretch(1)

    def _menu(self, idx: int, widget: QWidget, pos: QPoint) -> None:
        m = QMenu(self)
        a_del = m.addAction("Удалить закладку")
        a_man = m.addAction("Менеджер закладок…")
        chosen = m.exec(widget.mapToGlobal(pos))
        if chosen is a_del:
            self.removeRequested.emit(idx)
        elif chosen is a_man:
            self.manageRequested.emit()


# ----------------------------------------------------------------------------------------------
# Боковая панель: заметки, калькулятор, таймер, закладки
# ----------------------------------------------------------------------------------------------
_OPS: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
}


def safe_eval(expr: str) -> float:
    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 200:
                raise ValueError("степень слишком велика")
            return float(_OPS[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            val = ev(node.operand)
            return -val if isinstance(node.op, ast.USub) else val
        raise ValueError("недопустимое выражение")

    return ev(ast.parse(expr, mode="eval"))


class CalculatorPanel(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.display = QLineEdit()
        self.display.setObjectName("CalcDisplay")
        self.display.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.display.setPlaceholderText("0")
        self.display.returnPressed.connect(self.equals)
        lay.addWidget(self.display)
        grid = QGridLayout()
        grid.setSpacing(4)
        rows = [
            ["C", "⌫", "%", "÷"],
            ["7", "8", "9", "×"],
            ["4", "5", "6", "−"],
            ["1", "2", "3", "+"],
            ["0", ".", "(", ")"],
        ]
        for r, row in enumerate(rows):
            for c, label in enumerate(row):
                b = QPushButton(label)
                b.setObjectName("CalcOp" if label in "÷×−+%" or label in ("C", "⌫") else "CalcBtn")
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _c=False, t=label: self.press(t))
                grid.addWidget(b, r, c)
        eq = QPushButton("=")
        eq.setProperty("primary", True)
        eq.clicked.connect(lambda _c=False: self.equals())
        grid.addWidget(eq, 5, 0, 1, 4)
        lay.addLayout(grid)
        self.hint = QLabel("Поддерживаются + − × ÷ ^ % и скобки")
        self.hint.setObjectName("Muted")
        lay.addWidget(self.hint)
        lay.addStretch(1)

    def press(self, t: str) -> None:
        if t == "C":
            self.display.clear()
        elif t == "⌫":
            self.display.setText(self.display.text()[:-1])
        else:
            self.display.setText(self.display.text() + t)
        self.display.setFocus()

    def equals(self) -> None:
        expr = (
            self.display.text()
            .replace("×", "*")
            .replace("÷", "/")
            .replace("−", "-")
            .replace(",", ".")
            .replace("^", "**")
        )
        if not expr.strip():
            return
        try:
            val = safe_eval(expr)
            text = f"{val:.10g}"
            self.display.setText(text)
            self.hint.setText("= " + text)
        except ZeroDivisionError:
            self.hint.setText("Деление на ноль")
        except Exception:
            self.hint.setText("Ошибка в выражении")


class MiniTimerPanel(QWidget):
    finished = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.remaining = 5 * 60
        self.running = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel("05:00")
        self.label.setObjectName("PomoTime")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.label)
        row = QHBoxLayout()
        row.addWidget(QLabel("Минут:"))
        self.spin = QSpinBox()
        self.spin.setRange(1, 180)
        self.spin.setValue(5)
        self.spin.valueChanged.connect(self._spin_changed)
        row.addWidget(self.spin, 1)
        lay.addLayout(row)
        btns = QHBoxLayout()
        self.start_btn = QPushButton("Старт")
        self.start_btn.setProperty("primary", True)
        self.start_btn.clicked.connect(lambda _c=False: self.toggle())
        reset = QPushButton("Сброс")
        reset.clicked.connect(lambda _c=False: self.reset())
        btns.addWidget(self.start_btn)
        btns.addWidget(reset)
        lay.addLayout(btns)
        lay.addStretch(1)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)

    def _spin_changed(self, v: int) -> None:
        if not self.running:
            self.remaining = v * 60
            self._show()

    def _show(self) -> None:
        self.label.setText(f"{self.remaining // 60:02d}:{self.remaining % 60:02d}")

    def toggle(self) -> None:
        if self.running:
            self.timer.stop()
            self.running = False
            self.start_btn.setText("Продолжить")
        else:
            if self.remaining <= 0:
                self.remaining = self.spin.value() * 60
            self.timer.start()
            self.running = True
            self.start_btn.setText("Пауза")

    def reset(self) -> None:
        self.timer.stop()
        self.running = False
        self.remaining = self.spin.value() * 60
        self.start_btn.setText("Старт")
        self._show()

    def _tick(self) -> None:
        self.remaining -= 1
        self._show()
        if self.remaining <= 0:
            self.timer.stop()
            self.running = False
            self.start_btn.setText("Старт")
            self.label.setText("00:00")
            self.finished.emit()


class NotesPanel(QWidget):
    def __init__(self, config: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.config = config
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("Быстрые заметки… (сохраняются автоматически)")
        self.edit.setPlainText(str(config.get("notes", "")))
        self.edit.textChanged.connect(self._changed)
        self.status = QLabel("Сохранено ✓")
        self.status.setObjectName("Muted")
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.status)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self._save)

    def _changed(self) -> None:
        self.status.setText("Сохранение…")
        self._timer.start()

    def _save(self) -> None:
        self.config.set("notes", self.edit.toPlainText())
        self.status.setText("Сохранено ✓")

    def flush(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
            self._save()


class BookmarkListPanel(QWidget):
    openRequested = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.itemActivated.connect(self._open)
        self.list.itemClicked.connect(self._open)
        lay.addWidget(self.list)

    def refresh(self, items: list[dict[str, Any]]) -> None:
        self.list.clear()
        for b in items:
            it = QListWidgetItem(str(b.get("title") or b.get("url", "")))
            it.setToolTip(str(b.get("url", "")))
            it.setData(Qt.ItemDataRole.UserRole, str(b.get("url", "")))
            self.list.addItem(it)

    def _open(self, item: QListWidgetItem) -> None:
        url = item.data(Qt.ItemDataRole.UserRole)
        if url:
            self.openRequested.emit(str(url))


class SideBar(QFrame):
    """Сворачиваемая боковая панель: заметки / калькулятор / таймер / закладки."""

    collapsedChanged = pyqtSignal(bool)
    timerFinished = pyqtSignal()
    openRequested = pyqtSignal(str)

    PAGES = [("✎", "Заметки"), ("▦", "Калькулятор"), ("◷", "Мини-таймер"), ("★", "Закладки")]

    def __init__(self, config: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.config = config
        self.setObjectName("SideBar")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.body = QFrame()
        self.body.setObjectName("SideBody")
        self.body.setFixedWidth(268)
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(10, 10, 10, 10)
        self.heading = QLabel("")
        self.heading.setObjectName("Heading")
        bl.addWidget(self.heading)
        self.stack = QStackedWidget()
        self.notes = NotesPanel(config)
        self.calc = CalculatorPanel()
        self.mini_timer = MiniTimerPanel()
        self.mini_timer.finished.connect(self.timerFinished)
        self.bookmarks = BookmarkListPanel()
        self.bookmarks.openRequested.connect(self.openRequested)
        for w in (self.notes, self.calc, self.mini_timer, self.bookmarks):
            self.stack.addWidget(w)
        bl.addWidget(self.stack, 1)

        self.rail = QFrame()
        self.rail.setObjectName("SideRail")
        rl = QVBoxLayout(self.rail)
        rl.setContentsMargins(4, 6, 4, 6)
        rl.setSpacing(4)
        self.toggle_btn = QToolButton()
        self.toggle_btn.setText("»")
        self.toggle_btn.setToolTip("Свернуть / развернуть панель (Ctrl+B)")
        self.toggle_btn.clicked.connect(lambda _c=False: self.set_collapsed(not self.collapsed))
        rl.addWidget(self.toggle_btn)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.page_btns: list[QToolButton] = []
        for i, (glyph, name) in enumerate(self.PAGES):
            b = QToolButton()
            b.setText(glyph)
            b.setToolTip(name)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, idx=i: self.select_page(idx, expand=True))
            self.group.addButton(b, i)
            self.page_btns.append(b)
            rl.addWidget(b)
        rl.addStretch(1)
        outer.addWidget(self.body)
        outer.addWidget(self.rail)

        self.collapsed = bool(config.get("settings.sidebar_collapsed", False))
        self.select_page(int(config.get("settings.sidebar_page", 0)), expand=False)
        self.set_collapsed(self.collapsed, save=False)

    def select_page(self, idx: int, expand: bool = False) -> None:
        idx = max(0, min(len(self.PAGES) - 1, idx))
        self.stack.setCurrentIndex(idx)
        self.page_btns[idx].setChecked(True)
        self.heading.setText(self.PAGES[idx][1].upper())
        self.config.set("settings.sidebar_page", idx)
        if expand and self.collapsed:
            self.set_collapsed(False)

    def set_collapsed(self, collapsed: bool, save: bool = True) -> None:
        self.collapsed = collapsed
        self.body.setVisible(not collapsed)
        self.toggle_btn.setText("«" if collapsed else "»")
        if save:
            self.config.set("settings.sidebar_collapsed", collapsed)
        self.collapsedChanged.emit(collapsed)


# ----------------------------------------------------------------------------------------------
# Загрузки
# ----------------------------------------------------------------------------------------------
class DownloadItem(QObject):
    changed = pyqtSignal()

    def __init__(self, request: Any, name: str, directory: str) -> None:
        super().__init__()
        self.request = request
        self.name = name
        self.directory = directory
        self.received = 0
        self.total = 0
        self.state = "progress"  # progress | done | cancelled | failed
        request.receivedBytesChanged.connect(self._progress)
        request.totalBytesChanged.connect(self._progress)
        request.stateChanged.connect(self._state)

    @property
    def path(self) -> str:
        return os.path.join(self.directory, self.name)

    def _progress(self) -> None:
        try:
            self.received = int(self.request.receivedBytes())
            self.total = int(self.request.totalBytes())
        except RuntimeError:
            return
        self.changed.emit()

    def _state(self, state: Any) -> None:
        from PyQt6.QtWebEngineCore import QWebEngineDownloadRequest as R

        S = R.DownloadState
        if state == S.DownloadCompleted:
            self.state = "done"
        elif state == S.DownloadCancelled:
            self.state = "cancelled"
        elif state == S.DownloadInterrupted:
            self.state = "failed"
        else:
            self.state = "progress"
        self.changed.emit()
        if self.state != "progress":
            self.finished_hook()

    def finished_hook(self) -> None:  # переопределяется менеджером
        pass

    def cancel(self) -> None:
        try:
            self.request.cancel()
        except RuntimeError:
            self.state = "cancelled"
            self.changed.emit()


class DownloadManager(QObject):
    itemAdded = pyqtSignal(object)
    itemFinished = pyqtSignal(object)

    def __init__(self, directory: str) -> None:
        super().__init__()
        self.directory = directory
        self.items: list[DownloadItem] = []

    def unique_name(self, name: str) -> str:
        base, ext = os.path.splitext(name or "download")
        candidate = base + ext
        n = 1
        taken = {i.path for i in self.items if i.state == "progress"}
        while os.path.exists(os.path.join(self.directory, candidate)) or os.path.join(self.directory, candidate) in taken:
            candidate = f"{base} ({n}){ext}"
            n += 1
        return candidate

    def handle(self, request: Any) -> DownloadItem:
        os.makedirs(self.directory, exist_ok=True)
        name = self.unique_name(str(request.downloadFileName()))
        request.setDownloadDirectory(self.directory)
        request.setDownloadFileName(name)
        item = DownloadItem(request, name, self.directory)
        item.finished_hook = lambda it=item: self.itemFinished.emit(it)  # type: ignore[method-assign]
        self.items.append(item)
        request.accept()
        self.itemAdded.emit(item)
        return item

    def active_count(self) -> int:
        return sum(1 for i in self.items if i.state == "progress")


class DownloadRow(QFrame):
    def __init__(self, item: DownloadItem, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.item = item
        self.setObjectName("DownloadRow")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        self.name = ElidedLabel(item.name)
        self.name.setMinimumHeight(20)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(True)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        btns = QHBoxLayout()
        self.open_btn = QPushButton("Открыть")
        self.folder_btn = QPushButton("В папке")
        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setProperty("danger", True)
        self.open_btn.clicked.connect(lambda _c=False: QDesktopServices.openUrl(QUrl.fromLocalFile(item.path)))
        self.folder_btn.clicked.connect(lambda _c=False: QDesktopServices.openUrl(QUrl.fromLocalFile(item.directory)))
        self.cancel_btn.clicked.connect(lambda _c=False: item.cancel())
        for b in (self.open_btn, self.folder_btn, self.cancel_btn):
            btns.addWidget(b)
        btns.addStretch(1)
        lay.addWidget(self.name)
        lay.addWidget(self.bar)
        lay.addWidget(self.status)
        lay.addLayout(btns)
        item.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        it = self.item
        if it.total > 0:
            self.bar.setRange(0, 100)
            self.bar.setValue(int(it.received * 100 / it.total))
        else:
            self.bar.setRange(0, 0) if it.state == "progress" else self.bar.setRange(0, 100)
        texts = {
            "progress": f"{human_size(it.received)} / {human_size(it.total) if it.total > 0 else '?'}",
            "done": f"Готово · {human_size(it.received)}",
            "cancelled": "Отменено",
            "failed": "Ошибка загрузки",
        }
        self.status.setText(texts.get(it.state, ""))
        done = it.state == "done"
        self.open_btn.setEnabled(done)
        self.cancel_btn.setVisible(it.state == "progress")
        if done:
            self.bar.setRange(0, 100)
            self.bar.setValue(100)


class DownloadsDialog(QDialog):
    def __init__(self, manager: DownloadManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Загрузки — Zuno")
        self.resize(560, 520)
        lay = QVBoxLayout(self)
        head = QLabel("ЗАГРУЗКИ")
        head.setObjectName("Heading")
        lay.addWidget(head)
        self.folder_lbl = QLabel(f"Папка: {manager.directory}")
        self.folder_lbl.setObjectName("Muted")
        lay.addWidget(self.folder_lbl)
        self.scroller = QScrollArea()
        self.scroller.setWidgetResizable(True)
        self.container = QWidget()
        self.rows = QVBoxLayout(self.container)
        self.rows.setSpacing(8)
        self.rows.addStretch(1)
        self.scroller.setWidget(self.container)
        lay.addWidget(self.scroller, 1)
        self.empty = QLabel("Загрузок пока нет")
        self.empty.setObjectName("Muted")
        lay.addWidget(self.empty)
        foot = QHBoxLayout()
        open_folder = QPushButton("Открыть папку загрузок")
        open_folder.clicked.connect(lambda _c=False: QDesktopServices.openUrl(QUrl.fromLocalFile(manager.directory)))
        close = QPushButton("Закрыть")
        close.clicked.connect(self.close)
        foot.addWidget(open_folder)
        foot.addStretch(1)
        foot.addWidget(close)
        lay.addLayout(foot)
        for it in manager.items:
            self._add_row(it)
        manager.itemAdded.connect(self._add_row)

    def _add_row(self, item: DownloadItem) -> None:
        self.rows.insertWidget(0, DownloadRow(item))
        self.empty.setVisible(False)


# ----------------------------------------------------------------------------------------------
# Диалоги: история, закладки, рабочие пространства
# ----------------------------------------------------------------------------------------------
class HistoryDialog(QDialog):
    def __init__(self, config: Any, open_cb: Callable[[str], Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.config = config
        self.open_cb = open_cb
        self.setWindowTitle("История — Zuno")
        self.resize(640, 520)
        lay = QVBoxLayout(self)
        head = QLabel("ИСТОРИЯ ПОСЕЩЕНИЙ")
        head.setObjectName("Heading")
        lay.addWidget(head)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по названию или адресу…")
        self.search.textChanged.connect(self.populate)
        lay.addWidget(self.search)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.itemActivated.connect(self._open)
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        b_open = QPushButton("Открыть")
        b_open.setProperty("primary", True)
        b_open.clicked.connect(lambda _c=False: self._open(self.list.currentItem()))
        b_del = QPushButton("Удалить выбранное")
        b_del.clicked.connect(lambda _c=False: self.delete_selected())
        b_clear = QPushButton("Очистить всё")
        b_clear.setProperty("danger", True)
        b_clear.clicked.connect(lambda _c=False: self.clear_all())
        row.addWidget(b_open)
        row.addWidget(b_del)
        row.addWidget(b_clear)
        row.addStretch(1)
        lay.addLayout(row)
        self.populate()

    def populate(self) -> None:
        q = self.search.text().strip().lower()
        self.list.clear()
        count = 0
        for entry in reversed(self.config.data["history"]):
            title = str(entry.get("title", ""))
            url = str(entry.get("url", ""))
            if q and q not in title.lower() and q not in url.lower():
                continue
            stamp = time.strftime("%d.%m %H:%M", time.localtime(float(entry.get("time", 0))))
            it = QListWidgetItem(f"{stamp}   {title or url}\n{url}")
            it.setData(Qt.ItemDataRole.UserRole, (url, float(entry.get("time", 0))))
            self.list.addItem(it)
            count += 1
            if count >= 500:
                break

    def _open(self, item: Optional[QListWidgetItem]) -> None:
        if item is None:
            return
        url, _t = item.data(Qt.ItemDataRole.UserRole)
        self.open_cb(url)

    def delete_selected(self) -> None:
        keys = {tuple(i.data(Qt.ItemDataRole.UserRole)) for i in self.list.selectedItems()}
        if not keys:
            return
        self.config.data["history"] = [
            h for h in self.config.data["history"] if (str(h.get("url", "")), float(h.get("time", 0))) not in keys
        ]
        self.config.schedule_save()
        self.populate()

    def clear_all(self) -> None:
        if QMessageBox.question(self, "Zuno", "Очистить всю историю?") == QMessageBox.StandardButton.Yes:
            self.config.data["history"] = []
            self.config.schedule_save()
            self.populate()


class BookmarksDialog(QDialog):
    changed = pyqtSignal()

    def __init__(
        self,
        config: Any,
        open_cb: Callable[[str], Any],
        current_cb: Callable[[], tuple[str, str]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.open_cb = open_cb
        self.current_cb = current_cb
        self.setWindowTitle("Закладки — Zuno")
        self.resize(620, 500)
        lay = QVBoxLayout(self)
        head = QLabel("МЕНЕДЖЕР ЗАКЛАДОК")
        head.setObjectName("Heading")
        lay.addWidget(head)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._select)
        self.list.itemActivated.connect(lambda it: self.open_cb(str(it.data(Qt.ItemDataRole.UserRole))))
        lay.addWidget(self.list, 1)
        form = QGridLayout()
        self.title_edit = QLineEdit()
        self.url_edit = QLineEdit()
        form.addWidget(QLabel("Название:"), 0, 0)
        form.addWidget(self.title_edit, 0, 1)
        form.addWidget(QLabel("Адрес:"), 1, 0)
        form.addWidget(self.url_edit, 1, 1)
        lay.addLayout(form)
        row = QHBoxLayout()
        b_add = QPushButton("Добавить текущую")
        b_add.clicked.connect(lambda _c=False: self.add_current())
        b_save = QPushButton("Сохранить изменения")
        b_save.setProperty("primary", True)
        b_save.clicked.connect(lambda _c=False: self.save_edit())
        b_open = QPushButton("Открыть")
        b_open.clicked.connect(lambda _c=False: self.open_selected())
        b_del = QPushButton("Удалить")
        b_del.setProperty("danger", True)
        b_del.clicked.connect(lambda _c=False: self.delete_selected())
        for b in (b_add, b_save, b_open, b_del):
            row.addWidget(b)
        lay.addLayout(row)
        self.populate()

    def populate(self, select: int = -1) -> None:
        self.list.clear()
        for b in self.config.data["bookmarks"]:
            it = QListWidgetItem(f"{b.get('title') or b.get('url')}\n{b.get('url')}")
            it.setData(Qt.ItemDataRole.UserRole, b.get("url"))
            self.list.addItem(it)
        if 0 <= select < self.list.count():
            self.list.setCurrentRow(select)

    def _select(self, row: int) -> None:
        items = self.config.data["bookmarks"]
        if 0 <= row < len(items):
            self.title_edit.setText(str(items[row].get("title", "")))
            self.url_edit.setText(str(items[row].get("url", "")))
        else:
            self.title_edit.clear()
            self.url_edit.clear()

    def _commit(self) -> None:
        self.config.schedule_save()
        self.changed.emit()

    def add_current(self) -> None:
        title, url = self.current_cb()
        if not url or url.startswith("zuno://"):
            QMessageBox.information(self, "Zuno", "Откройте сайт, чтобы добавить его в закладки.")
            return
        if any(b.get("url") == url for b in self.config.data["bookmarks"]):
            return
        self.config.data["bookmarks"].append({"title": title or url, "url": url})
        self._commit()
        self.populate(len(self.config.data["bookmarks"]) - 1)

    def save_edit(self) -> None:
        row = self.list.currentRow()
        items = self.config.data["bookmarks"]
        if 0 <= row < len(items):
            items[row] = {"title": self.title_edit.text().strip() or self.url_edit.text().strip(), "url": self.url_edit.text().strip()}
            self._commit()
            self.populate(row)

    def open_selected(self) -> None:
        it = self.list.currentItem()
        if it is not None:
            self.open_cb(str(it.data(Qt.ItemDataRole.UserRole)))

    def delete_selected(self) -> None:
        row = self.list.currentRow()
        items = self.config.data["bookmarks"]
        if 0 <= row < len(items):
            del items[row]
            self._commit()
            self.populate(min(row, len(items) - 1))


class WorkspaceDialog(QDialog):
    ICONS = ["◆", "★", "✎", "⌂", "♞", "⚙", "♫", "☕", "✦", "▲", "●", "☀"]

    def __init__(self, ws: Optional[dict[str, Any]] = None, accent: str = "#FF6B1A", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Рабочее пространство")
        self.setMinimumWidth(360)
        lay = QGridLayout(self)
        self.name = QLineEdit(str(ws.get("name", "")) if ws else "")
        self.name.setPlaceholderText("Например: Учёба")
        self.icon = QComboBox()
        self.icon.addItems(self.ICONS)
        if ws and str(ws.get("icon")) in self.ICONS:
            self.icon.setCurrentText(str(ws.get("icon")))
        self.use_color = QCheckBox("Свой акцентный цвет")
        has_color = bool(ws and ws.get("color"))
        self.use_color.setChecked(has_color)
        self.color = ColorButton(str(ws.get("color")) if has_color and ws else accent, "Акцент пространства")
        lay.addWidget(QLabel("Название:"), 0, 0)
        lay.addWidget(self.name, 0, 1)
        lay.addWidget(QLabel("Иконка:"), 1, 0)
        lay.addWidget(self.icon, 1, 1)
        lay.addWidget(self.use_color, 2, 0)
        lay.addWidget(self.color, 2, 1)
        row = QHBoxLayout()
        ok = QPushButton("Сохранить")
        ok.setProperty("primary", True)
        ok.clicked.connect(self.accept)
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row, 3, 0, 1, 2)

    def data(self) -> dict[str, str]:
        return {
            "name": self.name.text().strip() or "Пространство",
            "icon": self.icon.currentText(),
            "color": self.color.color() if self.use_color.isChecked() else "",
        }

    @staticmethod
    def ask(ws: Optional[dict[str, Any]], accent: str, parent: QWidget) -> Optional[dict[str, str]]:
        dlg = WorkspaceDialog(ws, accent, parent)
        if dlg.exec():
            return dlg.data()
        return None


# ----------------------------------------------------------------------------------------------
# Командная палитра (Ctrl+K)
# ----------------------------------------------------------------------------------------------
class CommandPalette(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("CmdPalette")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.commands: list[tuple[str, str, Callable[[], Any]]] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Команда, вкладка, закладка, тема…  (↑↓ выбор, Enter — запуск, Esc — закрыть)")
        self.edit.textChanged.connect(self._filter)
        self.edit.installEventFilter(self)
        self.list = QListWidget()
        self.list.itemClicked.connect(lambda _it: self._run())
        lay.addWidget(self.edit)
        lay.addWidget(self.list)
        self.setFixedWidth(620)
        self.setMinimumHeight(360)

    def open_with(self, commands: list[tuple[str, str, Callable[[], Any]]], anchor: QWidget) -> None:
        self.commands = commands
        self.edit.clear()
        self._filter()
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        self.move(top_left.x() + (anchor.width() - self.width()) // 2, top_left.y() + 70)
        self.show()
        self.edit.setFocus()

    def _filter(self) -> None:
        words = self.edit.text().lower().split()
        self.list.clear()
        shown = 0
        for idx, (cat, label, _cb) in enumerate(self.commands):
            hay = f"{cat} {label}".lower()
            if all(w in hay for w in words):
                it = QListWidgetItem(f"[{cat}]  {label}")
                it.setData(Qt.ItemDataRole.UserRole, idx)
                self.list.addItem(it)
                shown += 1
                if shown >= 80:
                    break
        if self.list.count():
            self.list.setCurrentRow(0)

    def _run(self) -> None:
        it = self.list.currentItem()
        if it is None:
            return
        idx = int(it.data(Qt.ItemDataRole.UserRole))
        cb = self.commands[idx][2]
        self.hide()
        QTimer.singleShot(0, cb)

    def eventFilter(self, a0: Optional[QObject], a1: Optional[QEvent]) -> bool:
        if a0 is self.edit and a1 is not None and a1.type() == QEvent.Type.KeyPress and isinstance(a1, QKeyEvent):
            key = a1.key()
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                row = self.list.currentRow() + (1 if key == Qt.Key.Key_Down else -1)
                self.list.setCurrentRow(max(0, min(self.list.count() - 1, row)))
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._run()
                return True
            if key == Qt.Key.Key_Escape:
                self.hide()
                return True
        return super().eventFilter(a0, a1)
