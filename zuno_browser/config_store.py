"""Zuno Browser — хранилище конфигурации (zuno_config.json): автосохранение, экспорт/импорт дизайна."""
from __future__ import annotations

import base64
import copy
import json
import os
import time
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QImage

from theme_manager import DEFAULT_PRESET, PRESETS

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "zuno_config.json"
DATA_DIR = APP_DIR / "zuno_data"
BG_PATH = DATA_DIR / "start_background.jpg"
DATA_DIR.mkdir(parents=True, exist_ok=True)

_ember = PRESETS[DEFAULT_PRESET]

DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "settings": {
        "search_engine": "Google",
        "home_url": "zuno://start",
        "sound": True,
        "adblock": True,
        "tabs_position": "top",
        "density": "standard",
        "show_bookmarks_bar": True,
        "show_statusbar": True,
        "show_sidebar": True,
        "show_home": True,
        "show_monitor": False,
        "overlay_ui": False,
        "zuno_style": True,
        "sidebar_collapsed": False,
        "sidebar_page": 0,
        "performance_mode": False,
        "night_mode": False,
        "blue_light": 0,
        "custom_qss": "",
        "site_css": "",
        "restore_session": True,
        "sleep_after_sec": 120,
    },
    "theme": {
        "preset": DEFAULT_PRESET,
        "colors": dict(_ember["colors"]),
        "shape": _ember["shape"],
        "radius": 8,
    },
    "start_page": {
        "bg_type": "pixels",  # pixels | solid | gradient | image
        "bg_color": "#18090B",
        "grad1": "#261013",
        "grad2": "#8A3A14",
        "has_image": False,
        "widgets": {"clock": True, "search": True, "speed_dial": True, "todo": True},
        "speed_dial": [
            {"title": "Google", "url": "https://www.google.com"},
            {"title": "YouTube", "url": "https://www.youtube.com"},
            {"title": "Wikipedia", "url": "https://www.wikipedia.org"},
            {"title": "GitHub", "url": "https://github.com"},
            {"title": "Reddit", "url": "https://www.reddit.com"},
            {"title": "Яндекс", "url": "https://yandex.ru"},
        ],
        "todos": [],
    },
    "bookmarks": [
        {"title": "Wikipedia", "url": "https://www.wikipedia.org"},
        {"title": "GitHub", "url": "https://github.com"},
        {"title": "Hacker News", "url": "https://news.ycombinator.com"},
    ],
    "history": [],
    "notes": "",
    "workspaces": [
        {"id": "main", "name": "Основное", "icon": "◆", "color": "", "tabs": [], "active": 0},
        {"id": "work", "name": "Учёба/Работа", "icon": "✎", "color": "#D9A441", "tabs": [], "active": 0},
        {"id": "games", "name": "Игры", "icon": "♞", "color": "#C4607A", "tabs": [], "active": 0},
        {"id": "code", "name": "Код", "icon": "⚙", "color": "#6FAF8E", "tabs": [], "active": 0},
    ],
    "active_workspace": "main",
    "window": {"width": 1360, "height": 860, "maximized": False},
}


def deep_merge(default: Any, loaded: Any) -> Any:
    """Накладывает загруженные значения на значения по умолчанию (новые ключи не теряются)."""
    if isinstance(default, dict) and isinstance(loaded, dict):
        result = copy.deepcopy(default)
        for key, value in loaded.items():
            if key in result:
                result[key] = deep_merge(result[key], value)
            else:
                result[key] = value
        return result
    return loaded


