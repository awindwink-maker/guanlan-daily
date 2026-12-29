"""One query contract for reading, replaying and exporting a period."""
from collections import Counter
from itertools import groupby
from datetime import date, datetime, timedelta
import re
import time

from archive import AREAS, CST, TOPICS, bounds, local_day
from sources import BY_KEY, FEEDS, AI, POL, SHOP, TECH, ECON, LENSES, matches

PAGE_SIZE = 24
TOPIC_MATCH = {"AI": AI, "政治": POL, "电商": SHOP, "科技": TECH, "经济": ECON}
LEAD_ORDER = TOPICS
CHANGE = re.compile(r"发布|启动|出台|实施|生效|落地|上线|调整|开放|批准|宣布|首个|开源|升级|开始|通过|新增|推出|下调|上调|取消|进展|暂停|回应|完成|限制|扩大|签署|正式|试点|首次|增长|通报|launch|announc|introduc|approv|rolls out|release|expand|update|now available",re.I)
TENTATIVE = re.compile(r"消息称|据悉|传闻|知情人士|爆料|网传|有望|预计|或将|拟于|接近人士|据报|可能会|或于|rumou?r|\breportedly\b|\bcould\b",re.I)
OPINION = re.compile(r"观察|评论|解读|年终|盘点|观点|闪评|分析师|为什么|展望|how to|lessons|^why |^opinion|预测|解析",re.I)
PENDING = re.compile(r"网传|知情人士|传闻|拟(?:推|售|出|上|与|于|向|对|将|收|调|开|改|增|发|实施|规定|监管)|消息称|据悉|或将|有消息|据报|传出|公示期间|征求意见|\breportedly\b|is considering|is expected to|may soon|could soon",re.I)
TERMS = ("人工智能","AI","OpenAI","Claude","ChatGPT","Gemini","DeepSeek","智能体","大模型",
         "机器人","算力","开源","芯片","半导体","英伟达","摩尔线程","智能驾驶","自动驾驶","微软",
         "谷歌","华为","苹果","特斯拉","跨境电商","物流","淘宝","京东","拼多多","亚马逊",
         "美团","抖音","商家","关税","国务院","外交部","选举","欧盟","联合国","美国","日本",
         "中东","俄罗斯","乌克兰","古巴","国际贸易","卫星","航天","出口管制","无人机","新能源")
TERMS_LOWER = [(t,t.lower()) for t in TERMS if t!="AI"]
HEADLINE_NAMES = re.compile("摩尔线程|英伟达|腾讯|阿里巴巴|字节跳动|亚马逊|京东|淘宝|拼多多|美团|"
                            "抖音|华为|苹果公司|微软|谷歌|特斯拉|马斯克|OpenAI|Anthropic|"
                            "DeepSeek|ChatGPT|Gemini|Claude|Shopify|TikTok|Temu",re.I)
FOLLOW = (
    ("OpenAI","Claude","ChatGPT","Gemini","DeepSeek","智能体","大模型","人工智能"),
    ("拼多多","京东","亚马逊","淘宝","Temu","TikTok Shop","抖音","美团","跨境电商","Shopify"),
    ("国务院","外交部","联合国","欧盟","选举","中东","俄罗斯","乌克兰","古巴"),
    ("芯片","半导体","英伟达","机器人","智能驾驶","航天","华为","特斯拉","算力"),
    ("关税","物流","快递","消费品","零售","进出口","生产资料","汇率","美联储"),
)
SEARCH_KEYS = {"mode","day","batch","q","area","topic","source","only_saved","page","order","month","lens","lang"}
LATEST = """r.batch=(SELECT max(v.batch) FROM revision v
                     WHERE v.article=r.article AND v.batch<=?) AND r.topics<>''"""
