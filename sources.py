"""固定的公开订阅入口，以及用于阅读筛选的本地标签规则。"""
from typing import NamedTuple
from urllib.parse import urlencode
import json
import re

from archive import TOPICS


class Source(NamedTuple):
    key: str
    name: str
    url: str
    category: str
    area: str = "国内"
    kind: str = "媒体"
    lang: str = "zh"


def market_url(term):
    # 固定门户的公开标题检索。阅读器内的用户检索不会发送到此处。
    item_type = "cmsArticleWebOld"
    spec = {"uid":"", "keyword":term, "type":[item_type], "client":"web",
            "clientType":"web", "clientVersion":"curr",
            "param":{item_type:{"searchScope":"title", "sort":"time", "pageIndex":1,
                                "pageSize":80, "preTag":"<em>", "postTag":"</em>"}}}
    params = urlencode({"cb":"Daybook", "param":json.dumps(spec, ensure_ascii=False,
                                                          separators=(",",":"))})
    return "https://search-api-web.eastmoney.com/search/jsonp?" + params


FEEDS = (
    Source("cn", "中新网 · 时政", "https://www.chinanews.com.cn/rss/china.xml", "政治"),
    Source("world", "中新网 · 国际", "https://www.chinanews.com.cn/rss/world.xml", "国际综合", "国际"),
    Source("biz", "中新网 · 财经", "https://www.chinanews.com.cn/rss/finance.xml", "综合"),
    Source("it", "IT之家", "https://www.ithome.com/rss", "科技"),
    Source("qbit", "量子位", "https://www.qbitai.com/feed", "AI"),
    Source("kr", "36氪 · 文章", "https://www.36kr.com/feed-article", "综合"),
    Source("flash", "36氪 · 快讯", "https://www.36kr.com/feed-newsflash", "综合"),
    Source("ifanr", "爱范儿", "https://www.ifanr.com/feed", "科技"),
    Source("tmt", "钛媒体", "https://www.tmtpost.com/rss.xml", "综合"),
    Source("product", "人人都是产品经理", "https://www.woshipm.com/feed", "综合", kind="专栏"),
    Source("un", "联合国新闻", "https://news.un.org/feed/subscribe/zh/news/all/rss.xml", "国际综合", "国际", "机构"),
    Source("openai", "OpenAI", "https://openai.com/news/rss.xml", "AI", "国际", "官方", "en"),
    Source("deepmind", "Google DeepMind", "https://deepmind.google/blog/rss.xml", "AI", "国际", "官方", "en"),
    Source("shop", "Practical Ecommerce", "https://www.practicalecommerce.com/feed", "电商", "国际", "专栏", "en"),
    Source("retail", "Retail Dive", "https://www.retaildive.com/feeds/news/", "零售", "国际", "媒体", "en"),
    Source("bbc", "BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "国际综合", "国际", "媒体", "en"),
    Source("tc", "TechCrunch", "https://techcrunch.com/feed/", "科技", "国际", "媒体", "en"),
    Source("stats", "国家统计局", "https://www.stats.gov.cn/sj/zxfb/rss.xml", "经济", kind="官方"),
    Source("fed", "美联储 · 货币政策", "https://www.federalreserve.gov/feeds/press_monetary.xml", "经济", "国际", "官方", "en"),
    Source("shoplog", "Shopify 商家更新", "https://changelog.shopify.com/feed.xml", "电商", "国际", "官方", "en"),
    Source("d360", "Digital Commerce 360", "https://www.digitalcommerce360.com/feed/", "电商", "国际", "媒体", "en"),
    Source("scx", "Supply Chain Xchange", "https://www.thescxchange.com/feeds/feed.rss", "供应链", "国际", "媒体", "en"),
    Source("scd", "Supply Chain Dive", "https://www.supplychaindive.com/feeds/news/", "供应链", "国际", "媒体", "en"),
    Source("oa-zh", "OpenAI 中文", "https://openai.com/zh-Hans-CN/news/rss.xml", "AI", "国际", "官方"),
    Source("awscn", "AWS 中文博客", "https://aws.amazon.com/cn/blogs/china/feed/", "科技", "国际", "官方"),
    Source("lf", "雷峰网", "https://www.leiphone.com/feed", "综合"),
    Source("mittr", "MIT Technology Review", "https://www.technologyreview.com/feed/", "科技", "国际", "媒体", "en"),
    Source("cw-amz", "出海网 · 亚马逊", "https://open.chwang.com/rss/tag/amazon", "电商", "国际"),
    Source("cw-temu", "出海网 · Temu", "https://open.chwang.com/rss/tag/temu", "电商", "国际"),
    Source("cw-tk", "出海网 · TikTok Shop", "https://open.chwang.com/rss/tag/tiktokshop", "电商", "国际"),
    Source("cw-log", "出海网 · 跨境物流", "https://open.chwang.com/rss/tag/logistics_services_news", "电商", "国际"),
) + tuple(Source("em-" + key, "东方财富 · " + term, market_url(term), category, kind="聚合")
          for key,term,category in [
              ("ec","电商","电商"), ("tb","淘宝","电商"), ("jd","京东","电商"),
              ("pdd","拼多多","电商"), ("policy","国务院","政治"), ("chip","芯片","科技")
          ])
BY_KEY = {s.key: s for s in FEEDS}
ECON = re.compile(r"关税|流通领域|宏观经济|货币政策|居民消费|失业率|采购经理指数|社会消费品|零售总额|生产资料|工业生产者|国内生产总值|进出口总值|央行|汇率|降息|加息|利率决议|通胀|美联储|货运价格|集装箱运价|\b(?:GDP|CPI|PPI|PMI|FOMC)\b|inflation|monetary policy|interest rates?|tariffs?|federal reserve",re.I)

AI = re.compile(r"(?<![a-z])ai(?![a-z])|人工智能|大模型|智能体|算力|智算|机器学习|具身智能|神经网络|深度学习|多模态|生成式|大语言模型|大语言模式|推理模型|模型训练|豆包|通义千问|文心一言|百炼|混元|智谱|千问|扣子编程|宇树|深度求索|摩尔线程|英伟达|OpenAI|DeepSeek|LLM\b|Gemini|Qwen|Claude|Grok\b|GPT[\s\d.-]|Anthropic|Nvidia|DeepMind|ChatGPT|machine learning|artificial intelligence|agentic|robotics|copilot", re.I)
SHOP = re.compile(r"电商|电子商务|零售|网购|直播带货|带货直播|店播|直播间|网络购物|网店|包裹量|快递|履约|仓配|本地生活|即时配送|外卖|团购|商家|平台佣金|免邮|退货|网售|大促|双11|双十一|618大促|跨境物流|平台规则|拼多多|多多买菜|京东|淘宝|天猫|淘天|抖音商城|抖音小店|抖店|微信小店|小红书电商|得物|菜鸟网络|唯品会|美团|饿了么|1688|速卖通|亚马逊卖家|出海卖家|沃尔玛|盒马|TikTok\s*Shop|Temu|Shein|Shopify|Shopee|Lazada|eBay|AliExpress|e-?commerce|marketplace|retailers?|shopping|merchants?|seller[ s]|online sales|walmart|checkout|fulfillment|shipping costs|Amazon (?!Web|cloud|AWS)", re.I)
POL = re.compile(r"总统|总理|首相|国会|政府|国家主席|白宫|外交|大使|议会|选举|议员|议长|政党|执政|内阁|国务卿|商务部|国务院|中共中央|人大常委会|全国人大|政协|国家发改委|市场监管总局|网信办|政治局|央行|意见稿|立法|法案|新规|政策|关税|出口管制|制裁|监管部门|停火|战争|谈判|军事|袭击|空袭|军方|冲突|驻军|北约|欧盟委员会|安理会|难民|维和|联合国秘书长|总干事|外交部|党派|政局|trade war|tariffs?|sanctions?|export control|government|president|minister|parliament|politic|diploma|election|ceasefire|conflict|missile|\bwar\b|regulator|congress|embassy|troops|military|invasion|Trump|peace talks|strike[s]?\b|White House|Nato\b|constitution|coalition|opposition|vote[sd]?\b|democra|protest|supreme court",re.I)
TECH = re.compile(r"科技|开发者|操作系统|硬件|芯片|光刻|通讯|通信|6G|5G|互联网|服务器|机器人|航天|卫星|火箭|半导体|显卡|电脑|软件|手机|智能驾驶|智驾|自动驾驶|无人机|新能源|电池|量子|科研|探测器|科学家|数据中心|新材料|生物技术|大科学|技术突破|算力|高铁|智能终端|车规|云计算|存储器|新一代|GPU|CPU|\bchip[s]?\b|satellites?|semiconductor|iPhone|batteries|battery|robot|science|computing|solar power|spacecraft|broadband|datacenter|data cent[er]+s?|technology",re.I)
CN = re.compile(r"中国|我国|国内|国产|国行|北京|上海|深圳|广州|香港|台湾|浙江|江苏|四川|广东|山东|华为|小米|阿里|百度|腾讯|京东|美团|字节跳动|抖音|淘宝|天猫|拼多多|比亚迪|蔚来|联想|荣耀|OPPO|vivo|科大讯飞|智谱|摩尔线程|DeepSeek|\bChina\b|Chinese",re.I)
WORLD = re.compile(r"国际|全球|海外|美国|美方|欧美|欧洲|欧盟|英国|法国|德国|日本|韩国|俄罗斯|俄方|乌克兰|古巴|加拿大|澳大利亚|印度|越南|非洲|泰国|东南亚|中东|伊朗|以色列|巴西|孟加拉|乌方|日方|联合国|亚马逊|美股|谷歌|苹果公司|苹果新|苹果将|苹果在|英伟达|甲骨文|微软|马斯克|特斯拉|三星|索尼|英特尔|特朗普|普京|OpenAI|ChatGPT|Anthropic|Google|SpaceX|NASA|Meta\b|Claude|TikTok|Gemini|iPhone|MacBook|iOS\s?\d|Amazon\b|Nvidia|Apple\b|Samsung|AMD\b|YouTube|Netflix",re.I)
NOISE = re.compile(r"(?:今日|限时|下单|券后|到手|史低|立减|特惠|京东价|直降|优惠券|好价|值得买|狂降|补贴后|内购价|低至).{0,12}(?:元|折|优惠|包邮|价)|开箱图赏|广告软文|早报[丨｜|]|早8点|氪星晚报|^早报|^晚报|^早讯|^午报|^早读|^早安|^晚安|^一图读懂今日|^今日头条|best deals|is on sale|at its best price",re.I)


def classify(source, title, summary):
    if source.key == "stats":
        # 价格指数的“上涨 1%”是统计指标，不能沿用证券行情过滤词。
        tags = ["电商"] if re.search("零售|电子商务|网上消费", title) else []
        return (*tags,"经济"), "国内"
    if source.key == "fed":
        return ("经济",), "国际"
    if NOISE.search(title):
        return (), source.area
    if source.key == "em-jd" and not re.search(r"(?<![南东])京东(?!方|路|站|城|大街|大道)",title):
        return (), source.area
    if re.search(r"芯片股|涨超|跌超|集体上涨|[涨跌漲]\d|指數收|收盘|早盘|尾盘|盘后|早班车|申购|配售|概念下跌|概念股|主力资金|^.{0,6}早报|拟出售.*(?:股|ADS)|证券投资|逆回购操作|公开发售|股权被冻结",title):
        return (), source.area
    if re.search(r"南极电商|股份回购|回购.{0,12}股|公告精选|日涨跌|增持|减持|跌停|涨停|持股比例|[股指]开盘|指数集体|[港美A]股早|融资余额|龙虎榜|ETF|单日净流|板块|恒指开盘|股东会|董秘|大宗交易|^.*早报[（丨｜|]", title, re.I):
        return (), source.area
    main = title + ' ' + summary[:88]
    flags = {
        "AI": bool(AI.search(main)) or source.category == 'AI',
        "电商": bool(SHOP.search(main)) or source.category in ('电商', '零售') or "物流数字化" in title,
        "政治": bool(POL.search(main)) or source.category == '政治',
        "科技": bool(TECH.search(title)) or source.category == '科技',
        "经济": bool(ECON.search(title)) or source.category in ('经济', '供应链'),
    }
    if source.key == "awscn":
        # The vendor's English name alone is not a signal about online retail.
        flags["电商"] = bool(re.search(r"卖家|售后|订单|履约|电商|零售|网购|退货|物流|店铺",main))
    if source.key == "cw-log":
        flags["经济"] = True
    # 综合国际源涵盖天气、体育等非目标内容，只有命中主题才纳入。
    area = source.area
    if flags["电商"] and not POL.search(title) and not re.search("商务部|国务院|监管总局|监管局|立法|新规",summary[:75]):
        flags["政治"] = False
    if source.key not in ("world", "un", "bbc", "cn", "openai", "oa-zh", "deepmind", "shoplog"):
        cn, overseas = CN.search(title), WORLD.search(title)
        if cn and not overseas:
            area = "国内"
        elif (overseas or re.search(r"苹果的|GPT-\d|英伟达|Grok\b|DOOGEE|Epic |Siri|Intel|AlphaFold",title,re.I)) and not cn:
            area = "国际"
    if source.key == "cn" and flags["科技"] and not POL.search(title):
        if re.search("审查调查|提起公诉|被查|纪委",title):
            flags["科技"] = False
        else:
            flags["政治"] = False
    return tuple(t for t in TOPICS if flags[t]), area


# 阅读专题可以交叉命中，只作用于查询。不会改写任何旧版的标题、摘要或主题。
LENSES = {
    "平台动态": "费用、准入、售后、配送规则与商家功能",
    "成本与供应链": "生产资料、运费、仓储和履约时效",
    "消费与同行": "零售数据、消费偏好及同业经营动向",
    "AI 应用": "客服、选品、内容、开发和业务流程中的工具",
    "宏观与政策": "消费价格、利率、关税及贸易政策",
}
PLATFORM = re.compile(r"平台规则|违规|公示|征集意见|新规|服务费|费率|佣金|扣点|保证金|退[换货款]|售后|商户|商家|店铺|卖家|准入|入驻|补贴|履约|发货|规则|抽成|物流政策|退款|上线|支付功能|免费送货|包邮|fees?|rules?|polic(?:y|ies)|seller|merchant|requirements?|refund|return|chargeback|checkout|fulfil+ment",re.I)
SUPPLY = re.compile(r"供应链|物流|仓储|海运|空运|航运|港口|运价|运费|快递|包裹|派费|配送|仓配|仓库|海外仓|库存|履约|生产资料|原材料|工业生产者|包装材料|清关|集装箱|运输成本|采购成本|关税|shipping|freight|inventory|logistic|warehouse|last.mile|supply chain|carriers?|tariff|deliver(?:y|ies)|fulfil+ment|parcel",re.I)
RETAIL = re.compile(r"社会消费品|居民消费|零售|消费趋势|以旧换新|消费市场|消费需求|消费者调查|销量|销售额|客单价|成交额|订单量|复购|营收|市场份额|用户规模|热销|爆款|畅销|品牌出海|大促|年货节|双十一|双11|促销|开店|开业|门店|关店|新店|首店|retail|sales|holiday shopping|shopper|consumer|orders|market share|discount|open.{0,10}stores?|revenue|\bGMV\b",re.I)
APPLICATION = re.compile(r"智能体|客服|售后|工作流|办公(?!厅|室)|智能助手|助理|翻译|选品|文案|营销|广告投放|商品图|图像生成|视频生成|生图|生成视频|智能搜索|AI\s*应用|工具|编程|代码|开发者工具|插件|自动化|智能眼镜|导购|购物|诊断|软件|企业服务|助手|agentic|\bagents?\b|assistant|shopping|creative|workflow|automation|automate|chatbot|developer tools|e-?commerce|\bcode\b|coding|customer service|productivity|\btools?\b|support bot|copilot|\bapps?\b|video generation",re.I)
POLICY = re.compile(r"财政部|市场监管总局|国家发改委|商务部|出口管制|进口限制|贸易协定|外贸政策|消费补贴|关税|海关总署|反倾销|贸易壁垒|出口退税|跨境支付|货币政策|trade (?:policy|deal|talks|truce|war)|export controls?|sanctions?|tariffs?", re.I)


def matches(lens, item):
    source, topics = item["source"], item["topics"]
    title, excerpt = item["title"], item["summary"][:90]
    if re.search("年终奖|薪酬|早报|晨报|投资主线|情报早班车|股票复牌",title):
        return False
    if lens == "平台动态":
        return source == "shoplog" or ("电商" in topics and bool(PLATFORM.search(title)))
    if lens == "成本与供应链":
        return source in ("scx","scd","cw-log") or bool(SUPPLY.search(title))
    if lens == "消费与同行":
        return source in ("d360","retail") or (
            ("电商" in topics or "经济" in topics or source=="stats") and bool(RETAIL.search(title)))
    if lens == "AI 应用":
        return "AI" in topics and bool(APPLICATION.search(title+" "+excerpt))
    if lens == "宏观与政策":
        return source in ("stats","fed") or (not re.search("黑客|被盗",title) and bool(ECON.search(title) or POLICY.search(title)))
    raise ValueError("专题无效")
