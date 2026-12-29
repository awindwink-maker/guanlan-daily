"""本期经营线索与统计指标，只读取指定版本的档案。"""
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby
import re
import time

from archive import bounds, local_day
from briefing import as_date, query, snapshot, merge_day, milestone_score, milestones
from notices import calendar
from sources import BY_KEY, LENSES, matches

GUIDES = {
    "平台动态": "先确认站点、适用品类与生效时间，再核对费率或运营流程。",
    "成本与供应链": "对照采购、仓储、运价和妥投时效，区分短期波动与长期调整。",
    "消费与同行": "对照同品类的销量、客单价和退货表现，注意促销与季节影响。",
    "AI 应用": "从客服、选品或内容制作中选一项小范围试用，记录耗时、错误与复核成本。",
    "宏观与政策": "记录统计口径、政策覆盖地区和实施日期，再判断与业务的关系。",
}
INDICATORS = {"retail": "社零总额同比", "cpi": "居民消费价格同比",
              "ppi": "工业出厂价格同比", "pmi": "制造业 PMI"}
STAMP = r"(?P<year>20\d{2})年(?P<month>1[012]|0?[1-9])月份?"
RATE = r"(?:(上涨|增长|下降|下跌|降低)(\d{1,3}(?:\.\d+)?)%|(持平))"
PRICES = re.compile(STAMP+r"(?:全国)?(?P<name>居民消费价格|工业生产者出厂价格)同比"+RATE)
PMI_TITLE = re.compile(STAMP+r"中国采购经理指数运行情况")
RETAIL_TITLE = re.compile(r"(?P<year>20\d{2})年(?:1[—–\-~至])?(?P<month>1[012]|0?[1-9])月份?社会消费品零售总额")


def change(match):
    direction, value, flat = match.groups()[-3:]
    if flat:
        return Decimal("0")
    return Decimal(value) * (-1 if direction in {"下降","下跌","降低"} else 1)


def metric(item):
    """Only match specific NBS formats. Never substitute a year-to-date or MoM series."""
    if item["source"] != "stats":
        return None
    title, brief = (re.sub(r"[\s\u00ad]+","",item[k]).replace("％","%") for k in ("title","summary"))
    if m := PRICES.match(title):
        name = "cpi" if m["name"] == "居民消费价格" else "ppi"
        value = change(m)
    elif m := PMI_TITLE.match(title):
        pattern = str(int(m["month"]))+r"月份?[，,]制造业采购经理指数[（(]PMI[）)]为(\d+(?:\.\d+)?)%"
        number = re.search(r"(?<!\d)"+pattern,brief)
        if not number or not 0 <= Decimal(number[1]) <= 100:
            return None
        name, value = "pmi",Decimal(number[1])
    elif m := RETAIL_TITLE.match(title):
        # 1—11 月的报告同时提供前 11 个月与第 11 月。仅认独立月份句首且注明同比的数值。
        pattern = r"(?:^|[。；])"+str(int(m["month"]))+r"月份?[，,]社会消费品零售总额[\d.,]+亿元[，,]同比"+RATE
        number = re.search(pattern,brief)
        if not number:
            return None
        name, value = "retail",change(number)
    else:
        return None
    period = date(int(m["year"]),int(m["month"]),1)
    if period.isoformat() > item["day"]:
        return None
    return name, period, value


def indicators(con,batch,until):
    month = until.replace(day=1)
    cutoff = month - timedelta(days=224)
    series = {name:{} for name in INDICATORS}
    for item in query(con,{"source":"stats"},batch,cutoff,until+timedelta(days=1)):
        result = metric(item)
        if not result:
            continue
        name, period, value = result
        if period < cutoff:
            continue
        point = dict(period=period.isoformat()[:7], value=str(value), title=item["title"],
                     url=item["url"], published=item["day"], id=item["id"])
        series[name].setdefault(period,point)
    out = []
    for name, rows in series.items():
        if not rows:
            continue
        now = max(rows)
        prev = (now-timedelta(days=1)).replace(day=1)
        diff = None
        if prev in rows:
            diff = str(Decimal(rows[now]["value"])-Decimal(rows[prev]["value"]))
        points = [rows[p] for p in sorted(rows,reverse=True)[:6]]
        out.append(dict(key=name,name=INDICATORS[name],diff=diff,points=points))
    return out