# Same publisher, same slug and same China-local date only. Raw titles, timestamps,
# URLs and independent revisions of both official language editions stay in the archive.
GROUP_KEY = """CASE WHEN a.source='oa-zh' AND a.url LIKE 'https://openai.com/zh-Hans-CN/%'
                    THEN replace(a.url,'https://openai.com/zh-Hans-CN/','https://openai.com/')
                    WHEN a.source='openai' AND a.url LIKE 'https://openai.com/%' THEN a.url
                    ELSE r.signature END"""
SELECT = f"""SELECT r.article AS id,r.batch,r.published,r.day,r.title,r.summary,r.topics,
            r.area,{GROUP_KEY} AS signature,a.url,a.source,a.first_batch,COALESCE(k.saved,0) AS saved
            FROM revision r JOIN article a ON r.article=a.id
            LEFT JOIN bookmark k ON k.article=r.article WHERE """


def as_date(text):
    result = date.fromisoformat(text)
    if not 1971 <= result.year <= 9997 or result.isoformat() != text:
        raise ValueError("日期无效")
    return result


def current(con):
    return con.execute("SELECT coalesce(max(id),0) FROM batch").fetchone()[0]


def snapshot(con, raw):
    value = int(raw or 0)
    if not value:
        return current(con)
    if not con.execute("SELECT 1 FROM batch WHERE id=?", (value,)).fetchone():
        raise ValueError("该版本不存在")
    return value


def describe(row):
    d = dict(row)
    d.pop("signature", None)
    d["topics"] = d["topics"].split("|")
    d["saved"] = bool(d["saved"])
    title = d["title"]
    if TENTATIVE.search(title) or PENDING.search(title + " " + d["summary"][:95]):
        d["label"] = "尚待确认"
    elif OPINION.search(title) or BY_KEY[d["source"]].kind == "专栏" or (
            d["source"].startswith("cw-") and "/article/" in d["url"]):
        d["label"] = "观点与分析"
    else:
        d["label"] = ""
    return d


def query(con, params, batch, first, after):
    sql = SELECT + LATEST + " AND r.day>=? AND r.day<?"
    args = [batch, first.isoformat(), after.isoformat()]
    for key, possible, column in (("area", AREAS, "r.area"),("source", BY_KEY, "a.source")):
        value = params.get(key)
        if value:
            if value not in possible:
                raise ValueError("筛选项无效")
            sql += " AND " + column + "=?"
            args.append(value)
    if params.get("only_saved") == "1":
        sql += " AND k.saved=1"
    if lang := params.get("lang"):
        if lang not in ("zh","en"):
            raise ValueError("语种无效")
        keys = [s.key for s in FEEDS if s.lang==lang]
        sql += " AND a.source IN (" + ",".join("?" for _ in keys) + ")"
        args.extend(keys)
    q = params.get("q","").strip()
    if len(q) > 100:
        raise ValueError("搜索词超过 100 字")
    for word in q.split()[:8]:
        keys = [s.key for s in FEEDS if word.lower() in s.name.lower()]
        sql += """ AND (instr(lower(r.title || ' ' || r.summary),?)
                    OR ((instr(r.title,'�') OR instr(r.summary,'�')) AND
                       instr((SELECT lower(t.title || ' ' || t.summary) FROM revision t
                              WHERE t.article=r.article AND t.batch<r.batch AND t.published=r.published
                                AND instr(t.title,'�')=0 AND instr(t.summary,'�')=0
                              ORDER BY t.batch DESC LIMIT 1),?))"""
        args += [word.lower(),word.lower()]
        if keys:
            sql += " OR a.source IN (" + ",".join("?" for _ in keys) + ")"
            args.extend(keys)
        sql += ")"
    sql += " ORDER BY r.day " + ("ASC" if params.get("order")=="old" else "DESC") + ",r.published DESC,r.article DESC"
    return con.execute(sql, args)