class ConfigStore(QObject):
    def __init__(self) -> None:
        super().__init__()
        self.data: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self.save)
        self.load()

    # ---- загрузка / сохранение ----
    def load(self) -> None:
        if not CONFIG_PATH.exists():
            self.save()
            return
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("config root must be an object")
            self.data = deep_merge(DEFAULT_CONFIG, raw)
        except Exception as exc:  # повреждённый файл — делаем резервную копию и стартуем с нуля
            print(f"[Zuno] Не удалось прочитать конфиг: {exc}")
            try:
                os.replace(CONFIG_PATH, CONFIG_PATH.with_name(f"zuno_config.broken-{int(time.time())}.json"))
            except OSError:
                pass
            self.data = copy.deepcopy(DEFAULT_CONFIG)
            self.save()

    def save(self) -> None:
        self._timer.stop()
        tmp = CONFIG_PATH.with_name("zuno_config.json.tmp")
        try:
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, CONFIG_PATH)
        except OSError as exc:
            print(f"[Zuno] Не удалось сохранить конфиг: {exc}")

    def schedule_save(self) -> None:
        self._timer.start()

    # ---- доступ по пути "a.b.c" ----
    def get(self, path: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in path.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return default
        return node

    def set(self, path: str, value: Any, save: bool = True) -> None:
        parts = path.split(".")
        node = self.data
        for part in parts[:-1]:
            nxt = node.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                node[part] = nxt
            node = nxt
        node[parts[-1]] = value
        if save:
            self.schedule_save()

    # ---- экспорт / импорт дизайна ----
    def export_design(self, path: str) -> None:
        d = self.data
        payload: dict[str, Any] = {
            "zuno_design": 1,
            "settings": d["settings"],
            "theme": d["theme"],
            "start_page": d["start_page"],
            "bookmarks": d["bookmarks"],
            "notes": d.get("notes", ""),
            "workspaces": [
                {k: ws.get(k) for k in ("id", "name", "icon", "color")} for ws in d["workspaces"]
            ],
        }
        if d["start_page"].get("has_image") and BG_PATH.exists():
            payload["bg_image_b64"] = base64.b64encode(BG_PATH.read_bytes()).decode("ascii")
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def import_design(self, path: str) -> None:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or "zuno_design" not in raw:
            raise ValueError("Это не файл дизайна Zuno (нет поля zuno_design).")
        d = self.data
        if isinstance(raw.get("settings"), dict):
            d["settings"] = deep_merge(DEFAULT_CONFIG["settings"], raw["settings"])
        if isinstance(raw.get("theme"), dict):
            d["theme"] = deep_merge(DEFAULT_CONFIG["theme"], raw["theme"])
        if isinstance(raw.get("start_page"), dict):
            d["start_page"] = deep_merge(DEFAULT_CONFIG["start_page"], raw["start_page"])
        if isinstance(raw.get("bookmarks"), list):
            d["bookmarks"] = [b for b in raw["bookmarks"] if isinstance(b, dict) and "url" in b]
        if isinstance(raw.get("notes"), str) and raw["notes"]:
            d["notes"] = raw["notes"]
        if isinstance(raw.get("workspaces"), list) and raw["workspaces"]:
            old = {ws["id"]: ws for ws in d["workspaces"]}
            new_list: list[dict[str, Any]] = []
            for ws in raw["workspaces"]:
                if not isinstance(ws, dict) or "id" not in ws:
                    continue
                prev = old.get(ws["id"], {})
                new_list.append(
                    {
                        "id": str(ws["id"]),
                        "name": str(ws.get("name") or "Пространство"),
                        "icon": str(ws.get("icon") or "◆"),
                        "color": str(ws.get("color") or ""),
                        "tabs": prev.get("tabs", []),
                        "active": prev.get("active", 0),
                    }
                )
            if new_list:
                d["workspaces"] = new_list
                if d.get("active_workspace") not in [w["id"] for w in new_list]:
                    d["active_workspace"] = new_list[0]["id"]
        b64 = raw.get("bg_image_b64")
        if isinstance(b64, str) and b64:
            BG_PATH.write_bytes(base64.b64decode(b64))
            d["start_page"]["has_image"] = True
        self.save()


def import_background_image(src_path: str) -> bool:
    """Масштабирует выбранную картинку (≤1920×1080), сохраняет как JPEG рядом с программой."""
    img = QImage(src_path)
    if img.isNull():
        return False
    if img.width() > 1920 or img.height() > 1080:
        from PyQt6.QtCore import Qt

        img = img.scaled(
            1920,
            1080,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return bool(img.save(str(BG_PATH), "JPG", 82))


def background_data_uri() -> str:
    if not BG_PATH.exists():
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(BG_PATH.read_bytes()).decode("ascii")
