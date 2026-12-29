"""Standalone HTML edition. All text is escaped and all article links are revalidated."""
from collections import Counter
from datetime import datetime
from html import escape

from archive import CST
from collect import canonical

STYLE = """
*{box-sizing:border-box}
body{max-width:820px;padding:26px 5%;margin:auto;background:#f8f9f6;color:#173537;
font:16px/1.75 'Segoe UI','Microsoft YaHei',sans-serif;overflow-wrap:anywhere}
header{border-top:5px solid #076357;padding:25px 0}
h1{font:700 32px/1.4 serif;margin:8px 0}
h2{font-size:18px;color:white;background:#0f524c;padding:8px 15px;border-radius:7px}
h3{font-size:19px;line-height:1.65;margin:5px 0 10px}
p{margin:5px 0}
small{display:block;color:#526967;font-size:13px}
a,b{color:#06675a;text-underline-offset:3px}
article{padding:16px 0;border-bottom:1px solid #d2dfd9;break-inside:avoid}
article p{font-size:15px}
footer{padding:34px 0}
nav{padding:2px 0 14px}
nav b{display:inline-block;padding-right:14px}
nav a{font-size:15px;line-height:1.6;text-decoration-color:#a3c5ba;display:inline}
nav p{margin-bottom:10px}
nav details{padding:9px 0;border-bottom:1px solid #deebe4}
summary{font-size:15px;color:#184d47;font-weight:650;cursor:pointer}
summary span{margin-left:14px;font-size:13px;color:#61736b;font-weight:400}
details p{padding-left:16px}
article:target,h3:target{background:#e6f3ec}
article small a{margin-right:8px}
h3{scroll-margin-top:80px}
.jump{display:grid;grid-template-columns:repeat(auto-fill,minmax(75px,1fr));gap:6px;margin:12px 0}
.jump a{border:1px solid #c8ded5;border-radius:7px;padding:6px 5px;text-align:center;text-decoration:none;background:white}
.jump small{font-size:12px}
.jump a:focus,.jump a:hover{border-color:#06675a;background:#edf6f1}
h2:target{background:#043b33;outline:3px solid #9acfc0}
.top{display:block;text-align:right;font-size:13px;margin-top:12px}
@media print{body{background:white;max-width:none;padding:0}h2{background:white;color:#16433b;border-bottom:1px solid;padding:0;break-after:avoid}article{break-inside:avoid}.index,.top{display:none}}
"""


def jump_index(items):
    days = Counter(r["day"] for r in items)
    if len(days)<2:
        if len(items)<25:
            return ""
        slots = {}
        counts = Counter()
        for row in items:
            hour = datetime.fromtimestamp(row["published"],CST).strftime("%H")
            slots.setdefault(hour,int(row["id"]))
            counts[hour] += 1
        if len(slots)<2:
            return ""
        links = "".join(f'<a href="#item-{i}">{hour} 时<small>{counts[hour]} 条</small></a>'
                        for hour,i in slots.items())
        return f'<nav class="index" aria-label="时段目录"><h2>按小时跳转</h2><div class="jump">{links}</div></nav>'
    months = {}
    for d,n in days.items():
        months.setdefault(d[:7],{})[d]=n
    parts=['<nav class="index" aria-label="日期目录"><h2>按日期跳转</h2>']
    for i,(month,dates) in enumerate(months.items()):
        parts.append(f'<details{" open" if i==0 or len(months)<=2 else ""}><summary>{escape(month)}'
                     f'<span>{sum(dates.values())} 条 · {len(dates)} 天</span></summary><div class="jump">')
        for d,n in dates.items():
            parts.append(f'<a href="#day-{escape(d)}">{escape(d[8:])} 日<small>{n} 条</small></a>')
        parts.append('</div></details>')
    return "".join(parts)+"</nav>"