def rank(item, topic, first, after, today):
    title = item["title"]
    source = BY_KEY[item["source"]]
    score = 0
    score += 5 if TOPIC_MATCH[topic].search(title) else 0
    score += 5 if CHANGE.search(title) else 0
    score += 2 if source.category == topic else 0
    score += 6 if source.lang == "zh" else 0
    score += 2 if source.kind in ("官方","机构") else 0
    score += 2 if 12 <= len(title) <= 42 else 0
    score += 1 if len(item["summary"]) >= 24 else 0
    score -= 6 if item["label"] else 0
    score -= 9 if re.search(r"^.{0,5}(?:晨报|早报|晚报|早知道|早新闻|早参)|�|恒生科技指数|涨幅扩大|跌幅扩大|开盘涨|开盘跌",title) else 0
    score -= 5 if re.search(r"反驳|感叹|认为|直言|预测|预言|看好|喊话|嘲讽|传言|爆料|竟然|销量翻倍",title) else 0
    score -= 3 if re.search(r"[！!?？]|诉讼|调查|受审|股东|紧急|震惊|数码|预热|倒计时|首秀|谣传|入股",title) else 0
    score -= 3 if re.search(r"宏观|降价|新股|官宣|联名|净利|同比|融资|回购|投行|获奖",title) else 0
    score += 2 if item["area"] == "国际" and topic == "政治" else 0
    score += 2 if re.search(r"平台|商家|跨境|零售|物流|卖家|上线|规则|客服|佣金",title) and topic=="电商" else 0
    days = (min(today,after-timedelta(days=1)) - date.fromisoformat(item["day"])).days
    score -= max(0,days)*3 / max(1,(after-first).days)
    return (score, item["published"], -item["id"])


def title_parts(row):
    clean = re.sub(r"[\W_]+","",row["title"].casefold())
    return {clean[i:i+5] for i in range(len(clean)-4)}


def different_headline(candidates,weight,picked,*,fallback=False):
    """Prefer a distinct headline. This affects recommendations only, never archival counts."""
    if not candidates:
        return None
    names = {m.casefold() for row in picked for m in HEADLINE_NAMES.findall(row["title"])}
    def adjusted(row):
        score,*rest=weight(row)
        if names and any(m.casefold() in names for m in HEADLINE_NAMES.findall(row["title"])):
            score-=5
        return (score,*rest)
    ordered = sorted(candidates,key=adjusted,reverse=True)
    seen = {row["id"] for row in picked}
    phrases = [title_parts(row) for row in picked]
    for row in ordered:
        if row["id"] in seen:
            continue
        parts = title_parts(row)
        if not any(len(parts & prev) >= max(5,0.45*min(len(parts),len(prev))) for prev in phrases):
            return row
    return ordered[0] if fallback else None


def highlights(rows, active, first, after, today):
    if not rows:
        return []
    result, used, outlets = [], set(), set()
    order = [active]*4 if active else LEAD_ORDER
    for topic in order:
        if len(result) == 4:
            break
        candidates = [r for r in rows if topic in r["topics"] and r["id"] not in used]
        if not candidates:
            continue
        def weight(row):
            base, moment, key = rank(row,topic,first,after,today)
            if row["source"] in outlets:
                base -= 4
            if len(result) >= 2 and all(item["area"] == row["area"] for item in result):
                base -= 5
            if any(item["title"][:5] == row["title"][:5] for item in result):
                base -= 7
            return base, moment, key
        best = different_headline(candidates,weight,result)
        if not best:
            continue
        result.append(dict(best, focus=topic))
        outlets.add(best["source"])
        used.add(best["id"])
    return result


def overview(rows,first,after,today):
    """One domestic and international selection per topic, from the same publication window."""
    chosen, pairs = [], []
    for topic in TOPICS:
        cells = []
        for area in AREAS:
            candidates = [r for r in rows if r["area"]==area and topic in r["topics"]]
            def weight(row):
                return rank(row,topic,first,after,today)
            lead = different_headline(candidates,weight,chosen,fallback=True)
            if lead:
                chosen.append(lead)
            cells.append(dict(area=area,count=len(candidates),lead=lead))
        pairs.append(dict(topic=topic,cells=cells))
    return pairs