DATE_CONTEXT = re.compile(
    r"规则|政策|新规|征税|费率|附加费|关税|国标|国家标准|条例|法令|合规|法规|监管|"
    r"商家|卖家|平台|违规|通关|清关|征收|EUDR|强制适用|标准实施|办法[》）]|"
    r"\b(?:policy|policies|seller|merchant|tax|discount|fee|fees|tariffs?|regulation|requirements?)\b", re.I)
CN_DAY = re.compile(r"(?<!\d)(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
CN_ACTION = re.compile(r"^(?:起(?!至|到)|[，,]?(?:将|正式|开始|全面|强制|逐步|陆续){0,3}"
                       r"(?:生效|实施|施行|执行|适用|暂停|启用|结束|届满|终止|截止|上调|下调|调整))"
                       r"|^[^。，,；;]{0,22}(?:强制适用|正式实施|正式生效)")
EN_MONTHS = ("january","february","march","april","may","june",
             "july","august","september","october","november","december")
EN_DAY = re.compile(r"\b(?:starting|effective(?:\s+(?:from|on|as of))?|as of|beginning|takes effect on|"
                    r"deadline(?: is| of)?|expires? on)\s+("+"|".join(EN_MONTHS)+r")\s+(\d{1,2}),?\s+(20\d{2})\b",re.I)


def mentioned_dates(text, asof):
    """日期仅用于查找原报道。没有明确年份、动作或业务语境就跳过。"""
    if "20" not in text or "�" in text or not DATE_CONTEXT.search(text):
        return []
    dates = set()
    for pattern in (CN_DAY, EN_DAY):
        for m in pattern.finditer(text):
            if pattern is CN_DAY:
                tail = re.sub(r"\s+", "", text[m.end():m.end()+30])
                if not CN_ACTION.search(tail) and not re.search(r"(?:截止日(?:期)?为|截止至|有效期至)\s*$",text[:m.start()]):
                    continue
                year, month, day = map(int,m.groups())
            else:
                year, month, day = int(m[3]), EN_MONTHS.index(m[1].lower())+1, int(m[2])
            try:
                when = date(year,month,day)
            except ValueError:
                continue
            if asof <= when <= asof+timedelta(days=365):
                dates.add(when.isoformat())
    return sorted(dates)


def date_leads(con,batch,asof):
    """按所选批次回看当时可见的近期日期线索，单独展示，不自动写入公告。"""
    found = {}
    for row in query(con,{},batch,asof-timedelta(days=119),asof+timedelta(days=1)):
        for when in mentioned_dates(row["title"]+"。"+row["summary"],asof):
            source = BY_KEY[row["source"]]
            found.setdefault((when,row["signature"]),dict(
                date=when,title=row["title"],summary=row["summary"],url=row["url"],
                published=row["day"],source=source.name,kind=source.kind,id=row["id"]))
    return sorted(found.values(),key=lambda d:d["date"])


def watch(con,params):
    if set(params)-{"batch","day","mode"}:
        raise ValueError("经营观察参数无效")
    batch = snapshot(con,params.get("batch"))
    today = local_day(time.time())
    completed = con.execute("SELECT finished FROM batch WHERE id=?",(batch,)).fetchone()
    asof = min(today,local_day(completed[0])) if completed else today
    mode = params.get("mode","day")
    anchor = as_date(params.get("day") or str(asof))
    if mode not in ("day","week","month"):
        raise ValueError("观察周期无效")
    first, after = bounds(mode,anchor)
    until = min(asof,after-timedelta(days=1))
    sections = {key:[] for key in LENSES}
    counts = dict.fromkeys(LENSES,0)
    for _,group in groupby(query(con,{},batch,first,until+timedelta(days=1)),key=lambda r:r["day"]):
        daily = merge_day(group)
        for name in sections:
            items = [row for row in daily if matches(name,row)]
            counts[name] += len(items)
            if items:
                sections[name].append(max(items,key=milestone_score))
    reports = []
    for name,rows in sections.items():
        samples = [p["lead"] for p in milestones(rows)] if len(rows)>1 else rows
        reports.append(dict(name=name,count=counts[name],days=len(rows),items=samples,
                            scope=LENSES[name],guide=GUIDES[name]))
    return dict(batch=batch,mode=mode,anchor=str(anchor),start=str(first),end=str(after-timedelta(days=1)),
                until=str(until),sections=reports,indicators=indicators(con,batch,until),
                rules=dict(calendar(today),asof=str(asof),batch=batch,leads=date_leads(con,batch,asof)))
