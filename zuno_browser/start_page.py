"""Zuno Browser — генератор стартовой страницы (новая вкладка) с виджетами и фоном по выбору."""
from __future__ import annotations

import html
from typing import Any

from config_store import background_data_uri

TILE_COLORS = ["#C75B3A", "#D98324", "#8C5A3C", "#B58B4C", "#7A8F6A", "#A5524B", "#6B7F9A"]

_CSS = """
:root{--bg:__BG__;--panel:__PANEL__;--tabbar:__TABBAR__;--acc:__ACC__;--acc2:__ACC2__;--border:__BORDER__;--text:__TEXT__;--muted:__MUTED__;
--r:__R__px;--bw:__BW__px;--font:__FONT__;}
*{box-sizing:border-box}
html,body{height:100%;margin:0}
body{font-family:var(--font),monospace;color:var(--text);background:__BODYBG__;overflow:auto;position:relative}
#bg{position:fixed;inset:0;width:100vw;height:100vh;image-rendering:pixelated;z-index:0}
#shade{position:fixed;inset:0;background:__SHADE__;z-index:0;pointer-events:none}
main{position:relative;z-index:1;min-height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:26px;padding:40px 20px}
.card{background:color-mix(in srgb,var(--panel) 88%,transparent);border:var(--bw) solid var(--border);border-radius:var(--r);padding:16px 18px;__CARDSHADOW__}
#clock{text-align:center}
#time{font-size:__TIMESIZE__px;font-weight:bold;color:var(--acc2);letter-spacing:__LS__;__TEXTSHADOW__}
#date{color:var(--muted);margin-top:6px;font-size:15px}
#search{width:min(620px,92vw);display:flex}
#search input{flex:1;background:var(--tabbar);color:var(--text);border:var(--bw) solid var(--border);border-right:0;border-radius:var(--r) 0 0 var(--r);padding:13px 16px;font:inherit;font-size:16px;outline:none}
#search input:focus{border-color:var(--acc)}
#search button{background:var(--acc);color:__ACCTEXT__;border:var(--bw) solid var(--acc);border-radius:0 var(--r) var(--r) 0;padding:0 20px;font:inherit;font-weight:bold;cursor:pointer}
#search button:hover{background:var(--acc2);border-color:var(--acc2)}
#engine{color:var(--muted);font-size:12px;text-align:center;margin-top:-18px}
.tiles{display:flex;flex-wrap:wrap;gap:14px;justify-content:center;max-width:760px}
.tile{position:relative;width:104px}
.tile a.go{display:flex;flex-direction:column;align-items:center;gap:8px;text-decoration:none;color:var(--text);padding:12px 6px;background:color-mix(in srgb,var(--panel) 88%,transparent);border:var(--bw) solid var(--border);border-radius:var(--r);transition:transform .12s,border-color .12s}
.tile a.go:hover{border-color:var(--acc);transform:translateY(-3px)}
.ico{width:44px;height:44px;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:bold;color:#fff3e6;border-radius:calc(var(--r) / 2)}
.tname{font-size:12px;max-width:92px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tile .del{position:absolute;top:-7px;right:-7px;width:20px;height:20px;line-height:17px;text-align:center;background:var(--tabbar);color:var(--muted);border:var(--bw) solid var(--border);border-radius:calc(var(--r) / 2);text-decoration:none;font-size:12px;display:none}
.tile:hover .del{display:block}
.tile .del:hover{background:#B8433A;color:#fff3e6;border-color:#B8433A}
.add a.go{cursor:pointer;color:var(--acc)}
.add .ico{background:transparent;border:2px dashed var(--acc);color:var(--acc)}
#addpanel{display:none;margin-top:14px;gap:8px;flex-wrap:wrap;justify-content:center}
#addpanel input{background:var(--tabbar);color:var(--text);border:var(--bw) solid var(--border);border-radius:var(--r);padding:8px 10px;font:inherit;outline:none}
#addpanel input:focus{border-color:var(--acc)}
#addpanel button{background:var(--acc);color:__ACCTEXT__;border:0;border-radius:var(--r);padding:8px 16px;font:inherit;font-weight:bold;cursor:pointer}
#todo{width:min(420px,92vw)}
#todo h3{margin:0 0 10px;color:var(--acc);font-size:14px;letter-spacing:1px}
#todo form{display:flex;gap:6px;margin-bottom:8px}
#todo input[type=text]{flex:1;background:var(--tabbar);color:var(--text);border:var(--bw) solid var(--border);border-radius:var(--r);padding:8px 10px;font:inherit;outline:none}
#todo input[type=text]:focus{border-color:var(--acc)}
#todo button{background:var(--acc);color:__ACCTEXT__;border:0;border-radius:var(--r);padding:0 14px;font:inherit;font-weight:bold;cursor:pointer}
.todo{display:flex;align-items:center;gap:8px;padding:6px 2px;border-bottom:1px dashed var(--border)}
.todo a{text-decoration:none;color:var(--text)}
.todo .chk{width:18px;height:18px;border:var(--bw) solid var(--border);display:inline-flex;align-items:center;justify-content:center;color:__ACCTEXT__;font-size:12px;border-radius:calc(var(--r) / 3)}
.todo.done .chk{background:var(--acc);border-color:var(--acc)}
.todo.done .txt{text-decoration:line-through;color:var(--muted)}
.todo .txt{flex:1}
.todo .x{color:var(--muted)}
.todo .x:hover{color:#E5736A}
.empty{color:var(--muted);font-size:13px;padding:4px 2px}
.ghost{background:var(--acc2);color:__ACC2TEXT__;padding:6px 14px;font-weight:bold;border-radius:var(--r);letter-spacing:2px}
.ghostnote{color:var(--muted);font-size:13px;text-align:center;max-width:460px}
"""

