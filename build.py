#!/usr/bin/env python3
"""Build a dark-themed GitHub Pages site from daily market briefing markdown files."""
import os, re, glob, html, datetime

SRC_GLOB = os.path.expanduser(
    "~/Library/Application Support/Claude/local-agent-mode-sessions/**/outputs/*.md"
)
OUT = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR = os.path.join(OUT, "reports")

BRIEFING_RE = re.compile(r"(daily.market|daily_market|每日市场)", re.I)
DATE_RE = re.compile(r"(\d{4})[-_]?(\d{2})[-_]?(\d{2})")

# ----------------------------- markdown -> html -----------------------------

def inline(text):
    """Inline markdown: escape, then code/bold/italic/links."""
    out = []
    i = 0
    # protect inline code spans first
    parts = re.split(r"(`[^`]+`)", text)
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) >= 2:
            out.append("<code>" + html.escape(part[1:-1]) + "</code>")
        else:
            seg = html.escape(part)
            # links [text](url)
            seg = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
                         r'<a href="\2" target="_blank" rel="noopener">\1</a>', seg)
            # bold
            seg = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", seg)
            # italic (avoid touching ** already consumed)
            seg = re.sub(r"(?<![\*])\*([^*\n]+)\*(?![\*])", r"<em>\1</em>", seg)
            out.append(seg)
    return "".join(out)


