# 观澜 · 全球简报

[今天的简报](https://awindwink-maker.github.io/guanlan-daily/) · [本周回顾](https://awindwink-maker.github.io/guanlan-daily/#?mode=week) · [本月回顾](https://awindwink-maker.github.io/guanlan-daily/#?mode=month) · [历史档案](https://awindwink-maker.github.io/guanlan-daily/#?mode=archive) · [更新记录](https://github.com/awindwink-maker/guanlan-daily/actions/workflows/pages.yml)

观澜把国内和国际的 AI、电商、政治、科技、经济报道放在同一份中文简报中。网页公开，无需登录。打开报道可阅读来源短摘，点击原文可到发布方核对。

## 怎么读

- 点日报里的日历选一天，或用周报、月报看一段时间的变化。日期统一按北京时间计算，每周从周一开始。
- 点「国内外速览」看同一主题下的国内与国际报道。搜索框可跨期查找平台、公司、技术或政策。点「经营观察」查看平台动态、成本与供应链、消费与同行、AI 应用、宏观与政策。
- 在「来源与设置」查看各频道的收录状态，按收录日期回看指定版本。早期内容取决于来源可提供的历史长度。文章的发布日期和本站的收录时间可能不同。
- 「本轮变化」列出新收录和修订的内容。可以导出当前结果为离线网页或 JSON，浏览器收藏只保存在当前设备，清除网站数据会移除收藏。

## 自动更新与范围

GitHub Actions 计划每小时第 17 分钟读取公开订阅和固定的公开检索入口。GitHub 可能延后或跳过一次计划。页面标注上次实际收录时间，「检查新版」只检查已发布的数据。整个流程无需个人电脑、模型、外部数据库或人工发起采集。

- 公开来源配置与分类规则在 `sources.py`。按规范链接记录更新，合并部分同日同标题报道和对应的中英文版本。主题允许交叉，报道数不等于事件数。英文来源保留原文。
- 只保留标题、短摘、原文链接、发布时间以及用于归档和展示的元数据。摘要可能截断，标签与焦点由规则筛选，可能有遗漏或误分。准确内容、适用对象与生效时间请以原文为准。
- 「规则日历」里带核对日期的公告摘记由人工维护，和自动识别的日期线索分开。平台规则未全部覆盖。
- 个别来源失败时保留已收录的内容。自动流程只向 `history/年-月/` 追加一份公开增量，重建临时索引并核对回放结果。页面构建和检查通过后，才将静态文件交给 GitHub Pages。每次更新均可从 Git 记录核对。
- 遇到短暂的网络故障会有限重试。若页面已经打开，断网时可继续阅读已加载的内容，尚未载入的其他月份和原文需要联网才能打开。

## 复现一次只读构建

使用 Python 3.13 和 Node.js 22，无需安装第三方依赖。在仓库根目录执行，`_site` 需要为空或尚未创建。

```sh
python -B -m unittest discover -s tests -v
python -B -m hosted.build
node hosted/check.cjs _site
```

产物是 `_site`。直接读取已有历史不会访问新闻源。在线构建及其权限见 [.github/workflows/pages.yml](.github/workflows/pages.yml)。网页、订阅源和原文都可能受网络、地区或发布方调整影响。
