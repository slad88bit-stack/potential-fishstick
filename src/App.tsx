import { useState } from "react";

const INSTALL = "pip install PyQt6 PyQt6-WebEngine psutil";
const RUN = "python main.py";

const features = [
  ["Вкладки", "Pin, дубликат, mute, восстановление (Ctrl+Shift+T), вертикальные и нижние вкладки"],
  ["Умная адресная строка", "URL или поиск, Google / DuckDuckGo / Yandex / Bing, индикатор HTTPS"],
  ["Zuno Studio", "5 тем, редактор цветов, Pixel ↔ Modern, макет, стартовая страница, QSS/CSS, экспорт JSON"],
  ["Zen / Focus", "F11 — только страница, панель выезжает у верхнего края, встроенный Pomodoro"],
  ["Интерфейс поверх страницы", "Ctrl+Shift+O — панель Zuno плавает поверх сайта, страница на весь экран"],
  ["Zuno-стиль страниц", "Сайты перекрашиваются в палитру Ember: фон, ссылки, поля, карточки, скроллбары"],
  ["Split-Screen", "Две страницы в одной вкладке, перетаскиваемая граница, синхронная адресная строка"],
  ["Workspaces", "Изолированные группы вкладок со своим акцентным цветом и иконкой"],
  ["Ghost-режим", "Сессия в памяти без истории и cookies, «Мгновенная очистка»"],
  ["Night & Reader", "Тёмная тема для любых сайтов, фильтр синего света, режим чистого текста"],
  ["Performance Mode", "Без анимаций, «спящие» вкладки, счётчик RAM/CPU"],
  ["Ctrl+K палитра", "Вкладки, закладки, темы, режимы и команды с клавиатуры"],
  ["Инструменты", "Скриншоты, загрузки с прогрессом, история, закладки, блокировщик рекламы, 8-bit звуки"],
  ["Боковая панель", "Заметки с автосохранением, калькулятор, мини-таймер, закладки"],
];

const files = [
  ["main.py", "окно, вкладки, режимы, профили, горячие клавиши"],
  ["theme_manager.py", "пресеты тем, QSS-генератор, Pixel / Modern"],
  ["widgets.py", "заголовок окна, вкладки, адресная строка, диалоги, палитра"],
  ["modes.py", "Pomodoro, монитор ресурсов, Split-панели, Night/Reader"],
  ["start_page.py", "стартовая страница с виджетами и фоном"],
  ["studio.py", "панель кастомизации Zuno Studio"],
  ["config_store.py", "zuno_config.json, экспорт и импорт дизайна"],
  ["adblock.py · sounds.py · utils.py", "блокировщик, звуки, умный URL"],
];

const swatches = ["#18090B", "#261013", "#FF6B1A", "#FFA630", "#FFF3E6"];

function Copy({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <div className="flex items-stretch border-2 border-[#7A3B2A] bg-[#14070A]">
      <code className="flex-1 px-4 py-3 text-[#FFA630] overflow-x-auto whitespace-nowrap">$ {text}</code>
      <button
        onClick={() => {
          navigator.clipboard?.writeText(text);
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        }}
        className="px-4 bg-[#FF6B1A] text-[#1A0B08] font-bold hover:bg-[#FFA630] cursor-pointer"
      >
        {done ? "OK" : "COPY"}
      </button>
    </div>
  );
}

