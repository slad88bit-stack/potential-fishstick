"""Zuno Browser — вспомогательные функции (умная адресная строка, форматирование)."""
from __future__ import annotations

import os
import re
from urllib.parse import quote_plus

from PyQt6.QtCore import QUrl

SEARCH_ENGINES: dict[str, str] = {
    "Google": "https://www.google.com/search?q=%s",
    "DuckDuckGo": "https://duckduckgo.com/?q=%s",
    "Yandex": "https://yandex.com/search/?text=%s",
    "Bing": "https://www.bing.com/search?q=%s",
}

_DOMAIN_RE = re.compile(
    r"^(?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}(?::\d{1,5})?(?:[/?#].*)?$"
)
_IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}(?::\d{1,5})?(?:[/?#].*)?$")
_LOCAL_RE = re.compile(r"^localhost(?::\d{1,5})?(?:[/?#].*)?$", re.IGNORECASE)

_KNOWN_SCHEMES = (
    "http://",
    "https://",
    "file://",
    "zuno://",
    "about:",
    "view-source:",
    "data:",
    "chrome://",
    "ftp://",
)


def search_url(query: str, engine: str) -> str:
    template = SEARCH_ENGINES.get(engine, SEARCH_ENGINES["Google"])
    return template.replace("%s", quote_plus(query))


def smart_url(text: str, engine: str) -> str:
    """Определяет, что ввёл пользователь: адрес сайта или поисковый запрос."""
    t = text.strip()
    if not t:
        return ""
    low = t.lower()
    if low.startswith(_KNOWN_SCHEMES):
        return t
    if " " not in t:
        if _LOCAL_RE.match(t) or _IPV4_RE.match(t):
            return "http://" + t
        if _DOMAIN_RE.match(t):
            return "https://" + t
        if os.path.isabs(t) and os.path.exists(t):
            return QUrl.fromLocalFile(t).toString()
    return search_url(t, engine)


def human_size(num: float) -> str:
    units = ["Б", "КБ", "МБ", "ГБ", "ТБ"]
    n = float(num)
    for unit in units:
        if n < 1024 or unit == units[-1]:
            if unit == "Б":
                return f"{int(n)} {unit}"
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} ТБ"


def is_start_url(url: QUrl) -> bool:
    return url.scheme() == "zuno" and url.host() == "start"