_PIXEL_JS = """
(function(){
var c=document.getElementById('bg'); if(!c) return; var ctx=c.getContext('2d'); var W,H,stars=[];
var ACC='__ACC__',ACC2='__ACC2__',GRID='__BORDER__',BASE='__BASE__',STAR='__TEXT__',ANIM=__ANIM__;
function resize(){W=c.width=Math.ceil(innerWidth/4);H=c.height=Math.ceil(innerHeight/4);stars=[];
 var n=Math.floor(W*H/110);for(var i=0;i<n;i++){stars.push({x:Math.random()*W|0,y:Math.random()*H*0.6|0,p:Math.random()*6.28,k:Math.random()<0.3});}
 draw(0);}
function draw(t){
 ctx.globalAlpha=1;ctx.fillStyle=BASE;ctx.fillRect(0,0,W,H);
 for(var i=0;i<stars.length;i++){var s=stars[i];ctx.globalAlpha=0.3+0.7*Math.abs(Math.sin(t/800+s.p));ctx.fillStyle=s.k?ACC2:STAR;ctx.fillRect(s.x,s.y,1,1);}
 ctx.globalAlpha=1;
 var hy=Math.floor(H*0.62),cx=W>>1,r=Math.floor(Math.min(W,H)*0.2);
 for(var y=-r;y<=0;y++){var w=Math.floor(Math.sqrt(r*r-y*y));var yy=hy+y;var band=hy-yy;
  if(band<r*0.75 && (band%6)<2 && band>3){continue;}
  ctx.fillStyle=band>r*0.5?ACC2:ACC;ctx.fillRect(cx-w,yy,2*w,1);}
 ctx.fillStyle='rgba(0,0,0,0.45)';ctx.fillRect(0,hy,W,H-hy);
 ctx.fillStyle=GRID;ctx.globalAlpha=0.8;ctx.fillRect(0,hy,W,1);
 var N=12,off=(t/1100)%1;
 for(var i=0;i<N;i++){var z=(i+off)/N;var gy=hy+Math.floor((H-hy)*z*z);ctx.fillRect(0,gy,W,1);}
 for(var k=-24;k<=24;k++){for(var y2=hy;y2<H;y2++){var f=(y2-hy)/(H-hy);var x=Math.floor(cx+k*(1.5+f*(W/16)));ctx.fillRect(x,y2,1,1);}}
 ctx.globalAlpha=1;
}
resize();addEventListener('resize',resize);
if(ANIM){var last=0;(function loop(t){if(t-last>66){draw(t);last=t;}requestAnimationFrame(loop);})(0);}
})();
"""