def timeline(rows, start, end, today, active):
    """One representative headline per day (week) or calendar segment (month)."""
    out = []
    per = 1 if (end-start).days == 7 else 7
    while start < end and start <= today:
        next_day = min(start + timedelta(days=per),end)
        if per == 7 and (end-next_day).days < 4:
            next_day = end
        subset = [r for r in rows if start.isoformat() <= r["day"] < next_day.isoformat()]
        lead = None
        if subset:
            def score(r):
                return max(rank(r, topic, start, next_day, today) for topic in ([active] if active else r["topics"]))
            lead = max(subset,key=score)
        out.append({"from":str(start),"to":str(min(today,next_day-timedelta(days=1))),
                    "count":len(subset),"lead":lead})
        start = next_day
    return out


def merge_day(group):
    seen, rows = {}, []
    for row in group:
        key = row["signature"]
        if key in seen:
            primary = seen[key]
            secondary = row
            other = row["topics"].split("|")
            bilingual = {primary["source"],row["source"]} == {"openai","oa-zh"}
            if bilingual and row["source"] == "oa-zh":
                secondary = primary.copy()
                other = secondary["topics"]
                primary.update(describe(row),bookmark_id=row["id"])
            alt = dict(id=secondary["id"], source=secondary["source"], url=secondary["url"])
            if bilingual:
                alt.update(title=secondary["title"],summary=secondary["summary"],language="en")
                primary["bilingual"] = True
            primary["also"].append(alt)
            for tag in other:
                if tag not in primary["topics"]:
                    primary["topics"].append(tag)
            if secondary["saved"] and not primary["saved"]:
                primary["saved"] = True
                primary["bookmark_id"] = secondary["id"]
            continue
        item = describe(row)
        item.update(also=[],bookmark_id=item["id"])
        seen[key] = item
        rows.append(item)
    return rows


def milestone_score(row):
    return not row["label"], bool(CHANGE.search(row["title"])), row["published"]


def milestones(rows):
    """Chronological sample from distinct publication dates for cross-period searches."""
    by_day = {r["day"]:r for r in rows}
    dates = sorted(by_day)
    if len(dates) < 2:
        return []
    indices = sorted({round(i*(len(dates)-1)/3) for i in range(4)})
    return [{"from":dates[i],"to":dates[i],"count":1,"lead":by_day[dates[i]]} for i in indices]


def tracks(rows):
    """Follow a recurring name across calendar dates, without inferring a common event."""
    groups = {name:{} for lane in FOLLOW for name in lane}
    tokens = [(key,key.casefold()) for key in groups]
    for row in rows:
        title = row["title"].casefold()
        for name,token in tokens:
            if token in title:
                groups[name].setdefault(row["day"],[]).append(row)
    priority = {k:(len(by_day),sum(map(len,by_day.values()))) for k,by_day in groups.items()
                if len(by_day)>=2}
    chosen = []
    for lane in FOLLOW:
        candidates = [k for k in lane if k in priority]
        if candidates:
            chosen.append(max(candidates,key=priority.get))
    others = sorted((k for k in priority if k not in chosen),key=priority.get,reverse=True)
    def useful(row):
        src = BY_KEY[row["source"]]
        return (not row["label"],src.lang=="zh",src.kind=="官方",
                bool(CHANGE.search(row["title"])),row["published"],-row["id"])
    result = []
    for name in (chosen+others)[:9]:
        by_day = groups[name]
        samples = milestones([max(day,key=useful) for day in by_day.values()])
        for sample in samples:
            sample["count"] = len(by_day[sample["from"]])
        days, total = priority[name]
        result.append(dict(name=name,count=total,days=days,points=samples))
    return result


