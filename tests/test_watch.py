import datetime
import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

from archive import connect
from briefing import readings
from collect import Item,Result,save,stamp,parse_feed,canonical,read_source
from notices import calendar, NOTICES
from sources import BY_KEY, LENSES, matches
from watch import metric,watch,mentioned_dates

DAY = datetime.date(2026,12,29)
NOW = stamp("2026-12-29 11:00:00+08:00")
RETAIL = "2026年1—11月份社会消费品零售总额增长1.0%"
BRIEF = "1—11月份，社会消费品零售总额123亿元，同比增长1.0%。11月份，社会消费品零售总额23亿元，同比增长0.5%。"


def sample(title,brief="",src="stats",day="2026-12-29"):
    return dict(source=src,title=title,summary=brief,day=day)


def entry(title, url="https://www.stats.gov.cn/sj/zxfb/item.htm", when="2026-12-28 10:00:00"):
    return f"""<rss><channel><item><title>{title}</title><link>{url}</link>
        <pubDate>{when}</pubDate><description>{BRIEF}</description></item></channel></rss>""".encode()


class Watch(unittest.TestCase):
    def test_chinese_datetime_and_limit(self):
        data = entry("2026年11月份工业生产者出厂价格同比上涨5.3% 环比下降0.3%")
        result = parse_feed(BY_KEY["stats"],data,NOW)
        self.assertEqual(result.items[0].published,stamp("2026-12-28T02:00:00Z"))
        self.assertEqual(result.items[0].topics,("经济",))
        with self.assertRaises(ValueError):
            parse_feed(BY_KEY["it"],data,NOW)
        with self.assertRaises(ValueError):
            parse_feed(BY_KEY["stats"],entry(RETAIL,"https://example.com/x"),NOW)
        with self.assertRaises(ValueError):
            parse_feed(BY_KEY["stats"],gzip.compress(b" "*(6*1024*1024+1)),NOW)
        self.assertTrue(parse_feed(BY_KEY["stats"],data+b" "*(3*1024*1024),NOW).items)

    def test_revalidation(self):
        page = MagicMock()
        page.__enter__.return_value = page
        page.status, page.headers = 200, {"ETag":'"valid"'}
        page.read1.side_effect = [entry(RETAIL),b""]
        source = BY_KEY["stats"]
        unchanged = HTTPError(source.url,304,"Not Modified",{},None)
        with patch("collect._stats_cache",{}),patch("collect.time.time",return_value=NOW),\
                patch("collect.request.build_opener") as opener:
            opener.return_value.open.side_effect = [page,unchanged]
            first = read_source(source)
            second = read_source(source)
            self.assertEqual(first.outcome,"ok")
            self.assertEqual(second.items,first.items)
            self.assertIn("无变化",second.detail)
            self.assertEqual(opener.return_value.open.call_args.args[0].get_header("If-none-match"),'"valid"')

    def test_price_indicators(self):
        for name,title,brief,value in [
            ("retail",RETAIL,BRIEF,"0.5"),
            ("retail",RETAIL,BRIEF.replace("增长0.5%","下降0.5%"),"-0.5"),
            ("ppi","2026年11月份工业生产者出厂价格同比上涨5.3% 环比下降0.3%","","5.3"),
            ("cpi","2026年11月份居民消费价格同比下降0.6%","","-0.6"),
            ("cpi","2026年11月份居民消费价格同比持平","","0"),
            ("pmi","2026年11月中国采购经理指数运行情况","11月份，制造业采购经理指数（PMI）为49.4%，比上月上升0.1个百分点。","49.4"),
        ]:
            key,period,number=metric(sample(title,brief))
            self.assertEqual((key,period,str(number)),(name,datetime.date(2026,11,1),value))
        for suspect in [sample(RETAIL,BRIEF.split("。")[0]),sample(RETAIL,BRIEF,"kr"),
                        sample(RETAIL,BRIEF.replace("。11月","。10月")),
                        sample(RETAIL,BRIEF,day="2026-10-30"),
                        sample("2026年11月份居民消费价格环比上涨0.6%"),
                        sample("2026年1—2月份社会消费品零售总额增长1.0%","1—2月份，社会消费品零售总额123亿元，同比增长1.0%。")]:
            self.assertIsNone(metric(suspect))

    def test_reading_lenses(self):
        def yes(lens,title,brief="",topics=("AI","电商")):
            return matches(lens,dict(sample(title,brief,"kr"),topics=topics))
        self.assertFalse(yes("AI 应用","企业发布 GPU 算力集群","在开发者大会上开放新硬件"))
        self.assertFalse(yes("AI 应用","支持核心芯片技术攻关","市政府办公厅发文"))
        self.assertTrue(yes("AI 应用","AI智能客服开放电商售后功能"))
        self.assertFalse(yes("平台动态","京东发布年终奖规则"))
        self.assertTrue(yes("平台动态","商家发货规则调整"))
        self.assertTrue(yes("成本与供应链","跨境仓储和物流成本下降"))
        self.assertTrue(yes("消费与同行","主力品牌销量翻倍"))
        self.assertTrue(yes("宏观与政策","进口关税新方案落地"))
        self.assertFalse(yes("宏观与政策","财政部遭黑客攻击"))

    def test_snapshots_metrics_and_lenses(self):
        with tempfile.TemporaryDirectory() as t,connect(Path(t)/"reports",create=True) as db:
            def add(posted,title,url,brief=""):
                return Item("https://www.stats.gov.cn/"+url,stamp(posted+"T09:00:00+08:00"),
                            title,brief,("经济",),"国内")
            p1=add("2026-11-09","2026年10月份居民消费价格同比上涨0.7%","oct")
            p2=add("2026-12-09","2026年11月份居民消费价格同比上涨0.6%","nov")
            p3=add("2026-12-15",RETAIL,"retail",BRIEF)
            save(db,[Result("stats",(p1,))], NOW-86400,NOW-86400)
            save(db,[Result("stats",(p2,p3))], NOW,NOW)
            with patch("watch.time.time",return_value=NOW):
                base = dict(mode="month",day="2026-12-28")
                early=watch(db,dict(base,batch="1"))
                self.assertEqual(early["indicators"][0]["points"][0]["period"],"2026-10")
                self.assertIsNone(early["indicators"][0]["diff"])
                self.assertEqual(watch(db,dict(base,day="2026-10-28"))["indicators"],[])
                report=watch(db,base)
                self.assertEqual(report["until"],"2026-12-29")
                self.assertEqual(report["indicators"][1]["diff"],"-0.1")
                self.assertEqual(report["indicators"][0]["points"][0]["value"],"0.5")
                self.assertEqual(len(report["sections"]),len(LENSES))
                for part in report["sections"]:
                    opts=dict(base,lens=part["name"])
                    self.assertEqual(part["count"],readings(db,opts)["count"])
                    self.assertEqual(part["count"],len(readings(db,opts,export=True)["items"]))
                self.assertEqual(readings(db,dict(base,lens="宏观与政策"))["count"],2)
                for bad in [dict(mode="archive"),dict(batch="3"),dict(lens="x")]:
                    with self.assertRaises(ValueError):
                        watch(db,bad)
                with self.assertRaises(ValueError):
                    readings(db,dict(lens="未定义"))

    def test_upcoming_date_requires_context_and_explicit_year(self):
        for text in ("物流费率将自2027 年 1 月 1 日起上调",
                     "欧盟新规将于2027年1月1日对部分经营者强制适用。",
                     "Starting January 1, 2027, the Shopify Tax discount will change.",
                     "New policy takes effect on January 1, 2027.",
                     "平台规则有效期至2027年1月1日。"):
            self.assertEqual(mentioned_dates(text,DAY),["2027-01-01"],text)
        for text in ("平台费率自明年1月1日起调整","2027年1月1日发布公告，实施时间待定",
                     "平台将于2027年1月1日介绍下一阶段规划，可能发布政策。",
                     "将于2027年1月1日起度假","商家大会2027年1月1日举行",
                     "平台于2027年2月29日起调整费率","2027年1月1日以来的卖家违规数据",
                     "平台于2027年13月1日起实施政策","新规于2026年12月28日施行",
                     "规则�于2026年12月30日施行","Fees effective January 1, 2028."):
            self.assertEqual(mentioned_dates(text,DAY),[],text)
        self.assertEqual(mentioned_dates("规定自2026年12月29日实施，平台于2027年1月1日起调整。2027年1月1日施行。",DAY),
                         ["2026-12-29","2027-01-01"])

    def test_subscription_dates_follow_batch_and_keep_revisions(self):
        with tempfile.TemporaryDirectory() as t,connect(Path(t)/"reports",create=True) as db:
            url="https://www.chinanews.com.cn/policy.htm"
            def store(version,title):
                row=Item(url,NOW-86400*3,title,"",("电商",),"国内")
                stamp=NOW+(version-1)*86400
                save(db,[Result("biz",(row,))],stamp,stamp)
            store(1,"平台费率自2026年12月30日起调整")
            store(2,"平台费率推迟至2027年1月1日生效")
            with patch("watch.time.time",return_value=NOW+86400*12):
                early=watch(db,dict(batch="1"))["rules"]
                later=watch(db,{})["rules"]
            self.assertEqual([x["date"] for x in early["leads"]],["2026-12-30"])
            self.assertEqual([x["date"] for x in later["leads"]],["2027-01-01"])
            self.assertEqual(later["leads"][0]["kind"],"媒体")
            self.assertEqual(later["leads"][0]["url"],url)
            self.assertEqual(later["past"],early["past"])
            self.assertEqual(later["upcoming"],early["upcoming"])
            self.assertEqual(len(later["past"])+len(later["upcoming"]),len(NOTICES))

    def test_proposal_not_converted_to_effective(self):
        self.assertEqual(len(NOTICES),len({r["key"] for r in NOTICES}))
        for item in NOTICES:
            for _,url in item["links"]:
                self.assertTrue(canonical(url).startswith("https://"))
        today=calendar(DAY)
        self.assertEqual(next(r["days"] for r in today["upcoming"] if r["key"]=="dy-categories"),2)
        self.assertEqual(today["upcoming"][0]["days"],1)
        self.assertEqual(today["past"][0]["kind"],"正式页更新")
        later=calendar(datetime.date(2027,1,1))
        self.assertEqual(later["upcoming"][0]["days"],0)
        self.assertEqual(later["past"][0]["kind"],"公示预计")
        self.assertEqual(later["past"][0]["checked"],"2026-12-29")


if __name__ == "__main__":
    unittest.main()