_MAIN_JS = """
function pad(n){return n<10?'0'+n:''+n;}
function tick(){var d=new Date();var t=document.getElementById('time');if(!t)return;
 t.textContent=pad(d.getHours())+':'+pad(d.getMinutes())+':'+pad(d.getSeconds());
 document.getElementById('date').textContent=d.toLocaleDateString('ru-RU',{weekday:'long',day:'numeric',month:'long',year:'numeric'});}
tick();setInterval(tick,1000);
function act(a,p){var q=[];for(var k in p){q.push(k+'='+encodeURIComponent(p[k]));}location.href='zuno://action/'+a+'?'+q.join('&');}
function doSearch(e){e.preventDefault();var v=document.getElementById('q').value;if(v.trim())act('search',{q:v});return false;}
function toggleAdd(){var p=document.getElementById('addpanel');p.style.display=p.style.display==='flex'?'none':'flex';if(p.style.display==='flex'){document.getElementById('dt').focus();}}
function addDial(e){e.preventDefault();var u=document.getElementById('du').value.trim();if(!u)return false;act('dial_add',{title:document.getElementById('dt').value,url:u});return false;}
function addTodo(e){e.preventDefault();var v=document.getElementById('tt').value.trim();if(!v)return false;act('todo_add',{text:v});return false;}
var q=document.getElementById('q');if(q){q.focus();}
"""