def attach_reading_notes(con,items,batch):
    """Attach only evidence already present in this snapshot. Never change source fields."""
    base, chinese = "https://openai.com/", "https://openai.com/zh-Hans-CN/"
    for item in items:
        if not item:
            continue
        if "\ufffd" in item["title"] + item["summary"]:
            item["label"] = "文字异常"
            if "intact" not in item:
                old = con.execute("""SELECT title,summary,batch FROM revision
                    WHERE article=? AND batch<? AND published=?
                      AND instr(title,'�')=0 AND instr(summary,'�')=0
                    ORDER BY batch DESC LIMIT 1""",
                    (item["id"],item["batch"],item["published"])).fetchone()
                item["intact"] = dict(old) if old else None
        if item.get("bilingual") or item["source"] not in ("openai","oa-zh"):
            continue
        if item["source"] == "oa-zh":
            target, language = item["url"].replace(chinese,base,1),"openai"
        else:
            target, language = item["url"].replace(base,chinese,1),"oa-zh"
        peer = con.execute("""SELECT r.article AS id,a.source,a.url,r.title,r.summary FROM article a
            JOIN revision r ON r.article=a.id
            WHERE a.url=? AND a.source=? AND r.day=? AND """+LATEST,
            (target,language,item["day"],batch)).fetchone()
        if peer:
            item["also"] = [*item["also"],dict(peer,language=BY_KEY[language].lang)]
            item["bilingual"] = True


