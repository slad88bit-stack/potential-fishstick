# Zuno Browser

Десктопный браузер на Python + PyQt6 + QtWebEngine, фирменная тема «Zuno Ember».

Режим **Zuno-стиль страниц** (по умолчанию включён, кнопка EYES → «Zuno-стиль страниц»)
перекрашивает любые сайты в палитру Ember: фон, текст, ссылки, поля ввода, карточки
результатов Google и скроллбары. Режим **Overlay** (Ctrl+Shift+O) — панель интерфейса
поверх содержимого страницы.

## Установка и запуск

    pip install PyQt6 PyQt6-WebEngine psutil
    python main.py

(`psutil` необязателен — нужен только для счётчика RAM/CPU.)

## Файлы
- main.py — окно, вкладки, режимы, профили, горячие клавиши, командная палитра
- theme_manager.py — пресеты, редактор цветов, Pixel/Modern, генерация QSS
- widgets.py — заголовок окна, вкладки, адресная строка, боковая панель, диалоги
- modes.py — Pomodoro, монитор RAM/CPU, Split-панели, Night/Blue-light/Reader
- start_page.py — стартовая страница (новая вкладка)
- studio.py — «Zuno Studio» (живая кастомизация)
- config_store.py — zuno_config.json, экспорт/импорт дизайна
- adblock.py, sounds.py, utils.py

## Горячие клавиши
Ctrl+T / Ctrl+W / Ctrl+Shift+T — вкладки · Ctrl+L — адрес · Ctrl+F — поиск · Ctrl++/−/0 — масштаб
F11 — Zen · Ctrl+\ — Split · Ctrl+Shift+O — интерфейс поверх страницы · Ctrl+Shift+N — Ghost · Ctrl+Shift+R — Reader · Ctrl+Shift+S — скриншот
Ctrl+K — командная палитра · Ctrl+, — Zuno Studio · Ctrl+B — боковая панель · Ctrl+D — закладка
Ctrl+H — история · Ctrl+J — загрузки · Alt+←/→ — назад/вперёд

Все настройки хранятся в zuno_config.json рядом с программой.