export default function App() {
  return (
    <div className="min-h-screen bg-[#18090B] text-[#FFF3E6] font-mono">
      <header className="border-b-2 border-[#7A3B2A] bg-[#120608]">
        <div className="max-w-5xl mx-auto px-5 py-3 flex items-center justify-between">
          <span className="text-[#FF6B1A] font-bold tracking-widest">ZUNO▪</span>
          <a href="#install" className="text-sm text-[#C0A18C] hover:text-[#FFA630]">установка</a>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-5">
        <section className="py-16 text-center">
          <div className="flex justify-center gap-1 mb-6">
            {swatches.map((c) => (
              <span key={c} style={{ background: c }} className="w-8 h-4 border border-[#7A3B2A]" />
            ))}
          </div>
          <h1 className="text-5xl md:text-7xl font-bold text-[#FFA630]" style={{ textShadow: "4px 4px 0 #7A3B2A" }}>
            ZUNO BROWSER
          </h1>
          <p className="mt-6 text-[#C0A18C] max-w-2xl mx-auto">
            Десктопный браузер на Python + PyQt6 + QtWebEngine. Пиксельный ретро-стиль «Zuno Ember»,
            полная кастомизация без перезапуска, Zen, Split, Workspaces и Ghost режимы.
          </p>
          <a
            href="zuno-browser.zip"
            download
            className="inline-block mt-8 px-8 py-4 bg-[#FF6B1A] text-[#1A0B08] font-bold border-2 border-[#FF6B1A] hover:bg-[#FFA630] hover:border-[#FFA630]"
            style={{ boxShadow: "4px 4px 0 #7A3B2A" }}
          >
            ⇩ СКАЧАТЬ zuno-browser.zip
          </a>
        </section>

        <section id="install" className="pb-14">
          <h2 className="text-[#FF6B1A] font-bold mb-3">УСТАНОВКА И ЗАПУСК</h2>
          <div className="space-y-3">
            <Copy text={INSTALL} />
            <Copy text={RUN} />
          </div>
          <p className="text-sm text-[#C0A18C] mt-3">
            Распакуйте архив, перейдите в папку <code className="text-[#FFA630]">zuno_browser</code> и выполните команды
            (Python 3.9+). Все настройки сохраняются в <code className="text-[#FFA630]">zuno_config.json</code> рядом с программой.
          </p>
        </section>

        <section className="pb-14">
          <h2 className="text-[#FF6B1A] font-bold mb-4">ВОЗМОЖНОСТИ</h2>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {features.map(([t, d]) => (
              <div key={t} className="bg-[#261013] border-2 border-[#7A3B2A] p-4 hover:border-[#FF6B1A] transition-colors">
                <div className="text-[#FFA630] font-bold mb-1">{t}</div>
                <div className="text-sm text-[#C0A18C]">{d}</div>
              </div>
            ))}
          </div>
        </section>

        <section className="pb-14 grid md:grid-cols-2 gap-8">
          <div>
            <h2 className="text-[#FF6B1A] font-bold mb-4">СТРУКТУРА ПРОЕКТА</h2>
            <ul className="space-y-2 text-sm">
              {files.map(([f, d]) => (
                <li key={f}>
                  <span className="text-[#FFA630]">{f}</span> <span className="text-[#C0A18C]">— {d}</span>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h2 className="text-[#FF6B1A] font-bold mb-4">ГОРЯЧИЕ КЛАВИШИ</h2>
            <table className="text-sm w-full">
              <tbody>
                {[
                  ["Ctrl+K", "командная палитра"],
                  ["F11", "Zen / Focus"],
                  ["Ctrl+Shift+O", "интерфейс поверх страницы"],
                  ["Ctrl+,", "Zuno Studio"],
                  ["Ctrl+\\", "Split-Screen"],
                  ["Ctrl+Shift+N", "Ghost-вкладка"],
                  ["Ctrl+Shift+T", "вернуть вкладку"],
                  ["Ctrl+F", "поиск по странице"],
                  ["Ctrl+Shift+S", "скриншот"],
                  ["Ctrl+B", "боковая панель"],
                ].map(([k, v]) => (
                  <tr key={k} className="border-b border-[#3A1A1C]">
                    <td className="py-1.5 pr-3 text-[#FFA630]">{k}</td>
                    <td className="text-[#C0A18C]">{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </main>

      <footer className="border-t-2 border-[#7A3B2A] bg-[#120608] py-6 text-center text-sm text-[#C0A18C]">
        Zuno Browser · PyQt6 + QtWebEngine
      </footer>
    </div>
  );
}
