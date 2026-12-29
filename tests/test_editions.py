from dataclasses import replace
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import MagicMock, patch

from archive import connect
from briefing import changes, readings, mark, status
from collect import Item, Result, read_source, save, stamp, parse_feed
from edition import render
from sources import BY_KEY

WHEN = stamp("2026-12-20T10:00:00+08:00")
EN = Item("https://openai.com/index/example", WHEN, "Opening a new store","English summary",("AI",),"国际")
ZH = Item("https://openai.com/zh-Hans-CN/index/example",WHEN,"新店开业","中文短摘",("AI","电商"),"国际")


class Editions(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.database = Path(tmp.name)/"news.sqlite"
        cm = connect(self.database,create=True)
        self.db = cm.__enter__()
        self.addCleanup(cm.__exit__,None,None,None)
        self.save(Result("openai",(EN,)))

    def save(self,*items):
        save(self.db,items,WHEN+100,WHEN+101)

    def read(self,**opts):
        return readings(self.db,dict({"day":"2026-12-20"},**opts))

    def test_bilingual_archive(self):
        mark(self.db,1,True)
        self.save(Result("oa-zh",(ZH,)))
        day = self.read()
        self.assertEqual(day["count"],1)
        self.assertEqual(day["calendar"],{"2026-12-20":1})
        self.assertEqual(day["counts"],{"AI":1,"电商":1})
        primary=day["items"][0]
        self.assertTrue(primary["bilingual"])
        self.assertEqual(primary["title"],ZH.title)
        self.assertEqual(primary["also"][0]["summary"],EN.summary)
        self.assertEqual(primary["also"][0]["url"],EN.url)
        self.assertEqual(primary["bookmark_id"],1)
        self.assertTrue(primary["saved"])
        self.assertEqual(self.read(lang="zh")["items"][0]["title"],ZH.title)
        self.assertEqual(self.read(lang="en")["items"][0]["title"],EN.title)
        self.assertEqual(self.read(q="Opening")["items"][0]["title"],EN.title)
        self.assertEqual(self.read(batch="1")["items"][0]["title"],EN.title)
        self.assertEqual(self.read(batch="1",lang="zh")["count"],0)
        self.assertEqual(self.read(source="openai")["items"][0]["title"],EN.title)
        with self.assertRaises(ValueError):
            self.read(lang="all")
        payload=readings(self.db,{"day":"2026-12-20"},export=True)
        payload.update(outlets={s["key"]:s["name"] for s in status(self.db)["channels"]},
                       filters={},finished=WHEN)
        site=render(payload).decode()
        self.assertEqual(site.count("<article>"),1)
        for text in [ZH.title,EN.title,ZH.url,EN.url]:
            self.assertIn(text,site)

    def test_language_order_and_scope(self):
        self.save(Result("oa-zh",(replace(ZH,published=WHEN-10),)))
        primary = self.read()["items"][0]
        self.assertEqual(primary["title"],ZH.title)
        self.assertEqual(primary["also"][0]["title"],EN.title)
        self.save(Result("oa-zh",(replace(ZH,published=WHEN-86400),)))
        self.assertEqual(self.read(mode="week")["count"],2)
        self.assertEqual(self.read()["calendar"],{"2026-12-20":1,"2026-12-19":1})
        self.save(Result("oa-zh",(replace(ZH,url=ZH.url+"-extra"),)))
        self.assertEqual(self.read()["count"],2)
        self.assertEqual(changes(self.db,{"section":"new"})["totals"]["new"],1)

    def test_peer_attachment_is_snapshot_safe(self):
        self.save(Result("oa-zh",(ZH,)))
        self.assertFalse(self.read(q="Opening",batch="1")["items"][0]["also"])
        english = self.read(q="Opening")
        for item in english["highlights"] + english["items"]:
            self.assertEqual(len(item["also"]),1)
            self.assertEqual(item["also"][0]["language"],"zh")
            self.assertEqual(item["also"][0]["title"],ZH.title)
        localized=self.read(q="开业",lang="zh")["items"][0]
        self.assertEqual(localized["also"][0]["summary"],EN.summary)
        self.assertEqual(self.read(source="oa-zh")["count"],1)
        self.assertEqual(self.read(lang="en")["counts"],{"AI":1})

    def test_corrupted_feed_does_not_replace_saved_text(self):
        body="""<rss><channel><item><title>AI 订单</title><summary>部分���损坏</summary>
        <description>完整短摘</description><link>https://example.com/good</link>
        <pubDate>2026-12-20T10:00:00+08:00</pubDate></item>
        <item><title>AI 商店</title><summary>错误��</summary>
        <link>https://example.com/bad</link><pubDate>2026-12-20T10:00:00+08:00</pubDate>
        </item></channel></rss>""".encode()
        result=parse_feed(BY_KEY["kr"],body,WHEN)
        self.assertEqual(result.outcome,"partial")
        self.assertIn("文字异常",result.detail)
        self.assertEqual(len(result.items),1)
        self.assertEqual(result.items[0].summary,"完整短摘")
        self.save(Result("openai",(replace(EN,summary="Engli�� summary"),)))
        saved=self.read()["items"][0]
        self.assertEqual(saved["intact"]["summary"],EN.summary)
        self.assertEqual(saved["intact"]["batch"],1)
        self.assertEqual(self.read(q="English summary")["count"],1)
        self.assertIn("�",saved["summary"])
        self.assertEqual(changes(self.db,{})["totals"]["quality"],1)
        self.assertEqual(changes(self.db,{})["totals"]["content"],0)
        self.assertNotIn("intact",self.read(batch="1")["items"][0])

    def test_version_delta(self):
        self.save(Result("oa-zh",(ZH,)),Result("openai",(replace(EN,topics=("AI","科技")),)))
        v2=changes(self.db,{"section":"locale"})
        self.assertEqual(v2["totals"],{"new":0,"content":0,"locale":1,"labels":1,"quality":0})
        self.assertEqual(v2["items"][0]["title"],ZH.title)
        self.assertEqual(changes(self.db,{"section":"labels"})["items"][0]["fields"],["topics"])
        self.save(Result("openai",(replace(EN,title="Corrected",summary="Changed"),)))
        v3=changes(self.db,{"section":"content"})
        self.assertEqual(v3["items"][0]["previous"]["summary"],EN.summary)
        self.assertEqual(v3["items"][0]["fields"],["title","summary","topics"])
        self.assertEqual(v3["batch"]["prev"],2)
        self.assertIsNone(v3["batch"]["next"])
        v1=changes(self.db,{"article":1,"batch":1})
        self.assertEqual(len(v1["items"]),1)
        self.assertNotIn("Corrected",str(v1["items"]))
        history=changes(self.db,{"article":1})
        self.assertEqual([r["kind"] for r in history["items"]],["content","labels","new"])
        for opts in [dict(article=2,batch=1),dict(article=-1),dict(page=3),dict(section="bad"),
                     dict(page=0),dict(batch=17),dict(category="q")]:
            with self.assertRaises(ValueError):
                changes(self.db,opts)

    def test_decisions(self):
        self.save(Result("kr",(replace(ZH,url="https://example.com/plan",title="某公司要出售芯片了",
                                      summary="该公司拟出售其设备。"),)))
        self.assertEqual(self.read(source="kr")["items"][0]["label"],"尚待确认")
        self.assertFalse(self.read(source="openai")["items"][0]["label"])

    def test_paged_links(self):
        items=tuple(replace(EN,url=EN.url+str(i),title=f"Entry {i}")
                    for i in range(33))
        self.save(Result("openai",items))
        series=[changes(self.db,{"page":p}) for p in [1,2,3]]
        self.assertEqual([len(r["items"]) for r in series],[15,15,3])
        self.assertEqual(len({i["url"] for s in series for i in s["items"]}),33)

    def test_chwang_ttl_and_source(self):
        body=b"""<rss><channel><item><title>Short new item</title>
        <link>https://www.chwang.com/news/example</link>
        <pubDate>2026-12-20T10:00:00+08:00</pubDate></item></channel></rss>"""
        reply=MagicMock()
        reply.status=200
        reply.__enter__.return_value=reply
        reply.read1.side_effect=[body,b"",body.replace(b"www.chwang.com",b"www.chwang.com.bad.net"),b""]
        with patch("collect._topic_cache",{}),patch("collect.time.time",return_value=WHEN),\
             patch("collect.time.monotonic",return_value=1200) as mono,\
             patch("collect.request.build_opener") as opener:
            opener.return_value.open.return_value=reply
            first=read_source(BY_KEY["cw-temu"])
            self.assertEqual(first.outcome,"ok")
            mono.return_value=2999
            self.assertIn("专题缓存",read_source(BY_KEY["cw-temu"]).detail)
            self.assertEqual(opener.return_value.open.call_count,1)
            mono.return_value=3000
            self.assertEqual(read_source(BY_KEY["cw-temu"]).outcome,"error")
            self.assertEqual(opener.return_value.open.call_count,2)
