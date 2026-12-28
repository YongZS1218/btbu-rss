# 北工商 通知公告聚合 RSS / Atom（btbu-rss）

> 把北京工商大学各处（教务处、图书馆、各学院、校园公告等）分散在不同网站的通知公告，
> 自动抓取并聚合成标准的 RSS / Atom 订阅源，部署在 GitHub Pages，每 12 小时刷新一次。
> 同学只需把链接贴进 RSS 阅读器即可订阅，无需逐个网站挨个刷。

**项目主页：[https://yongzs1218.github.io/btbu-rss](https://yongzs1218.github.io/btbu-rss)**

**GitHub仓库地址：[https://github.com/YongZS1218/btbu-rss](https://github.com/YongZS1218/btbu-rss)**

---

## 目录

- 这是什么
- RSS 与 Atom 简介
- 工作原理
- 订阅源链接一览（公共综合源 / 各学院独立源）
- 如何订阅
- 常见问题
- 本地运行与自定义
- 项目结构
- 声明

---

## 这是什么

北工商的通知公告散落在学校官网、教务处、图书馆、各学院、书院等几十个独立站点，
格式各异、翻页规则不一，靠人工挨个访问很容易漏掉重要通知（选课、考试、报名截止等）。

本项目用一个 Python 脚本把这些站点统一抓取、清洗标题与日期，生成两类标准订阅源：

- **一个公共综合源**：教务处、图书馆、校医院、网信、校园公告、体育部等公共栏目合并在一起；
- **每个学院一个独立源**：你只需订阅自己所在学院 + 公共综合源，互不干扰、信息不冗余。

整个流程靠 GitHub Actions 免费定时运行，产物托管在 GitHub Pages，**0 服务器、0 费用、无需自建后端**。

---

## RSS 与 Atom 简介

RSS 和 Atom 都是 **“网站内容订阅”的 XML 标准格式**：网站把一条条内容（标题、链接、发布时间）
写进一个固定的 XML 文件，阅读器定时去拉取这个文件，有新条目就推送给你——这就是“订阅”的本质。

| 名称 | 全称 | 说明 |
| --- | --- | --- |
| **RSS** | Really Simple Syndication 2.0 | 最早、最普及的订阅格式，几乎所有阅读器都支持。 |
| **Atom** | Atom Syndication Format（RFC 4287） | 较新的替代标准，日期 / ID / 编码等规范更严谨，是 RSS 的演进版。 |

本项目对每个源**同时输出 RSS 和 Atom 两种格式**，你在阅读器里任选其一即可（通常效果一致）。

**订阅方式**：把下面「订阅源链接一览」里的链接复制进 RSS 阅读器（如 Inoreader、Folo、NetNewsWire、Feeder）的
“添加订阅 / Add feed”输入框即可。

> **为什么订阅文件是 `.html` 而不是 `.xml`？**
> GitHub Pages 对 `.xml` 的响应头缺少 `charset=utf-8`，会让中文乱码；改用 `.html` 后缀后，
> GitHub Pages 会按 UTF-8 返回，中文正常显示，而 RSS 阅读器依然能识别其中的 XML 内容。
> 这是规避 GitHub Pages 编码限制的小技巧，不影响订阅。

---

## 工作原理

```
各学院/部门官网 --爬取--> btbu_rss.py 清洗(标题/日期/翻页) --生成--> feed.html / *_atom.html
        ^                                                              |
        | 每 12 小时自动触发一次                                        v
   GitHub Actions(cron) ---------- git push ----------> GitHub Pages(对外提供订阅)
```

1. **抓取**：脚本读取 `sources.yaml` 里配置的每个站点，按 CSS 选择器提取列表项的标题、链接、日期。
2. **清洗**：统一处理各站不同的日期写法（`2026-12-25` / `2026.12.25` / 拆分式 `day+month` / 中文 `2026年12月24日` / 无年份 `12/15` 等）。
3. **生成**：公共栏目合并进综合 `feed.html` / `atom.html`；每个学院各自输出独立的 `<slug>_feed.html` / `<slug>_atom.html`。
4. **部署**：GitHub Actions 定时运行脚本并 `git push`，产物由 GitHub Pages 对外提供订阅。

---

## 订阅源链接一览

> 以下链接直接粘贴进阅读器即可订阅。

### 公共通知（综合源）

教务处、图书馆、校医院、网信中心、校园公告、体育部、微信·抖音等公共栏目统一聚合在这里，
**不单独拆分**。订阅下面这一对即可覆盖所有公共通知：

| 源 | 格式 | 链接 |
| --- | --- | --- |
| 公共通知（综合） | RSS 2.0 | `https://yongzs1218.github.io/btbu-rss/feed.html` |
| 公共通知（综合） | Atom 1.0 | `https://yongzs1218.github.io/btbu-rss/atom.html` |

综合源包含的公共栏目：

- 教务处 · 通知公告
- 教务处 · 质量保障-教学检查
- 教务处 · 人才培养-本科培养
- 教务处 · 教学运行-学籍管理
- 教务处 · 教学运行-选课管理
- 教务处 · 教学运行-考试管理
- 教务处 · 教学运行-成绩管理
- 教务处 · 教学运行-论文管理
- 图书馆 · 通知公告
- 图书馆 · 资源速递
- 校医院 · 通知公告
- 网信中心 · 通知公告
- 体育部 · 通知公告
- 学生处 · 通知公告
- 心理中心 · 通知公告
- 心理中心 · 新闻动态
- 学校官网 · 校园公告
- 学校官网 · 微信·抖音

### 各学院独立订阅源

每个学院独立成源，**互不进综合源**。选你所在学院的那一对订阅即可：

| 学院 | slug | RSS 订阅链接 | Atom 订阅链接 |
| --- | --- | --- | --- |
| 计算机与人工智能学院（计智） | `caai` | `https://yongzs1218.github.io/btbu-rss/caai_feed.html` | `https://yongzs1218.github.io/btbu-rss/caai_atom.html` |
| 数学与统计学院（数统） | `stxy` | `https://yongzs1218.github.io/btbu-rss/stxy_feed.html` | `https://yongzs1218.github.io/btbu-rss/stxy_atom.html` |
| 语言与传播学院（语传） | `yycb` | `https://yongzs1218.github.io/btbu-rss/yycb_feed.html` | `https://yongzs1218.github.io/btbu-rss/yycb_atom.html` |
| 创新书院 | `cxsy` | `https://yongzs1218.github.io/btbu-rss/cxsy_feed.html` | `https://yongzs1218.github.io/btbu-rss/cxsy_atom.html` |
| 求真书院 | `qzsy` | `https://yongzs1218.github.io/btbu-rss/qzsy_feed.html` | `https://yongzs1218.github.io/btbu-rss/qzsy_atom.html` |
| 数字书院 | `dc` | `https://yongzs1218.github.io/btbu-rss/dc_feed.html` | `https://yongzs1218.github.io/btbu-rss/dc_atom.html` |
| 经济学院 | `eco` | `https://yongzs1218.github.io/btbu-rss/eco_feed.html` | `https://yongzs1218.github.io/btbu-rss/eco_atom.html` |
| 商学院 | `sxy` | `https://yongzs1218.github.io/btbu-rss/sxy_feed.html` | `https://yongzs1218.github.io/btbu-rss/sxy_atom.html` |
| 食品与健康学院（食品） | `spxy` | `https://yongzs1218.github.io/btbu-rss/spxy_feed.html` | `https://yongzs1218.github.io/btbu-rss/spxy_atom.html` |
| 轻工科学与工程学院（轻工） | `slise` | `https://yongzs1218.github.io/btbu-rss/slise_feed.html` | `https://yongzs1218.github.io/btbu-rss/slise_atom.html` |
| 新材料与未来技术学院（新材料） | `samft` | `https://yongzs1218.github.io/btbu-rss/samft_feed.html` | `https://yongzs1218.github.io/btbu-rss/samft_atom.html` |
| 法学院 | `law` | `https://yongzs1218.github.io/btbu-rss/law_feed.html` | `https://yongzs1218.github.io/btbu-rss/law_atom.html` |
| 马克思主义学院（马院） | `marxism` | `https://yongzs1218.github.io/btbu-rss/marxism_feed.html` | `https://yongzs1218.github.io/btbu-rss/marxism_atom.html` |

**设计与艺术学院（设艺）** 官网仅限**校园网**访问，GitHub服务器无法连接，故**暂不提供**该院订阅源，敬请谅解。

> 💡 常见组合：**公共综合源 + 本院独立源**，两条订阅即可满足日常需求。

---

## 如何订阅

1. 打开任意 RSS/Atom 阅读器（Inoreader、Folo、The Old Reader、NewsBlur｜NetNewsWire、FeedMe、Feeder 等）。
2. 点“添加订阅 / Add subscription / Add feed”。
3. 粘贴上表中的链接，确认添加。
4. 之后有新通知会自动出现在阅读器里；数据每 12 小时刷新一次。

---

## 常见问题

- **订阅后中文乱码？** 请确认用的是本仓库 `.html` 结尾的链接（而非旧的 `.xml`），这是为绕过 GitHub Pages 编码问题。
- **新增学院后看不到？** Actions 推送新文件后，阅读器若有缓存，可“退订再重新订阅”或强制刷新。
- **某条通知日期显示不对？** 部分学院页面无年份，脚本会按当前年份智能补全，个别极端情况可能有偏差。
- **学院通知出现在综合源里了？** 不会——学院源已单独拆分，综合源只含公共栏目。

---

## 本地运行与自定义

```bash
# 安装依赖
pip install -r requirements.txt

# 本地运行（默认抓取并生成所有源到当前目录）
python btbu_rss.py

# 可选参数
python btbu_rss.py --pages 3 --out-dir .
```

**新增一个站点 / 学院**：只改 `sources.yaml`，无需动代码：

```yaml
# 新增学院（独立源）：给唯一 slug + college: true
- {base: https://xxx.btbu.edu.cn/, col: tzgg, slug: xxx, college: true, category: 某某学院, list_selector: "a:has(.gpArticleDate)", max_pages: 1}

# 新增公共栏目：不加 slug，会自动聚合进综合源
- {base: https://xxx.btbu.edu.cn/, col: tzgg, category: 某某部门-通知公告, list_selector: "ul.block-list li a"}
```

字段说明：`base` + `col` 拼出列表页地址；`slug` 决定生成的文件名；`college: true` 标记为学院源（单独成源、不进综合）；
`list_selector` 是提取列表项的 CSS 选择器（各站模板不同需对应调整）；`max_pages` 控制翻页数。

---

## 项目结构

```
btbu-rss/
|-- btbu_rss.py            # 抓取 + 清洗 + 生成订阅源的主脚本
|-- sources.yaml          # 站点配置（加站点只改这里）
|-- requirements.txt      # 依赖：requests / beautifulsoup4 / feedgen / lxml / pyyaml
|-- feed.html             # 公共综合源（RSS 2.0）
|-- atom.html             # 公共综合源（Atom 1.0）
|-- <slug>_feed.html      # 各学院独立源（RSS）
|-- <slug>_atom.html      # 各学院独立源（Atom）
|-- .github/workflows/
    |-- update-feed.yml   # GitHub Actions：每 12 小时抓取并推送
```

---

## 声明

- 本项目仅用于方便同学获取公开通知，抓取频率克制（礼貌抓取，带请求间隔与失败重试），不存储任何数据。
- 数据来源均为北京工商大学各站点的公开发布内容，版权归原发布单位所有。
