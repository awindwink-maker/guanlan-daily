import sqlite3
import json
import gzip
import tempfile
from pathlib import Path
from dataclasses import replace
import unittest

from archive import connect
from collect import Result, canonical, parse_feed, plain, save, stamp
from sources import BY_KEY, classify

TIME = 1767196800
RSS = """<rss version="2.0"><channel><item><title>京东的 AI 电商助手更新</title>
<description><![CDATA[<p>新功能上线，支持中文 &amp; English。</p><script>bad()</script>]]></description>
<link>https://example.org/zh?k=1&amp;utm_source=rss</link>
<pubDate>2025-12-31 23:00:00  +0800</pubDate></item></channel></rss>""".encode()


class Feeds(unittest.TestCase):
    def test_market(self):
        entry = dict(title="跨境<em>电商</em>仓库启用",content="<p>仓库自动化</p>",
                     date="2025-12-31 18:11:22",url="https://finance.eastmoney.com/a/example.html",
                     mediaName="示例媒体")
        body = {"code":0, "result":{"cmsArticleWebOld":[entry]}}
        data = ("Daybook("+json.dumps(body)+")").encode()
        r = parse_feed(BY_KEY["em-ec"], data, TIME)
        self.assertEqual(r.items[0].title,"跨境电商仓库启用")
        self.assertEqual(r.items[0].summary,"【示例媒体】仓库自动化")
        with self.assertRaises(ValueError):
            parse_feed(BY_KEY["em-ec"], data+b";other()", TIME)

    def test_gzip(self):
        self.assertEqual(parse_feed(BY_KEY["kr"],gzip.compress(RSS),TIME),
                         parse_feed(BY_KEY["kr"],RSS,TIME))
        with self.assertRaises(ValueError):
            parse_feed(BY_KEY["kr"],gzip.compress(b" " * (4*1024*1024)),TIME)

    def test_text(self):
        r = parse_feed(BY_KEY["kr"], RSS, TIME)
        self.assertEqual(r.items[0].summary,"新功能上线，支持中文 & English。")
        self.assertEqual(r.items[0].topics, ("AI","电商"))
        self.assertEqual(r.items[0].area, "国内")
        self.assertEqual(r.items[0].url,"https://example.org/zh?k=1")
        self.assertEqual(r.items[0].published,TIME-3600)
        self.assertEqual(stamp("Wed, 31 Dec 2025 15:00:00 GMT"),TIME-3600)
        self.assertEqual(plain("<b>新闻</b>📅",20),"新闻📅")

    def test_atom(self):
        data = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <title>European commerce</title><link href="https://example.com/1"/>
        <published>2025-12-31T15:00:00Z</published></entry></feed>"""
        self.assertEqual(parse_feed(BY_KEY["shop"],data,TIME).items[0].topics,("电商",))

    def test_guard(self):
        for url in ["javascript:alert(1)","file://x","http://127.0.0.1/x",
                    "http://admin@example.com/", "https://fake.example\\.org/a"]:
            with self.assertRaises(ValueError):
                canonical(url)
        for data in [b'<!DOCTYPE x><rss/>',b'<html>apology</html>',b'XX',
                     RSS.replace(b'2025-',b'2030-'), RSS.replace(b'+0800',b'')]:
            with self.assertRaises(ValueError):
                parse_feed(BY_KEY["kr"],data,TIME)
        self.assertEqual(parse_feed(BY_KEY["kr"],RSS,TIME+121*86400).items, ())

    def test_classification(self):
        for t in ("南京东路新开门店","京东方面板发布","京东方配售的OLED材料","东京东部发生地震"):
            self.assertEqual(classify(BY_KEY["em-jd"],t,"")[0],())
        self.assertIn("电商", classify(BY_KEY["em-jd"],"京东发布新服务","")[0])
        self.assertEqual(classify(BY_KEY["em-pdd"],"拼多多概念下跌5%","")[0],())
        self.assertEqual(classify(BY_KEY["kr"],"今年电影票房持续走高","")[0],())
        self.assertEqual(classify(BY_KEY["it"],"苹果手机到手仅需1234元","")[0],())
        self.assertEqual(classify(BY_KEY["it"],"谷歌发布新款芯片",""),(("科技",),"国际"))
        self.assertEqual(classify(BY_KEY["cn"],"全国人大聚焦人工智能法案","")[0],("AI","政治"))

    def test_atomic_history(self):
        r = parse_feed(BY_KEY["kr"],RSS,TIME)
        with tempfile.TemporaryDirectory() as temp, connect(Path(temp)/"test",create=True) as db:
            self.assertEqual(save(db,[r],TIME,TIME)["added"],1)
            self.assertEqual(save(db,[r],TIME,TIME)["revised"],0)
            r2 = replace(r,items=(replace(r.items[0],summary="更新后的摘要"),))
            self.assertEqual(save(db,[r2],TIME,TIME)["revised"],1)
            self.assertEqual(save(db,[Result("kr",outcome="error")],TIME,TIME)["available"],0)
            with self.assertRaises(sqlite3.IntegrityError):
                save(db,[r,r],TIME,TIME)
            self.assertEqual(db.execute("SELECT count(*) FROM batch").fetchone()[0],4)
            self.assertEqual(db.execute("SELECT count(*) FROM revision").fetchone()[0],2)
            self.assertEqual(db.execute("SELECT count(*) FROM article").fetchone()[0],1)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_reclassification_preserves_past(self):
        r = parse_feed(BY_KEY["kr"],RSS,TIME)
        r = replace(r,source="em-jd",items=(replace(r.items[0],title="京东方配售"),))
        with tempfile.TemporaryDirectory() as temp, connect(Path(temp)/"test",create=True) as db:
            save(db,[r],TIME,TIME)
            save(db,[Result("em-jd")],TIME,TIME+1,review_labels=True)
            self.assertEqual([x[0] for x in db.execute("SELECT topics FROM revision ORDER BY batch")],
                             ["AI|电商",""])