def summary_nav(payload):
    if not payload.get("highlights"):
        return ""
    def jump(row):
        title=escape((row.get("intact") or row)["title"])
        return f'<a href="#item-{int(row["id"])}">{title}</a>'
    parts=['<nav aria-label="本期导航"><h2>本期焦点</h2>']
    for row in payload["highlights"]:
        parts.append(f'<p><b>{escape(row["focus"])}</b>{jump(row)}</p>')
    if payload.get("overview"):
        parts.append('<h2>国内外速览</h2><small>按领域展开代表报道。跨领域内容会重复计入。</small>')
        for group in payload["overview"]:
            parts.append(f'<details><summary>{escape(group["topic"])}')
            for cell in group["cells"]:
                parts.append(f'<span>{escape(cell["area"])} {cell["count"]} 条</span>')
            parts.append('</summary>')
            for cell in group["cells"]:
                text=jump(cell["lead"]) if cell["lead"] else "暂无收录"
                parts.append(f'<p><b>{escape(cell["area"])}</b>{text}</p>')
            parts.append('</details>')
    if payload.get("tracks"):
        parts.append('<h2>多日话题</h2><small>展开查看不同日期的代表标题。数量仅表示标题提及次数。</small>')
        for track in payload["tracks"]:
            parts.append(f'<details><summary>{escape(track["name"])}'
                         f'<span>{track["count"]} 条 · {track["days"]} 天</span></summary>')
            for point in track["points"]:
                parts.append(f'<p><b>{escape(point["from"])}</b>{jump(point["lead"])}</p>')
            parts.append('</details>')
    parts.append("</nav>")
    return "".join(parts)


def render(payload):
    mode = payload["mode"]
    filters = payload["filters"]
    names = payload["outlets"]
    info = {"day":"日报","week":"周报","month":"月报","archive":"历史档案"}[mode]
    if filters.get("only_saved") == "1":
        info = "我的收藏"
    title = "观澜 · "+info
    lang = {"zh":"中文频道","en":"英文频道"}.get(filters.get("lang"))
    sel = [filters.get("lens"),filters.get("topic"),filters.get("area"),lang,names.get(filters.get("source")),filters.get("q")]
    labels = "　/　".join(escape(s) for s in sel if s)
    interval = payload["day"] if mode=="day" else (
        " 至 ".join((payload["earliest"],payload["latest"])) if payload["count"] else "暂无内容")
    if mode in ("week","month"):
        interval = payload["start"]+" 至 "+payload["end"]
    finished = datetime.fromtimestamp(payload["finished"],CST).strftime("%Y-%m-%d %H:%M")
    out = [f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer"><title>{title}　{interval}</title><style>{STYLE}</style></head>
<body id="top"><header><b>{title}　/　离线阅读</b><h1>{interval}</h1><p>{labels}</p>
<small>共 {payload["count"]} 条报道，覆盖 {payload["coverage"]} 天。收录版本 #{payload["batch"]}，{finished} 更新。时间均为北京时间。</small>
<small>仅含收录的标题和短摘。分类由规则辅助生成，报道内容以原文为准。</small></header>"""]
    out.append(summary_nav(payload))
    out.append(jump_index(payload["items"]))
    last_day = None
    for row in payload["items"]:
        if row["day"] != last_day:
            if last_day:
                out.append('<a class="top" href="#top">回到页首 ↑</a>')
            last_day = row["day"]
            out.append(f'<h2 id="day-{escape(last_day)}">{escape(last_day)}</h2>')
        when = datetime.fromtimestamp(row["published"],CST).strftime("%H:%M")
        tags = " · ".join((*row["topics"],row["area"]))
        source_links = []
        for article in [row,*row["also"]]:
            name = escape(names[article["source"]])
            if article.get("language"):
                name += " 英文" if article["language"]=="en" else " 中文"
                source_links.append(escape(article["title"])+" · ")
            link = escape(canonical(article["url"]),quote=True)
            source_links.append(f'<a href="{link}" rel="noreferrer noopener" target="_blank">{name} ↗</a>')
        old = row.get("intact")
        previous = (f'<p>上次文字完整的版本 #{old["batch"]}　{escape(old["title"])} '
                    f'{escape(old["summary"])}</p>') if old else ""
        out.append(f'<article><small>{when}　{escape(tags)}　{escape(row["label"])}</small>'
                   f'<h3 id="item-{int(row["id"])}">{escape(row["title"])}</h3><p>{escape(row["summary"])}</p>'
                   f'{previous}'
                   f'<small>{"　".join(source_links)}</small></article>')
    out.append('<a class="top" href="#top">回到页首 ↑</a><footer><small>观澜　/　此文件可离线反复查看，打开来源链接需要联网。</small></footer></body></html>')
    return "".join(out).encode("utf-8")