def readings(con, params, *, export=False, archive_days=False):
    if set(params)-SEARCH_KEYS:
        raise ValueError("查询参数有误")
    batch = snapshot(con, params.get("batch"))
    today = local_day(time.time())
    day = as_date(params.get("day") or str(today))
    mode = params.get("mode","day")
    topic = params.get("topic","")
    lens = params.get("lens","")
    if lens and lens not in LENSES:
        raise ValueError("专题无效")
    if topic and topic not in TOPICS:
        raise ValueError("主题无效")
    first, after = bounds(mode, day)
    archive = mode == "archive"
    oldest = params.get("order") == "old"
    target = max(1,int(params.get("page","1")))
    begin = (target-1)*PAGE_SIZE
    # 浏览档案仅保留当前页和每天的代表项。导出及非档案周期需要完整结果。
    buffered = not archive or export
    rows, visible, representatives = [], [], []
    keywords, counts, digits, months = Counter(), Counter(), Counter(), Counter()
    distinct = set()
    count = all_count = 0
    results = query(con, params, batch, first, after)
    for ymd, group in groupby(results, key=lambda r:r["day"]):
        edition = merge_day(group)
        if lens:
            edition = [item for item in edition if matches(lens,item)]
        all_count += len(edition)
        if oldest:
            edition.reverse()
        matched = []
        for item in edition:
            counts.update(item["topics"])
            if topic and topic not in item["topics"]:
                continue
            distinct.add(item["source"])
            if not export:
                title = item["title"].lower()
                keywords.update(term for term,lower in TERMS_LOWER if term != topic and lower in title)
            matched.append(item)
        if not matched:
            continue
        if not buffered and (params.get("q") or lens):
            representatives.append(max(matched,key=milestone_score))
        lo,hi = max(0,begin-count),min(len(matched),begin+PAGE_SIZE-count)
        if not export and lo < hi:
            visible.extend(matched[lo:hi])
        count += len(matched)
        digits[ymd] = len(matched)
        months[ymd[:7]] += len(matched)
        if buffered:
            rows.extend(matched)
    pages = max(1,(count+PAGE_SIZE-1)//PAGE_SIZE)
    if not export and target>pages:
        return readings(con,dict(params,page=str(pages),batch=str(batch)))
    page = min(pages,target)
    if archive:
        prev = following = None
    else:
        prev = str(first - timedelta(days=1))
        following = str(after) if after <= today else None
    info = dict(mode=mode, day=str(day), today=str(today), start=str(first), end=str(after-timedelta(days=1)),
                prev=prev, next=following, batch=batch, count=count, counts=dict(counts), total=all_count,
                sources=len(distinct), page=page, pages=pages, coverage=len(digits),
                earliest=min(digits,default=None), latest=max(digits,default=None), lens=lens)
    through = today
    if batch:
        completed = con.execute("SELECT finished FROM batch WHERE id=?",(batch,)).fetchone()[0]
        through = min(today,local_day(completed))
    leads = [] if archive else highlights(rows,topic,first,after,through)
    narrowed = any(params.get(k) for k in ("q","topic","area","source","only_saved","lens","lang"))
    pairs = [] if archive or narrowed else overview(rows,first,after,through)
    if pairs:
        attach_reading_notes(con,[c["lead"] for p in pairs for c in p["cells"]],batch)
    info["overview"] = pairs
    history = timeline(rows, first, after, through, topic) if mode in ("week","month") else []
    trails = tracks(rows) if mode in ("week","month") else []
    if export:
        attach_reading_notes(con,rows+leads,batch)
        return dict(info,items=rows,highlights=leads,timeline=history,tracks=trails)
    if archive and (params.get("q") or lens):
        history = milestones(representatives)
    attach_reading_notes(con,visible+leads+[t["lead"] for t in history]
                         +[p["lead"] for trail in trails for p in trail["points"]],batch)
    month = as_date(params.get("month") or str(day))
    a,b = bounds("month",month)
    cal = dict(con.execute(f"""SELECT r.day, count(distinct {GROUP_KEY}) FROM revision r
                JOIN article a ON a.id=r.article WHERE """ + LATEST +
                " AND r.day>=? AND r.day<? GROUP BY r.day", (batch,str(a),str(b))))
    return dict(info,items=visible,
                highlights=leads, timeline=history, tracks=trails, calendar=cal, month=str(a),
                terms=keywords.most_common(8),months=months,days={} if archive and not archive_days else dict(digits))


def versions(con, before, day=""):
    if not 0 < before < 2**63:
        raise ValueError("版本编号无效")
    clause, args = "",[before]
    if day:
        date_key = as_date(day)
        start = int(datetime.combine(date_key,datetime.min.time(),CST).timestamp())
        clause = "AND b.finished>=? AND b.finished<?"
        args.extend([start,start+86400])
    rows = [dict(r) for r in con.execute(f"""SELECT b.*,
        (SELECT count(*) FROM receipt WHERE batch=b.id AND outcome!='error') AS available,
        (SELECT count(*) FROM receipt WHERE batch=b.id) AS total
        FROM batch b WHERE b.id<? {clause} ORDER BY b.id DESC LIMIT 41""", args)]
    if len(rows)>40:
        rows.pop()
        rows[-1]["has_more"]=True
    return rows


CHANGE_FIELDS = ("title","summary","published","topics","area")


def changes(con,params):
    """The change log counts stored links, not events or collapsed language editions."""
    if set(params)-{"batch","section","page","article"}:
        raise ValueError("变更参数无效")
    batch = snapshot(con,params.get("batch"))
    if not batch:
        raise ValueError("尚未收录")
    article = int(params.get("article",0))
    if article < 0 or article >= 2**63:
        raise ValueError("报道编号无效")
    page = int(params.get("page",1))
    if not 1 <= page <= 1_000_000:
        raise ValueError("页码无效")
    info = dict(con.execute("SELECT * FROM batch WHERE id=?", (batch,)).fetchone())
    info["prev"] = con.execute("SELECT MAX(id) FROM batch WHERE id<?",(batch,)).fetchone()[0]
    info["next"] = con.execute("SELECT MIN(id) FROM batch WHERE id>?",(batch,)).fetchone()[0]
    scope = "r.article=? AND r.batch<=?" if article else "r.batch=?"
    args = (article,batch) if article else (batch,)
    cursor = con.execute(f"""SELECT r.article AS id, r.title, r.summary, r.area, r.topics,
        r.published,r.day,r.batch,a.url,a.source,b.finished,a.first_batch
        FROM revision r JOIN article a ON a.id=r.article JOIN batch b ON b.id=r.batch
        WHERE {scope} ORDER BY r.batch DESC,r.published DESC,r.article DESC""",args)
    kinds = ("all",) if article else ("new","content","locale","labels","quality")
    section = params.get("section") or kinds[0]
    if section not in kinds:
        raise ValueError("变更栏目无效")
    totals = dict.fromkeys(kinds,0)
    items = []
    size = 15
    for row in cursor:
        previous = None
        touched = []
        kind = "new"
        if row["first_batch"] < row["batch"]:
            previous = dict(con.execute("""SELECT title,summary,published,topics,area,batch,b.finished
                FROM revision r JOIN batch b ON b.id=r.batch
                WHERE r.article=? AND r.batch<? ORDER BY r.batch DESC LIMIT 1""",
                (row["id"], row["batch"])).fetchone())
            touched = [k for k in CHANGE_FIELDS if previous[k]!=row[k]]
            kind = "content" if set(touched)&{"title","summary","published"} else "labels"
            if any(k in touched and "\ufffd" in row[k]+previous[k] for k in ("title","summary")):
                kind = "quality"
        elif row["source"]=="oa-zh":
            en = row["url"].replace("https://openai.com/zh-Hans-CN/","https://openai.com/",1)
            if con.execute("""SELECT 1 FROM article a JOIN revision r ON r.article=a.id
                    WHERE a.url=? AND a.source='openai' AND r.day=? AND """+LATEST,
                    (en,row["day"],row["batch"])).fetchone():
                kind = "locale"
        if "\ufffd" in row["title"]+row["summary"]:
            kind = "quality"
        bucket = "all" if article else kind
        totals[bucket] += 1
        if bucket==section and (page-1)*size < totals[bucket] <= page*size:
            items.append(dict(row,kind=kind,previous=previous,fields=touched))
    if article and not totals["all"]:
        raise ValueError("此版本中没有这篇报道")
    pages = max(1,(totals[section]+size-1)//size)
    if page > pages:
        raise ValueError("超出页码")
    return dict(batch=info,article=article,totals=totals,items=items,section=section,
                page=page,pages=pages)


def status(con, selected=""):
    latest = current(con)
    batch = snapshot(con,selected)
    row = con.execute("SELECT * FROM batch WHERE id=?", (batch,)).fetchone()
    stats = con.execute("""SELECT min(r.day),max(r.day),count(*),count(distinct r.day)
                         FROM revision r WHERE """+LATEST,(batch,)).fetchone()
    receipts = {r["source"]:dict(r) for r in con.execute("""SELECT r.*,
                    (SELECT max(b.finished) FROM receipt p JOIN batch b ON p.batch=b.id
                      WHERE p.source=r.source AND p.outcome!='error' AND p.batch<=r.batch) AS last_ok
                    FROM receipt r WHERE r.batch=?""",(batch,))}
    sources = [dict(key=s.key, name=s.name, kind=s.kind, lang=s.lang, category=s.category,
                    receipt=receipts.get(s.key)) for s in FEEDS]
    first = con.execute("SELECT min(finished) FROM batch").fetchone()[0]
    return dict(batch=dict(row) if row else None, latest=latest, min=stats[0], max=stats[1],
                since=str(local_day(first)) if first is not None else None,
                stored=stats[2], days=stats[3], channels=sources,
                saved=con.execute("SELECT count(*) FROM bookmark WHERE saved=1").fetchone()[0],
                available=sum(r["outcome"]!="error" for r in receipts.values()), total=len(receipts),
                today=str(local_day(time.time())), now=int(time.time()))


def mark(con, article, value):
    if type(value) is not bool or type(article) is not int or not 0 < article < 2**63:
        raise ValueError("收藏参数错误")
    with con:
        if not con.execute("SELECT 1 FROM article WHERE id=?",(article,)).fetchone():
            raise ValueError("报道不存在")
        con.execute("""INSERT INTO bookmark VALUES (?,?) ON CONFLICT(article)
                   DO UPDATE SET saved=excluded.saved""",(article,int(value)))
    return {"id":article,"saved":value}
