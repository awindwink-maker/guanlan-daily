"""Public build checks use only temporary files and synthetic, offline input."""
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
from tempfile import TemporaryDirectory
from unittest.mock import patch
from dataclasses import replace
import json
import unittest

from archive import connect
from briefing import current,readings
from collect import Item,Result,stamp
from hosted.build import render_public
from hosted.ledger import clean_read,decode,encode,publish_record,restore,update,gather,issue
from hosted.transfer import fingerprint,ensure_public
from sources import BY_KEY

BASE=stamp("2025-12-31T23:59:59+08:00")
SAMPLE=Item("https://www.ithome.com/example",BASE,"测试芯片发布","测试摘要",("科技",),"国内")


class PublicEditions(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.work=Path(self.enterContext(TemporaryDirectory()))
        self.ledger=self.work/"history"
        self.db=self.open("source")
        self.append(SAMPLE,BASE)
        self.first=self.ledger/"2025-12"/"00000001.json"

    def open(self,name):
        return self.enterContext(connect(self.work/(name+".sqlite"),create=True))

    def append(self,item,t):
        result=Result("it",(item,),"ok","",item.published)
        return update(self.db,self.ledger,collector=lambda:[result],now=lambda:t)

    def test_versions_across_midnight_and_unavailable_source(self):
        initial=self.first.read_bytes()
        self.assertEqual(self.append(SAMPLE,BASE+1)["added"],0)
        revised=replace(SAMPLE,title="测试芯片的修订标题",published=BASE+2)
        self.assertEqual(self.append(revised,BASE+3)["revised"],1)
        fail=Result("it",(),"error","该次未能读取此来源")
        self.assertEqual(update(self.db,self.ledger,lambda:[fail],lambda:BASE+5)["available"],0)
        self.assertEqual(self.first.read_bytes(),initial)
        self.assertTrue((self.ledger/"2026-01"/"00000004.json").is_file())
        other=self.open("replica")
        self.assertEqual(restore(self.ledger,other),4)
        self.assertEqual(fingerprint(other),fingerprint(self.db))
        for n,event in ((1,SAMPLE),(2,SAMPLE),(3,revised),(4,revised)):
            r=readings(other,{"mode":"archive","batch":str(n)})["items"][0]
            self.assertEqual((r["title"],r["published"]),(event.title,event.published))
        with self.assertRaises(RuntimeError):
            restore(self.ledger,other)

    def test_unapproved_links_and_diagnostics_are_not_archived(self):
        for url in ("https://www.ithome.com/story?k=1","https://example.org/story",
                    "https://www.ithome.com.example.org/story","file:///example"):
            with self.assertRaises(ValueError):
                ensure_public("it",url)
        bad=replace(SAMPLE,url="https://example.org/story")
        with patch("hosted.ledger.read_source",return_value=Result("it",(bad,SAMPLE),"ok","diagnostic")):
            result=clean_read(BY_KEY["it"])
        self.assertEqual(result.items,(SAMPLE,))
        self.assertEqual(result.outcome,"partial")
        update(self.db,self.ledger,lambda:[result],lambda:BASE+4)
        data=encode(self.db,2)
        self.assertEqual(set(data),{"v","batch","sources","links","stories"})
        self.assertNotIn("diagnostic",json.dumps(data))
        self.assertEqual(len(data["sources"][0]),4)

    def test_disallow_rewrite_and_atomic_replay(self):
        original=self.first.read_bytes()
        data=encode(self.db,1)
        self.assertEqual(publish_record(self.ledger,data),self.first)
        data["stories"][0][2]="另一个标题"
        with self.assertRaises(ValueError):
            publish_record(self.ledger,data)
        self.assertEqual(self.first.read_bytes(),original)
        data["batch"][0]=3
        publish_record(self.ledger,data)
        other=self.open("replica")
        with self.assertRaises(ValueError):
            restore(self.ledger,other)
        self.assertEqual(current(other),0)
        self.assertFalse(other.execute("SELECT 1 FROM article").fetchone())

    def test_transient_retry_once_and_no_retry_for_refusals(self):
        fail=Result("it",(),"error","连接超时")
        ok=Result("it",(SAMPLE,))
        with patch("hosted.ledger.time.sleep") as delay,patch("hosted.ledger.read_source",side_effect=[fail,ok]) as get:
            self.assertEqual(clean_read(BY_KEY["it"]).items,(SAMPLE,))
            self.assertEqual(get.call_count,2)
            delay.assert_called_once()
        for reason in ("HTTP 403","HTTP 429","证书校验失败","订阅地址重定向，需核对来源","invalid message"):
            with patch("hosted.ledger.read_source",return_value=replace(fail,detail=reason)) as get:
                result=clean_read(BY_KEY["it"])
                self.assertEqual(get.call_count,1)
                self.assertNotIn(reason,result.detail)
                self.assertNotIn(reason,issue(reason))

    def test_all_sources_retained_in_order(self):
        with patch("hosted.ledger.time.sleep"),patch("hosted.ledger.clean_read",side_effect=lambda s:Result(s.key)):
            order=[r.source for r in gather()]
        self.assertEqual(order,list(BY_KEY))

    def test_replay_rejects_malformed_data(self):
        other=self.open("replica")
        for part,index,invalid in (("sources",2,-1),("stories",3,"字"*257),("stories",5,"未知"),
                                   ("links",2,"https://example.org/story"),("stories",1,BASE+5)):
            candidate=encode(self.db,1)
            candidate[part][0][index]=invalid
            with self.assertRaises(ValueError),other:
                decode(other,candidate)
            self.assertEqual(current(other),0)
        with self.assertRaises(RuntimeError):
            restore(self.work/"absent",other)

    def test_static_assets_and_published_content(self):
        site=self.work/"output"
        self.append(replace(SAMPLE,published=BASE+2),BASE+3)
        render_public(self.db,site)
        page=(site/"index.html").read_text(encoding="utf-8")
        self.assertIn("data-public-reader",page)
        self.assertNotIn('src="/',page)
        self.assertNotIn('href="/',page)
        self.assertIn("检查新版",page)
        self.assertFalse(any(p.suffix not in (".js",".html",".svg",".css",".json")
                             for p in site.rglob("*") if p.is_file()))
        def get(filename):
            return json.loads((site/"data"/filename).read_bytes())
        catalogue=get(get("current.json")["file"])
        self.assertEqual(catalogue["snapshots"][-1]["id"],2)
        self.assertEqual(catalogue["directory"]["count"],1)
        self.assertEqual(catalogue["directory"]["months"],{"2026-01":1})
        self.assertEqual(catalogue["directory"]["days"],{"2026-01-01":1})
        self.assertEqual(catalogue["directory"]["counts"],{"科技":1})
        self.assertNotIn("items",catalogue["directory"])
        self.assertEqual(catalogue["parts"][0]["months"],["2025-12","2026-01"])
        self.assertEqual(len(get(catalogue["parts"][0]["file"])),2)
        with self.assertRaises(ValueError):
            render_public(self.db,site)
