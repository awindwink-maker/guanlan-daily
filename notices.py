"""人工核对的公开公告摘记。时间类型来自证据，不能用当前时钟推断实际执行。"""
from datetime import date

CHECKED = "2026-12-29"
DY = "https://school.jinritemai.com/doudian/web/article/"
NOTICES = (
    dict(key="eu-eudr", platform="欧盟委员会", title="欧盟零毁林法规分阶段适用",
         date="2026-12-30", kind="首批适用日", issued="欧委会专题页列示时间表",
         scope="涉及木材、橡胶、咖啡等七类商品及附件所列部分制品。此日期针对大中型企业和受欧盟木材法规覆盖的微型、小型企业。",
         before="已有木材法规的过渡安排。企业规模、产品清单和经营角色都会影响适用范围。",
         change="欧委会另列一般微型、小型企业的日期为 2027 年 6 月 30 日，授权法案新增产品为 2027 年 12 月 30 日。不同批次需分别核对。",
         action="核对产品编码、经营角色和企业类型。先查法规附件，再确认供应商能否提供产地及尽调材料。",
         links=[("欧委会适用范围及日期","https://environment.ec.europa.eu/topics/forests/eu-deforestation-regulation-eudr_en")]),
    dict(key="dy-categories", platform="抖音电商", title="限制推广类目拟同步更名",
         date="2026-12-31", kind="公示预计", issued="2026-12-23 公示",
         scope="涉及限制推广商品的创作者，以及与其合作的商家。",
         before="部分商品类目已更名，规则内仍有旧名称。",
         change="公示拟把对应类目改为新名称，未说明全面收紧资格。公示至 12 月 30 日，通知写明预计次日生效，附件另有日期，须再核正式版。",
         action="核对合作达人的类目名称和推广权限，保留新旧名称对照。",
         links=[("公示原文",DY+"aJvLHzjFjZjh?from_school=1&should_full_screen=1&should_hide_bottom_nav=1")]),
    dict(key="cn-tariff", platform="国务院关税税则委员会", title="部分进口税率和税目调整",
         date="2027-01-01", kind="公告生效日", issued="2026-12-28 发布",
         scope="有进口业务、且商品列在相应税目或税率表内的经营者。",
         before="各商品原税率不同，公告未给出统一的增减幅度。",
         change="税委会公告 2026 年第 7 号列明调整起始日。进口暂定税率、税目变化及优惠安排分列在附件中。",
         action="按商品编码、原产地和贸易方式核对附件，再向报关人员确认适用税率。",
         links=[("公告及附件","https://gss.mof.gov.cn/gzdt/zhengcefabu/202612/t20261228_4007457.htm")]),
    dict(key="shopify-tax", platform="Shopify", title="Shopify Tax 服务费免费额度不再每年重置",
         date="2027-01-01", kind="公告生效日", issued="2026-11-11 发布",
         scope="使用 Shopify Tax 的店铺。这里讨论的是平台服务费，商品应缴税款另计。",
         before="免费额度按自然年重置。",
         change="每家店按开店以来全球累计销售额判断，门槛为 10 万个计价货币单位，币种按店铺所在地确定。达到门槛后符合条件的订单计费，单笔费率及已有年度封顶不变。",
         action="按店核实计价币种、累计销售额和适用订单，复核来年费用预算。",
         links=[("商家更新原文","https://changelog.shopify.com/posts/shopify-tax-free-discount-will-no-longer-reset-annually")]),
    dict(key="us-bundles", platform="亚马逊美国站", title="商品捆绑要求扩大，部分整改期从通知日算起",
         date="2027-01-11", kind="公告生效日", issued="平台先发政策，再补充宽限期说明",
         scope="以同一个 ASIN 上架的多数捆绑商品。同款多件装另有规则。虚拟捆绑、获授权的重新包装等有例外。",
         before="部分亚马逊物流捆绑商品和高销量消耗品捆绑商品已有宽限期。",
         change="多数捆绑商品须由原品牌或制造商包装。平台识别后，通常自违规通知起有 30 天处理或售完库存。品牌方举报时可能没有宽限期。",
         action="逐个核对组合、包装主体与授权。以各自的违规通知记录处理期限，持续检查账户状况。",
         links=[("补充说明","https://sellercentral.amazon.com/seller-forums/discussions/t/845c15e6-c47b-4dd5-b515-c0dea03fd087"),
                ("政策原文","https://sellercentral.amazon.com/seller-forums/discussions/t/da850a57-839d-4e38-a96f-298dbc450b69")]),
    dict(key="us-fba", platform="亚马逊美国站", title="五个费用分类退出低价 FBA 费率",
         date="2027-01-15", kind="公告生效日", issued="帮助页未标发布日期",
         scope="美国站使用亚马逊物流、售价低于 10 美元的商品。其他站点需单独核对。",
         before="按帮助页说明，至 2027 年 1 月 14 日，低于 10 美元的商品自动享受低价配送费率。",
         change="汽车及户外动力设备、小型电器、乐器及影音制作、媒介类商品和电脑改按 10 至 50 美元档计费。其余费用分类保留低价费率。",
         action="按费用分类筛选商品，再按尺寸和重量复核每件配送费。不要只看前台类目。",
         links=[("美国站费用说明","https://sellercentral.amazon.com/help/hub/reference/external/GJTAVU7P2W2VE8Q9?locale=en_us")]),
    dict(key="cn-logistics", platform="全国标准信息公共服务平台", title="物流企业业务平台及数据管理两项推荐性国标",
         date="2027-06-01", kind="标准实施日", issued="2026-11-30 发布",
         scope="建设业务系统、管理物流数据的物流企业。两项标准均标为推荐性。",
         before="标准平台列出两项新标准的发布日期和实施日期，未在此作新旧条款比较。",
         change="GB/T 46239.2-2026 对应业务平台要求，GB/T 46239.3-2026 对应数据管理要求。两项标准同日实施。",
         action="与仓配服务商核对合同是否引用这两项标准，再检查订单、运单和结算数据的接口约定。",
         links=[("业务平台要求","https://std.samr.gov.cn/gb/search/gbDetailed?id=QeTgJT2XukE%3D&mode=p"),
                ("数据管理要求","https://std.samr.gov.cn/gb/search/gbDetailed?id=61B74BF6F1B63800E06397BE0A0A8F4E")]),
    dict(key="dy-offsite", platform="抖音电商", title="多次诱导站外交易的处置加重",
         date="2026-12-28", kind="正式页更新", issued="2026-12-18 公示",
         scope="商家在一个自然年内第六次及以上诱导第三方交易。创作者另有处置栏，高危商品等另有适用条件。",
         before="平台周报列出的原措施包括停业整顿 3 天、冻结货款并停止结算 30 天。",
         change="正式细则现列有店铺清退、货款冻结且停结算 180 天、体验保证金冻结 180 天及限制登录飞鸽等措施。公示原预计 12 月 26 日生效，所列日期为正式页更新日。",
         action="排查客服话术、包裹卡和直播引导，按自然年核对违规记录，个案以平台通知为准。",
         links=[("正式细则",DY+"aHq5uvgaYmeC?biz_from=rule_center_entry_new&btm_ppre=a0.b0.c0.d0&btm_pre=..c0.d0"),
                ("修订公示",DY+"aJvHAEqeamfp"),("平台周报",DY+"aJvaAP3nQ5yu")]),
    dict(key="shopify-auth", platform="Shopify", title="部分退换货和订阅应用调整身份验证要求",
         date="2026-12-01", kind="公告生效日", issued="2026-06-17 发布",
         scope="申请或保持 Built for Shopify 认证、并提供买家自助服务的退换货或订阅应用。",
         before="本条为认证要求调整，公告没有逐项列出旧的登录方案。",
         change="相关应用须使用 Customer Account API 验证买家身份，未满足可能失去认证标志。",
         action="如店铺使用此类应用，可向提供方核对认证状态，并检查退换货和订阅入口。",
         links=[("开发者公告","https://shopify.dev/changelog/posts/built-for-shopify-requirements-for-returns-and-exchanges-and-subscription-apps")]),
    dict(key="cn-platform-price", platform="国家发展改革委等三部门", title="平台收费变动须公开征求商家意见",
         date="2026-04-10", kind="公告生效日", issued="2025-12-20 网信网刊载",
         scope="境内平台经营者与平台内经营者。以下摘记聚焦平台向商家收费的第六条。",
         before="本条仅摘记《互联网平台价格行为规则》本次明确的流程。",
         change="新增或调整收费项目、规则或标准等，平台应在首页显著位置向商家公开征求意见，至少七日。对商家有重大影响的，还应制定合理过渡措施。",
         action="收到费率调整时，记录公示位置、征求意见期和过渡安排，再核对适用协议。",
         links=[("规则全文","https://www.cac.gov.cn/2025-12/20/c_1767870953332182.htm")]),
)


def calendar(today):
    upcoming, past = [], []
    for record in NOTICES:
        when = date.fromisoformat(record["date"])
        diff = (when - today).days
        # Reaching an advertised date does not certify deployment. Even a provisional date
        # stays provisional until a subsequent primary source is checked.
        entry = dict(record, days=diff, checked=record.get("checked", CHECKED))
        (upcoming if diff >= 0 else past).append(entry)
    return dict(upcoming=sorted(upcoming,key=lambda r:r["date"]),
                past=sorted(past,key=lambda r:r["date"],reverse=True),
                today=str(today), checked=CHECKED)