def _esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def build_start_page(
    data: dict[str, Any],
    colors: dict[str, str],
    pixel: bool,
    radius: int,
    font: str,
    engine: str,
    private: bool,
    animations: bool,
    accent_text: str,
    accent2_text: str,
) -> str:
    sp = data["start_page"]
    widgets = sp.get("widgets", {})
    bg_type = sp.get("bg_type", "pixels")

    body_bg = colors["window_bg"]
    shade = "transparent"
    use_canvas = False
    if bg_type == "solid":
        body_bg = sp.get("bg_color", colors["window_bg"])
    elif bg_type == "gradient":
        body_bg = f"linear-gradient(135deg,{sp.get('grad1', '#261013')},{sp.get('grad2', '#8A3A14')})"
    elif bg_type == "image":
        uri = background_data_uri()
        if uri:
            body_bg = f"{colors['window_bg']} url('{uri}') center/cover no-repeat fixed"
            shade = "rgba(0,0,0,.28)"
        else:
            body_bg = colors["window_bg"]
    else:
        use_canvas = True
    if private:
        shade = "rgba(20,20,20,.35)"

    css = _CSS
    subs = {
        "__BG__": colors["window_bg"],
        "__PANEL__": colors["panel_bg"],
        "__TABBAR__": colors["tabbar_bg"],
        "__ACCTEXT__": accent_text,
        "__ACC2TEXT__": accent2_text,
        "__ACC2__": colors["accent2"],
        "__ACC__": colors["accent"],
        "__BORDER__": colors["border"],
        "__TEXT__": colors["text"],
        "__MUTED__": colors["muted"],
        "__R__": str(radius),
        "__BW__": "2" if pixel else "1",
        "__FONT__": f"'{font}'",
        "__BODYBG__": body_bg,
        "__SHADE__": shade,
        "__TIMESIZE__": "64" if pixel else "72",
        "__LS__": "4px" if pixel else "0",
        "__TEXTSHADOW__": f"text-shadow:4px 4px 0 {colors['border']};" if pixel else "",
        "__CARDSHADOW__": f"box-shadow:4px 4px 0 {colors['border']};" if pixel else "box-shadow:0 8px 30px rgba(0,0,0,.25);",
    }
    for k, v in subs.items():
        css = css.replace(k, v)

    parts: list[str] = []
    if private:
        parts.append(
            '<div class="ghost">GHOST MODE</div>'
            '<div class="ghostnote">Приватная сессия: история, cookies и кэш не сохраняются. '
            "Закройте вкладку или нажмите «Мгновенная очистка», чтобы стереть всё.</div>"
        )
    if widgets.get("clock", True):
        parts.append('<section id="clock"><div id="time">00:00:00</div><div id="date"></div></section>')
    if widgets.get("search", True):
        parts.append(
            '<form id="search" onsubmit="return doSearch(event)">'
            '<input id="q" type="text" autocomplete="off" placeholder="Поиск или адрес сайта…">'
            "<button type=\"submit\">ИСКАТЬ</button></form>"
            f'<div id="engine">поисковик: {_esc(engine)}</div>'
        )
    if widgets.get("speed_dial", True):
        tiles: list[str] = []
        for i, item in enumerate(sp.get("speed_dial", [])):
            title = str(item.get("title") or item.get("url", ""))
            url = str(item.get("url", ""))
            color = TILE_COLORS[sum(ord(ch) for ch in title) % len(TILE_COLORS)]
            letter = _esc(title[:1].upper() or "?")
            tiles.append(
                f'<div class="tile"><a class="go" href="{_esc(url)}">'
                f'<div class="ico" style="background:{color}">{letter}</div>'
                f'<div class="tname">{_esc(title)}</div></a>'
                f'<a class="del" href="zuno://action/dial_del?i={i}" title="Удалить">✕</a></div>'
            )
        tiles.append(
            '<div class="tile add"><a class="go" onclick="toggleAdd()">'
            '<div class="ico">+</div><div class="tname">Добавить</div></a></div>'
        )
        parts.append(
            '<section><div class="tiles">'
            + "".join(tiles)
            + '</div><form id="addpanel" onsubmit="return addDial(event)">'
            '<input id="dt" type="text" placeholder="Название">'
            '<input id="du" type="text" placeholder="Адрес (example.com)" size="26">'
            "<button type=\"submit\">Сохранить</button></form></section>"
        )
    if widgets.get("todo", True):
        rows: list[str] = []
        for i, t in enumerate(sp.get("todos", [])):
            done = bool(t.get("done"))
            rows.append(
                f'<div class="todo{" done" if done else ""}">'
                f'<a href="zuno://action/todo_toggle?i={i}"><span class="chk">{"✔" if done else ""}</span></a>'
                f'<span class="txt">{_esc(t.get("text", ""))}</span>'
                f'<a class="x" href="zuno://action/todo_del?i={i}" title="Удалить">✕</a></div>'
            )
        body = "".join(rows) or '<div class="empty">Список пуст — добавьте первую задачу</div>'
        parts.append(
            '<section id="todo" class="card"><h3>ЗАДАЧИ</h3>'
            '<form onsubmit="return addTodo(event)"><input id="tt" type="text" placeholder="Новая задача…" autocomplete="off">'
            "<button type=\"submit\">+</button></form>" + body + "</section>"
        )

    canvas = '<canvas id="bg"></canvas>' if use_canvas else ""
    pixel_js = ""
    if use_canvas:
        pixel_js = (
            _PIXEL_JS.replace("__ACC2__", colors["accent2"])
            .replace("__ACC__", colors["accent"])
            .replace("__BORDER__", colors["border"])
            .replace("__BASE__", colors["window_bg"])
            .replace("__TEXT__", colors["text"])
            .replace("__ANIM__", "true" if animations else "false")
        )
    return (
        '<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><title>Новая вкладка</title>'
        f"<style>{css}</style></head><body>{canvas}<div id=\"shade\"></div>"
        f"<main>{''.join(parts)}</main><script>{_MAIN_JS}{pixel_js}</script></body></html>"
    )