def parse_table(rows):
    """rows: list of raw '| a | b |' lines, row[1] is the |---| separator."""
    def cells(line):
        line = line.strip()
        if line.startswith("|"):
            line = line[1:]
        if line.endswith("|"):
            line = line[:-1]
        return [c.strip() for c in line.split("|")]
    header = cells(rows[0])
    body = [cells(r) for r in rows[2:]]
    h = "".join(f"<th>{inline(c)}</th>" for c in header)
    out = [f"<div class='table-wrap'><table><thead><tr>{h}</tr></thead><tbody>"]
    for r in body:
        # pad/truncate to header width
        while len(r) < len(header):
            r.append("")
        tds = "".join(f"<td>{inline(c)}</td>" for c in r[:len(header)])
        out.append(f"<tr>{tds}</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def is_table_sep(line):
    return bool(re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", line)) and "-" in line


def md_to_html(md):
    lines = md.split("\n")
    html_parts = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # blank
        if not stripped:
            i += 1
            continue

        # horizontal rule (not a table sep)
        if re.match(r"^\s*---+\s*$", line):
            html_parts.append("<hr/>")
            i += 1
            continue

        # heading
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            html_parts.append(f"<h{level}>{inline(m.group(2).strip())}</h{level}>")
            i += 1
            continue

        # table: current line has |, next line is separator
        if "|" in line and i + 1 < n and is_table_sep(lines[i + 1]):
            rows = [line, lines[i + 1]]
            i += 2
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append(lines[i])
                i += 1
            html_parts.append(parse_table(rows))
            continue

        # blockquote (consecutive > lines)
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            html_parts.append("<blockquote>" + inline("<br>".join(buf)) + "</blockquote>")
            continue

        # ordered list
        if re.match(r"^\s*\d+\.\s+", line):
            buf = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item = re.sub(r"^\s*\d+\.\s+", "", lines[i])
                buf.append(f"<li>{inline(item)}</li>")
                i += 1
            html_parts.append("<ol>" + "".join(buf) + "</ol>")
            continue

        # unordered list (with simple nesting)
        if re.match(r"^\s*[-*]\s+", line):
            html_parts.append(parse_list(lines, i))
            # advance past list
            while i < n and (re.match(r"^\s*[-*]\s+", lines[i]) or
                             (lines[i].strip() == "" and i + 1 < n and re.match(r"^\s*[-*]\s+", lines[i+1]))):
                i += 1
            continue

        # paragraph (gather until blank / block start)
        buf = [stripped]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^\s*(#{1,6}\s|>|[-*]\s|\d+\.\s|---+\s*$)", lines[i]) and "|" not in lines[i]:
            buf.append(lines[i].strip())
            i += 1
        html_parts.append("<p>" + inline(" ".join(buf)) + "</p>")
    return "\n".join(html_parts)


def parse_list(lines, start):
    """Parse an unordered list with one level of nesting based on indentation."""
    i = start
    n = len(lines)
    items = []  # (indent, html_content)
    while i < n and re.match(r"^(\s*)[-*]\s+", lines[i]):
        m = re.match(r"^(\s*)[-*]\s+(.*)$", lines[i])
        indent = len(m.group(1))
        items.append((indent, inline(m.group(2))))
        i += 1
    # build nested structure (2 levels max)
    out = ["<ul>"]
    base = min(ind for ind, _ in items)
    j = 0
    while j < len(items):
        ind, content = items[j]
        if ind == base:
            # look ahead for children
            children = []
            k = j + 1
            while k < len(items) and items[k][0] > base:
                children.append(items[k][1])
                k += 1
            if children:
                out.append(f"<li>{content}<ul>" + "".join(f"<li>{c}</li>" for c in children) + "</ul></li>")
                j = k
            else:
                out.append(f"<li>{content}</li>")
                j += 1
        else:
            out.append(f"<li>{content}</li>")
            j += 1
    out.append("</ul>")
    return "".join(out)

# ----------------------------- collect files -----------------------------

def find_briefings():
    seen = {}  # date -> (path, mtime)
    for path in glob.glob(SRC_GLOB, recursive=True):
        base = os.path.basename(path)
        if not BRIEFING_RE.search(base):
            continue
        m = DATE_RE.search(base)
        if not m:
            continue
        date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        mtime = os.path.getmtime(path)
        # keep newest mtime per date
        if date not in seen or mtime > seen[date][1]:
            seen[date] = (path, mtime)
    return dict(sorted(seen.items(), reverse=True))

# ----------------------------- templates -----------------------------

CSS = """
:root{
  --bg:#0a0e14; --bg2:#11161f; --card:#151b26; --border:#222b3a;
  --fg:#d7dde6; --muted:#8a94a6; --accent:#5ee6c4; --accent2:#7aa2ff;
  --up:#3ddc97; --down:#ff6b6b; --warn:#ffcc66;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0; background:linear-gradient(180deg,#080b10,#0a0e14 240px);
  color:var(--fg); line-height:1.7;
  font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans CJK SC",Segoe UI,Roboto,Helvetica,Arial,sans-serif;
  -webkit-font-smoothing:antialiased;
}
.wrap{max-width:920px; margin:0 auto; padding:0 18px 80px}
header.site{padding:38px 0 14px; border-bottom:1px solid var(--border); margin-bottom:26px}
.brand{display:flex; align-items:center; gap:12px; flex-wrap:wrap}
.logo{font-size:26px}
h1.title{font-size:25px; margin:0; letter-spacing:.3px;
  background:linear-gradient(90deg,var(--accent),var(--accent2));
  -webkit-background-clip:text; background-clip:text; color:transparent; font-weight:800}
.sub{color:var(--muted); font-size:13.5px; margin-top:6px}
a{color:var(--accent2); text-decoration:none}
a:hover{text-decoration:underline}

/* article */
article h1{font-size:24px; line-height:1.4; margin:.2em 0 .5em; font-weight:800;
  background:linear-gradient(90deg,#eaf2ff,var(--accent)); -webkit-background-clip:text; background-clip:text; color:transparent}
article h2{font-size:20px; margin:1.7em 0 .7em; padding-left:12px; border-left:3px solid var(--accent);
  color:#eaf2ff; font-weight:700}
article h3{font-size:16.5px; margin:1.4em 0 .5em; color:var(--accent); font-weight:700}
article p{margin:.7em 0}
article em{color:var(--muted); font-style:normal; font-size:13.5px}
article strong{color:#fff}
hr{border:0; border-top:1px solid var(--border); margin:1.8em 0}
code{background:#0c1119; border:1px solid var(--border); padding:.1em .4em; border-radius:5px;
  font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.88em; color:var(--accent)}
blockquote{margin:1em 0; padding:12px 16px; background:var(--bg2); border-left:3px solid var(--accent2);
  border-radius:0 8px 8px 0; color:#c2cbd9; font-size:14px}
ul,ol{padding-left:1.3em; margin:.6em 0}
li{margin:.32em 0}
li ul{margin:.3em 0}

/* tables */
.table-wrap{overflow-x:auto; margin:1.1em 0; border:1px solid var(--border); border-radius:10px}
table{border-collapse:collapse; width:100%; font-size:13.5px; min-width:420px}
thead th{background:#1a2230; color:#eaf2ff; text-align:left; font-weight:700; white-space:nowrap}
th,td{padding:9px 13px; border-bottom:1px solid var(--border)}
tbody tr:nth-child(even){background:rgba(255,255,255,.018)}
tbody tr:hover{background:rgba(94,230,196,.06)}
td:first-child{font-weight:600; color:#eef3fa}

/* index cards */
.cards{display:grid; gap:14px; grid-template-columns:repeat(auto-fill,minmax(230px,1fr))}
.card{display:block; background:var(--card); border:1px solid var(--border); border-radius:14px;
  padding:18px 18px 16px; transition:.18s; position:relative; overflow:hidden}
.card:hover{border-color:var(--accent); transform:translateY(-2px); text-decoration:none;
  box-shadow:0 8px 28px rgba(0,0,0,.35)}
.card .date{font-size:18px; font-weight:800; color:#eaf2ff}
.card .dow{font-size:12.5px; color:var(--muted); margin-top:3px}
.card .tag{display:inline-block; margin-top:12px; font-size:11.5px; color:var(--accent);
  border:1px solid var(--border); padding:3px 9px; border-radius:999px}
.card.latest{border-color:var(--accent)}
.card.latest .flag{position:absolute; top:0; right:0; background:var(--accent); color:#04140f;
  font-size:10.5px; font-weight:800; padding:3px 10px; border-bottom-left-radius:10px; letter-spacing:.5px}
.count{color:var(--muted); font-size:13px; margin:6px 0 22px}

/* back link / footer */
.toolbar{display:flex; justify-content:space-between; align-items:center; margin-bottom:18px; flex-wrap:wrap; gap:10px}
.btn{font-size:13px; color:var(--fg); background:var(--card); border:1px solid var(--border);
  padding:7px 14px; border-radius:9px}
.btn:hover{border-color:var(--accent2); text-decoration:none}
footer.site{margin-top:50px; padding-top:20px; border-top:1px solid var(--border); color:var(--muted); font-size:12.5px; text-align:center}
@media(max-width:560px){
  .wrap{padding:0 13px 60px}
  article h1{font-size:20px} article h2{font-size:17.5px}
  h1.title{font-size:21px}
}
"""

DOW_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

def page(title, body, css_path="style.css"):
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<meta name="color-scheme" content="dark"/>
<title>{html.escape(title)}</title>
<link rel="stylesheet" href="{css_path}"/>
</head>
<body>
<div class="wrap">
{body}
</div>
</body>
</html>"""


def report_page(date, content_html):
    try:
        d = datetime.date.fromisoformat(date)
        dow = DOW_CN[d.weekday()]
    except Exception:
        dow = ""
    header = f"""<header class="site">
  <div class="brand"><span class="logo">📈</span><h1 class="title">每日市场简报</h1></div>
  <div class="sub">{date} · {dow}</div>
</header>
<div class="toolbar"><a class="btn" href="index.html">← 返回首页</a><span class="sub">ByReal · Market Intelligence</span></div>
<article>
{content_html}
</article>
<footer class="site">每日市场简报 · 数据仅供参考，非投资建议 · 自动生成</footer>"""
    return page(f"市场简报 {date}", header, css_path="../style.css")


def index_page(entries):
    cards = []
    for idx, (date, _) in enumerate(entries):
        try:
            d = datetime.date.fromisoformat(date)
            dow = DOW_CN[d.weekday()]
            pretty = d.strftime("%Y年%m月%d日")
        except Exception:
            dow, pretty = "", date
        latest = " latest" if idx == 0 else ""
        flag = '<span class="flag">最新</span>' if idx == 0 else ""
        cards.append(f"""<a class="card{latest}" href="reports/{date}.html">{flag}
    <div class="date">{pretty}</div>
    <div class="dow">{dow}</div>
    <span class="tag">美股 · Crypto · Solana</span>
  </a>""")
    body = f"""<header class="site">
  <div class="brand"><span class="logo">📈</span><h1 class="title">每日市场简报</h1></div>
  <div class="sub">美股 · Crypto · Solana 生态 · AI 周期观察 — 服务对象：ByReal PM Stan</div>
</header>
<div class="count">共 {len(entries)} 期报告</div>
<div class="cards">
{''.join(cards)}
</div>
<footer class="site">每日市场简报 · 数据仅供参考，非投资建议 · 自动生成</footer>"""
    return page("每日市场简报 · 首页", body)


# ----------------------------- main -----------------------------

def main():
    os.makedirs(REPORTS_DIR, exist_ok=True)
    with open(os.path.join(OUT, "style.css"), "w") as f:
        f.write(CSS)
    briefings = find_briefings()
    entries = list(briefings.items())
    for date, (path, _) in entries:
        with open(path, encoding="utf-8") as f:
            md = f.read()
        content = md_to_html(md)
        with open(os.path.join(REPORTS_DIR, f"{date}.html"), "w", encoding="utf-8") as f:
            f.write(report_page(date, content))
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_page(entries))
    print(f"Built {len(entries)} reports + index.html")
    for date, _ in entries:
        print("  ", date)


if __name__ == "__main__":
    main()
