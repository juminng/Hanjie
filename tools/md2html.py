"""通用：把指定 Markdown 转成可交互 HTML（内容静态内嵌）。"""
import html
import pathlib
import re
import sys

SRC = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else r"E:\deepseek_r1\汉界\docs\槽位全解.md")
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else r"E:\deepseek_r1\汉界\docs\槽位全解.html")
TITLE = sys.argv[3] if len(sys.argv) > 3 else "槽位全解"

md = SRC.read_text(encoding="utf-8")


def inline(text):
    t = html.escape(text, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    return t


def md_to_html(text):
    lines = text.splitlines()
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s == "---":
            out.append("<hr>")
            i += 1
            continue
        if s.startswith("```"):
            i += 1
            buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(html.escape(lines[i]))
                i += 1
            i += 1
            out.append('<pre class="code"><code>' + "\n".join(buf) + "</code></pre>")
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
            header, body = None, []
            for k, row in enumerate(cells):
                if k == 0:
                    header = row
                elif all(re.fullmatch(r":?-{2,}:?", c) for c in row if c):
                    continue
                else:
                    body.append(row)
            t = ['<table class="grid"><thead><tr>']
            if header:
                t += [f"<th>{inline(c)}</th>" for c in header]
            t.append("</tr></thead><tbody>")
            for row in body:
                t.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>")
            t.append("</tbody></table>")
            out.append("".join(t))
            continue
        if s.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            out.append("<blockquote>" + md_to_html("\n".join(buf)) + "</blockquote>")
            continue
        if s.startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append("<li>" + inline(lines[i].strip()[2:]) + "</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        m = re.match(r"^\d+\.\s+(.*)$", s)
        if m:
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
                items.append("<li>" + inline(re.sub(r"^\d+\.\s+", "", lines[i].strip())) + "</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue
        buf = [s]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt or nxt.startswith(("|", "-", ">", "```", "#")) or re.match(r"^\d+\.\s+", nxt) or nxt == "---":
                break
            buf.append(nxt)
            i += 1
        out.append("<p>" + inline(" ".join(buf)) + "</p>")
    return "\n".join(out)


chapters = []
cur_chapter = ("概览", [])
cur_section = None
buf = []


def flush_section():
    global cur_section, buf
    if cur_section is not None:
        cur_chapter[1].append((cur_section, md_to_html("\n".join(buf))))
    cur_section = None
    buf = []


for line in md.splitlines():
    if line.startswith("## "):
        flush_section()
        if cur_chapter[1]:
            chapters.append(cur_chapter)
        cur_chapter = (line[3:].strip(), [])
    elif line.startswith("### "):
        flush_section()
        cur_section = line[4:].strip()
    else:
        if cur_section is not None:
            buf.append(line)
flush_section()
if cur_chapter[1]:
    chapters.append(cur_chapter)

nav, main = [], []
for ci, (title, secs) in enumerate(chapters):
    cid = f"ch{ci}"
    nav.append(f'<div class="ch"><a href="#{cid}" class="ch-link">{inline(title)}</a>')
    if secs:
        nav.append('<div class="secs">')
        for si, (st, _) in enumerate(secs):
            nav.append(f'<a href="#{cid}-{si}" class="sec-link">{inline(st)}</a>')
        nav.append("</div>")
    nav.append("</div>")
    main.append(f'<section class="chapter" id="{cid}"><h2>{inline(title)}</h2>')
    for si, (st, sh) in enumerate(secs):
        main.append(f'<article class="card" id="{cid}-{si}"><h3>{inline(st)}</h3>{sh}</article>')
    main.append("</section>")

HTML = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(TITLE)}</title>
<style>
  :root {{ --bg:#fff; --fg:#1f2328; --muted:#656d76; --line:#d0d7de; --panel:#f6f8fa; --accent:#0969da; --code-bg:#f6f8fa; --fs:16px; }}
  body.dark {{ --bg:#0d1117; --fg:#e6edf3; --muted:#8b949e; --line:#30363d; --panel:#161b22; --accent:#58a6ff; --code-bg:#161b22; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--fg); font-size:var(--fs); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; line-height:1.8; }}
  header {{ position:sticky; top:0; z-index:20; background:var(--bg); border-bottom:1px solid var(--line); padding:10px 18px; display:flex; gap:12px; align-items:center; flex-wrap:wrap; }}
  header h1 {{ font-size:17px; margin:0; color:var(--accent); }}
  header .sub {{ color:var(--muted); font-size:12px; }}
  header .tools {{ margin-left:auto; display:flex; gap:8px; align-items:center; }}
  header input {{ padding:6px 10px; border:1px solid var(--line); border-radius:6px; background:var(--panel); color:var(--fg); font-size:13px; width:220px; }}
  header button {{ padding:6px 12px; border:1px solid var(--line); border-radius:6px; background:var(--panel); color:var(--fg); cursor:pointer; font-size:13px; }}
  header button:hover {{ border-color:var(--accent); color:var(--accent); }}
  .layout {{ display:flex; align-items:flex-start; }}
  nav {{ width:320px; flex:0 0 320px; position:sticky; top:56px; max-height:calc(100vh - 56px); overflow-y:auto; padding:12px; border-right:1px solid var(--line); font-size:13px; }}
  nav .ch {{ margin:2px 0 10px; }}
  nav .ch-link {{ display:block; font-weight:600; color:var(--fg); text-decoration:none; padding:3px 6px; border-radius:4px; }}
  nav .ch-link:hover {{ background:var(--panel); color:var(--accent); }}
  nav .secs {{ padding-left:10px; border-left:1px solid var(--line); margin-left:6px; }}
  nav .sec-link {{ display:block; color:var(--muted); text-decoration:none; padding:2px 6px; border-radius:4px; }}
  nav .sec-link:hover {{ background:var(--panel); color:var(--accent); }}
  main {{ flex:1; min-width:0; padding:20px 36px 80px; max-width:980px; }}
  .chapter h2 {{ font-size:22px; color:var(--accent); border-bottom:2px solid var(--line); padding-bottom:6px; margin:34px 0 16px; }}
  .card {{ border:1px solid var(--line); border-radius:10px; padding:16px 20px; margin:16px 0; background:var(--panel); }}
  .card h3 {{ margin:0 0 10px; font-size:17px; }}
  .card strong {{ color:var(--accent); }}
  .card code {{ background:var(--code-bg); padding:1px 5px; border-radius:4px; font-size:.92em; }}
  .card pre.code {{ background:var(--code-bg); border:1px solid var(--line); border-radius:8px; padding:10px 12px; overflow-x:auto; }}
  .card pre.code code {{ background:none; padding:0; }}
  table.grid {{ border-collapse:collapse; width:100%; margin:10px 0; font-size:.94em; }}
  table.grid th, table.grid td {{ border:1px solid var(--line); padding:6px 10px; text-align:left; }}
  table.grid th {{ background:var(--code-bg); font-weight:600; }}
  table.grid tr:hover td {{ background:var(--code-bg); }}
  blockquote {{ margin:10px 0; padding:8px 14px; border-left:3px solid var(--accent); background:var(--code-bg); border-radius:0 6px 6px 0; color:var(--muted); }}
  hr {{ border:none; border-top:1px solid var(--line); margin:24px 0; }}
  .hidden {{ display:none !important; }}
  #top {{ position:fixed; right:18px; bottom:18px; width:42px; height:42px; border-radius:50%; border:1px solid var(--line); background:var(--panel); color:var(--fg); cursor:pointer; font-size:18px; display:none; }}
  #progress {{ position:fixed; left:0; top:0; height:3px; background:var(--accent); width:0; z-index:30; }}
  @media (max-width:860px) {{ nav {{ display:none; }} main {{ padding:14px 16px 60px; }} }}
</style>
</head>
<body>
<div id="progress"></div>
<header>
  <h1>{html.escape(TITLE)}</h1>
  <span class="sub">有限资源 · 编号 · 类型约束 · 边界检查</span>
  <div class="tools">
    <input id="q" placeholder="搜索（如 帧槽、边界、冻结）">
    <button id="theme">深色</button>
    <button id="fs-up">A+</button>
    <button id="fs-down">A-</button>
  </div>
</header>
<div class="layout">
  <nav id="nav">{''.join(nav)}</nav>
  <main id="main">{''.join(main)}</main>
</div>
<button id="top" title="回到顶部">↑</button>
<script>
(function () {{
  var q=document.getElementById('q'),cards=document.querySelectorAll('.card'),links=document.querySelectorAll('.sec-link');
  q.addEventListener('input',function(){{
    var kw=this.value.trim().toLowerCase();
    for(var i=0;i<cards.length;i++){{var c=cards[i];var hit=kw===''||c.textContent.toLowerCase().indexOf(kw)>=0;c.classList.toggle('hidden',!hit);}}
    for(var j=0;j<links.length;j++){{var t=document.querySelector(links[j].getAttribute('href'));if(t&&t.classList.contains('hidden'))links[j].classList.add('hidden');else links[j].classList.remove('hidden');}}
  }});
  document.getElementById('theme').addEventListener('click',function(){{document.body.classList.toggle('dark');this.textContent=document.body.classList.contains('dark')?'浅色':'深色';}});
  var size=16,root=document.documentElement;
  document.getElementById('fs-up').addEventListener('click',function(){{size=Math.min(22,size+1);root.style.setProperty('--fs',size+'px');}});
  document.getElementById('fs-down').addEventListener('click',function(){{size=Math.max(12,size-1);root.style.setProperty('--fs',size+'px');}});
  var top=document.getElementById('top');
  window.addEventListener('scroll',function(){{var h=document.documentElement.scrollHeight-window.innerHeight;document.getElementById('progress').style.width=(h>0?window.scrollY/h*100:0)+'%';top.style.display=window.scrollY>400?'block':'none';}});
  top.addEventListener('click',function(){{window.scrollTo({{top:0,behavior:'smooth'}});}});
  window.onerror=function(m,u,l){{var d=document.createElement('div');d.style.cssText='position:fixed;bottom:0;left:0;right:0;background:#8b1a1a;color:#fff;padding:8px;font:12px monospace;z-index:99';d.textContent='JS 错误（内容仍可读）: '+m+' @'+l;document.body.appendChild(d);}};
}})();
</script>
</body>
</html>
"""

OUT.write_text(HTML, encoding="utf-8")
print("chapters:", len(chapters), "cards:", sum(len(c[1]) for c in chapters))
print("written:", OUT.stat().st_size, "bytes")
