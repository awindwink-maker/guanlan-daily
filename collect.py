"""Read only the configured public feeds. Never request an article or a user URL."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from urllib import request, error, parse
from xml.etree import ElementTree as ET
import logging
import re
import gzip
import io
import json
import time
import unicodedata

from archive import DB, CST, connect, local_day
from sources import FEEDS, BY_KEY, classify

MAX_SIZE = 3 * 1024 * 1024
STATS_LIMIT = 6 * 1024 * 1024
# Only the large, public statistics feed. A restart always reads it afresh.
_stats_cache = {}
_topic_cache = {}
WINDOW = 120 * 86400
HTTP_HEADERS = {
    "User-Agent": "Daybook/1.0 (Personal RSS reader)",
    "Accept": "application/rss+xml,application/atom+xml,application/xml,text/xml,*/*;q=0.2",
    "Accept-Encoding": "identity",
}


@dataclass(frozen=True)
class Item:
    url: str
    published: int
    title: str
    summary: str
    topics: tuple
    area: str

    def fields(self):
        signature = re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", self.title).casefold())
        return (self.published, local_day(self.published).isoformat(), self.title, self.summary,
                "|".join(self.topics), self.area, signature or self.url)


@dataclass(frozen=True)
class Result:
    source: str
    items: tuple = ()
    outcome: str = "ok"
    detail: str = ""
    latest: int | None = None


class Plain(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hide = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "svg"):
            self.hide += 1
        elif tag in ("p", "br", "div", "li", "h1", "h2", "h3"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "svg"):
            self.hide = max(0, self.hide - 1)

    def handle_data(self, data):
        if not self.hide:
            self.parts.append(data)


def plain(raw, n):
    parser = Plain()
    parser.feed(unescape(raw[:10000]))
    parser.close()
    value = " ".join("".join(parser.parts).replace("\u200b", "").split())
    value = re.sub(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]", "", value)
    value = re.sub(r"\s*(?:The post |阅读全文|点击查看原文|阅读原文|本文来自|Read more\b).*", "", value)
    if len(value) <= n:
        return value
    first = list(re.finditer(r"[。！？]|[.?!](?=\s)", value[:n]))
    if first and first[-1].end() > n * .43:
        return value[:first[-1].end()]
    return value[:n].rstrip() + "…"


def canonical(raw):
    """Allow public web links, remove only known tracking parameters."""
    raw = raw.strip()
    if not raw or len(raw) > 2048 or re.search(r'[\x00-\x20\\<>"\x7f]', raw):
        raise ValueError("链接无效")
    u = parse.urlsplit(raw)
    if (u.scheme not in ("https", "http") or u.username is not None or u.port is not None
            or not u.hostname or not re.fullmatch(r"(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}", u.hostname)
            or u.hostname.endswith((".local", ".localhost", ".internal"))):
        raise ValueError("链接无效")
    keep = [p for p in u.query.split("&")
            if p and not re.match(r"(utm_\w+|fbclid|gclid|mc_cid|mc_eid|at_medium|at_campaign)=",p,re.I)
            and p not in ("f=rss", "from=rss", "ref=rss")]
    return parse.urlunsplit((u.scheme, u.hostname.lower(), u.path or "/", "&".join(keep), ""))


def stamp(raw):
    raw = " ".join(raw.split())
    try:
        dt = datetime.fromisoformat(raw.replace(" +", "+").replace(" -", "-"))
    except ValueError:
        dt = parsedate_to_datetime(raw)
    if not dt.tzinfo:
        raise ValueError("缺少时区")
    return int(dt.timestamp())


def size_limit(source):
    return STATS_LIMIT if source.key == "stats" else MAX_SIZE


def unpack(data, limit=MAX_SIZE):
    if len(data) > limit:
        raise ValueError("超过单源大小限制")
    if data.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as z:
            data = z.read(limit + 1)
        if len(data) > limit:
            raise ValueError("解压结果超过大小限制")
    return data


def parse_market(source, data, now):
    raw = data.decode("utf-8-sig").strip().removesuffix(";")
    # 仅接受约定的 JSON 外层。禁止执行返回体。
    if not raw.startswith("Daybook(") or not raw.endswith(")"):
        raise ValueError("未收到公开新闻数据")
    obj = json.loads(raw[8:-1])
    if obj.get("code") != 0 or not obj.get("result",{}).get("cmsArticleWebOld"):
        raise ValueError("未收到检索结果")
    rows = obj["result"]["cmsArticleWebOld"]
    items, latest, invalid = [], None, 0
    for entry in rows:
        try:
            moment = stamp(entry["date"] + "+08:00")
            url = canonical(entry["url"])
            if not parse.urlsplit(url).hostname.endswith(".eastmoney.com") or moment > now:
                raise ValueError("无法核对时间或链接")
            latest = max(latest or 0, moment)
            if moment < now - WINDOW:
                continue
            title = plain(entry["title"], 220)
            if not title or source.name.split(" · ")[-1] not in title:
                continue
            agency = plain(entry.get("mediaName") or "", 28)
            content = plain(entry.get("content") or "", 92)
            if "\ufffd" in title + agency + content:
                raise ValueError("条目存在损坏字符")
            topics, area = classify(source, title, content)
            if topics:
                brief = f"【{agency}】{content}" if agency else content
                items.append(Item(url, moment, title, brief, topics, area))
        except (ValueError, KeyError, TypeError, OverflowError):
            invalid += 1
    if invalid == len(rows):
        raise ValueError("检索数据格式变化")
    return Result(source.key, tuple(items), "partial" if invalid else "ok",
                  f"跳过 {invalid} 条记录" if invalid else "", latest)


def parse_feed(source, data, now):
    data = unpack(data, size_limit(source))
    if source.key.startswith("em-"):
        return parse_market(source, data, now)
    if (b"\0" in data
            or re.search(br"<!\s*(DOCTYPE|ENTITY)", data, re.I)):
        raise ValueError("内容不符合订阅格式")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError("无法解析订阅 XML") from exc
    for e in root.iter():
        e.tag = e.tag.rsplit("}", 1)[-1]
    if root.tag not in ("rss", "RDF", "feed"):
        raise ValueError("返回的不是 RSS 或 Atom")
    records = root.findall(".//item") + root.findall(".//entry")
    if not records:
        raise ValueError("订阅中没有条目")
    seen, items = set(), []
    invalid, latest, damaged = 0, None, 0
    for record in records:
        try:
            raw_time = next((record.findtext(k) for k in ("pubDate", "published", "date", "updated")
                             if record.findtext(k)), "").strip()
            if source.key == "stats" and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", raw_time):
                raw_time += "+08:00"
            moment = stamp(raw_time)
            if moment > now or moment < 0:
                invalid += 1
                continue
            latest = max(latest or 0, moment)
            if moment < now - WINDOW:
                continue
            node = next((el for el in record.findall("link")
                         if el.get("rel", "alternate") == "alternate"), None)
            url = canonical((node.get("href") or node.text or "") if node is not None else "")
            if source.key in {"stats","fed","shoplog","oa-zh","openai","awscn"} and (
                    parse.urlsplit(url).hostname != parse.urlsplit(source.url).hostname
                    or not url.startswith("https://")):
                raise ValueError("官方订阅链接与来源不一致")
            if source.key.startswith("cw-") and not url.startswith("https://www.chwang.com/"):
                raise ValueError("专题链接与来源不一致")
            title = plain(record.findtext("title") or "", 220)
            if len(title) < 3:
                raise ValueError("缺少标题")
            if url in seen:
                continue
            cap = 180 if source.lang == "en" else 135 if source.key == "stats" else 110
            excerpt = ""
            for key in ("summary","description"):
                text = record.findtext(key)
                if text:
                    candidate = plain(text,cap)
                    if candidate:
                        excerpt = candidate
                        if "\ufffd" not in excerpt:
                            break
            if "\ufffd" in title + excerpt:
                damaged += 1
                raise ValueError("条目存在损坏字符")
            if excerpt.strip("。… ") == title.strip("。… "):
                excerpt = ""
            topics, area = classify(source, title, excerpt)
            if topics:
                items.append(Item(url, moment, title, excerpt, topics, area))
                seen.add(url)
        except (ValueError, OverflowError, TypeError, OSError):
            invalid += 1
    if invalid == len(records):
        raise ValueError("未找到有有效时间和链接的条目")
    message = f"跳过 {invalid} 条无效或未来时间记录" if invalid else ""
    if damaged:
        message += f"（其中 {damaged} 条文字异常）"
    return Result(source.key, tuple(items), "partial" if invalid else "ok",message,latest)


class DirectOnly(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("订阅地址重定向，需核对来源")


def read_source(source):
    cached = _topic_cache.get(source)
    if cached and 0 <= time.monotonic()-cached[0] < 1800:
        return replace(cached[2],detail=f"专题缓存 · 上次读取 {cached[1]}，间隔 30 分钟")
    previous = _stats_cache.get(source)
    try:
        req = request.Request(source.url, headers=HTTP_HEADERS)
        if previous:
            req.add_header("If-None-Match", previous[0])
        start = time.monotonic()
        with request.build_opener(DirectOnly()).open(req, timeout=10) as r:
            if r.status != 200:
                raise ValueError(f"HTTP {r.status}")
            etag = r.headers.get("ETag") if source.key == "stats" else None
            chunks = bytearray()
            while len(chunks) <= size_limit(source):
                if time.monotonic() - start > 22:
                    raise TimeoutError
                part = r.read1(65536)
                if not part:
                    break
                chunks.extend(part)
        result = parse_feed(source, bytes(chunks), int(time.time()))
        if source.key.startswith("cw-") and result.outcome == "ok":
            _topic_cache[source] = (time.monotonic(), datetime.now(CST).strftime("%m-%d %H:%M"), result)
        if source.key == "stats":
            _stats_cache.pop(source,None)
            if result.outcome == "ok" and etag and re.fullmatch(r'(?:W/)?"[!-~]{1,180}"',etag):
                _stats_cache[source] = (etag,result)
        return result
    except error.HTTPError as exc:
        exc.close()
        if exc.code == 304 and previous:
            now = int(time.time())
            return replace(previous[1], detail="订阅端确认无变化",
                           items=tuple(i for i in previous[1].items if now-WINDOW <= i.published <= now))
        reason = f"HTTP {exc.code}"
    except TimeoutError:
        reason = "连接超时"
    except (OSError, error.URLError) as exc:
        reason = "证书校验失败" if "CERTIFICATE" in str(exc) else "网络连接失败或超时"
    except ValueError as exc:
        reason = str(exc)[:80]
    except Exception:
        logging.exception("unexpected feed error %s", source.key)
        reason = "解析异常，详见本地日志"
    return Result(source.key, outcome="error", detail=reason)


def save(con, results, started, finished, *, review_labels=False):
    """One transaction. Different URLs with matching titles are grouped on read."""
    added = changed = 0
    with con:
        con.execute("BEGIN IMMEDIATE")
        batch = con.execute("INSERT INTO batch VALUES(NULL,?,?,0,0)", (started, finished)).lastrowid
        seen = set()
        if review_labels:
            # Re-evaluate only the labels on the initial pilot imports. No original row is changed.
            incoming = {it.url for result in results for it in result.items}
            for row in con.execute("""SELECT a.url, a.source, r.* FROM article a
                JOIN revision r ON r.article=a.id WHERE r.batch=(
                SELECT MAX(batch) FROM revision WHERE article=a.id AND batch<?)""",
                                   (batch,)).fetchall():
                if row["url"] in incoming:
                    continue
                topics, area = classify(BY_KEY[row["source"]],row["title"],row["summary"])
                if (row["topics"],row["area"]) != ("|".join(topics),area):
                    con.execute("INSERT INTO revision VALUES (?,?,?,?,?,?,?,?,?)",
                                (row["article"],batch,row["published"],row["day"],row["title"],
                                 row["summary"],"|".join(topics),area,row["signature"]))
                    changed += 1
        for result in results:
            con.execute("INSERT INTO receipt VALUES (?,?,?,?,?,?)",
                        (batch, result.source, result.outcome, result.detail,
                         len(result.items), result.latest))
            for item in result.items:
                if item.url in seen:
                    continue
                seen.add(item.url)
                row = con.execute("SELECT id,source FROM article WHERE url=?", (item.url,)).fetchone()
                fields = item.fields()
                if row:
                    article = row["id"]
                    old = con.execute("""SELECT published,day,title,summary,topics,area,signature
                        FROM revision WHERE article=? ORDER BY batch DESC LIMIT 1""",
                                      (article,)).fetchone()
                    if tuple(old) == fields or result.source != row["source"]:
                        continue
                    changed += 1
                else:
                    article = con.execute("INSERT INTO article VALUES (NULL,?,?,?)",
                                          (item.url, result.source, batch)).lastrowid
                    added += 1
                con.execute("INSERT INTO revision VALUES (?,?,?,?,?,?,?,?,?)",
                            (article, batch, *fields))
        con.execute("UPDATE batch SET added=?,revised=? WHERE id=?", (added, changed, batch))
    return dict(batch=batch, added=added, revised=changed,
                available=sum(r.outcome != "error" for r in results), total=len(results))


def sync(path=DB, *, review_labels=False):
    start = int(time.time())
    with connect(path):
        pass
    serial = ("em-", "cw-")
    with ThreadPoolExecutor(max_workers=5, thread_name_prefix="public") as pool:
        results = list(pool.map(read_source, (s for s in FEEDS if not s.key.startswith(serial))))
    for source in FEEDS:
        if source.key.startswith(serial):
            results.append(read_source(source))
            time.sleep(.35)
    with connect(path) as con:
        return save(con, results, start, int(time.time()), review_labels=review_labels)
