#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""北工商网站 -> RSS/Atom 聚合。依赖: pip install requests beautifulsoup4 feedgen lxml pyyaml
用法: python3 btbu_rss.py [--pages N] [--out-dir DIR]
输出 feed.html(RSS 2.0) 与 atom.html(Atom 1.0)，文件名与 workflow 保持一致
"""
import argparse, os, sys, time, email.utils, calendar, requests, urllib3, logging, re
from urllib.parse import urljoin
from datetime import datetime
from bs4 import BeautifulSoup
from feedgen.feed import FeedGenerator

import yaml

urllib3.disable_warnings()

# 日志配置：同时输出到控制台和文件，方便定时任务排查问题
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("btbu_rss.log", encoding="utf-8")
    ]
)
log = logging.getLogger(__name__)

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0"}
CFG_PATH = os.environ.get("BTBU_CFG", "sources.yaml")
# 多源配置：加新站点/学院/新闻网只改 sources.yaml，不碰代码
CFG = yaml.safe_load(open(CFG_PATH, encoding="utf-8"))

# 礼貌抓取：请求间隔 + 失败重试（指数退避），避免给对方服务器压力
REQ_DELAY = float(CFG.get("delay", 1.0))
MAX_RETRY = int(CFG.get("retry", 3))
# 全局默认翻页模板：教务处系用 index1.htm（无下划线），可被每个站点 page_pattern 覆盖
DEF_PATTERN = CFG.get("page_pattern", "index{p}.htm")


def fetch(url, warn=True):
    """带重试与退避的抓取；失败返回 None，不抛异常中断整个流程。"""
    for attempt in range(1, MAX_RETRY + 1):
        try:
            # 注意：部分校内站证书链不完整，verify=False 是临时方案
            # 生产环境建议配置 REQUESTS_CA_BUNDLE 指向正确证书
            r = requests.get(url, headers=HDR, timeout=15, verify=False)
            if r.status_code == 200:
                # 关键：别让 requests 用 ISO-8859-1 猜，让它按字节真实编码识别
                # 优先用页面 meta charset，猜不到再回退 apparent_encoding
                r.encoding = requests.utils.get_encoding_from_headers(r.headers) or r.apparent_encoding
                if "utf-8" in (r.text[:1024].lower()):
                    r.encoding = "utf-8"   # 北工商多数站是 UTF-8，含本页
                return r.text
            # 4xx/5xx 重试意义不大，直接放弃这一页
            if 400 <= r.status_code < 500:
                # 翻页到底的 404 属正常，不当作警告
                (log.warning if warn else log.info)("fetch http %s %s", r.status_code, url)
                return None
        except Exception as e:
            log.warning("fetch fail(%s/%s) %s %s", attempt, MAX_RETRY, url, e)
        time.sleep(REQ_DELAY * attempt)
    return None


def to_rfc822(d):
    """兼容 2026-12-25 / 2026/12/25 / 12-25 等常见写法，解析失败返回 None。"""
    if not d:
        return None
    d = d.strip().replace("/", "-").replace(".", "-")   # 兼容 2026.11.28 点分
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%m-%d"):
        try:
            dt = datetime.strptime(d, fmt)
            if fmt == "%m-%d":
                # 无年份时补当前年；若月份明显大于当前月（如抓到 12-31 而现在是 1 月），
                # 说明是去年的日期，年份减 1
                now = datetime.now()
                if dt.month > now.month or (dt.month == now.month and dt.day > now.day):
                    dt = dt.replace(year=now.year - 1)
                else:
                    dt = dt.replace(year=now.year)
            return email.utils.formatdate(calendar.timegm(dt.timetuple()), usegmt=True)
        except ValueError:
            continue
    return None


def page_url(site, p):
    """分页文件名可配置：默认 index.htm / index_1.htm，
    部分站点用 index_2.htm 起始或 ?page= 参数，在 yaml 里写 page_pattern 即可。
    所有分页逻辑统一收口到这里，parse_site 不再自行拼接。"""
    col = site["col"].rstrip("/") + "/"
    if p == 0:
        return urljoin(site["base"], col + "index.htm")
    pattern = site.get("page_pattern", DEF_PATTERN)
    return urljoin(site["base"], col + pattern.format(p=p))
    
# 选择器兜底链：站点自带 list_selector 优先，命中为空再依次试通用写法
FALLBACK_SELECTORS = ["ul.block-list li a", "ul.gp-article-list li a",
                      "div.news_list li a", ".list-item a", "ul.list li a"]

def parse_site(site, max_pages=3):
    items = []
    sel_main = site.get("list_selector")
    sels = [sel_main] + [s for s in FALLBACK_SELECTORS if s != sel_main] if sel_main else list(FALLBACK_SELECTORS)
    used_sel = None
    for p in range(max_pages):
        cur = page_url(site, p)  # 列表页完整URL，带 /col/ 目录
        html = fetch(cur, warn=(p == 0))   # 首页失败才 warning，翻页到底只是 info
        if html is None:
            # 第一页就失败直接跳过该站点；后续页失败说明翻页到底，正常退出
            if p == 0:
                log.warning("站点首页抓取失败，跳过: %s", cur)
            break
        soup = BeautifulSoup(html, "html.parser")
        added = 0
        loop_sels = sels if (p == 0 or not used_sel) else [used_sel]
        for sel in loop_sels:
            anchors = soup.select(sel)
            if not anchors:
                continue
            for a in anchors:
                pe = a.find("p")
                de = a.find("span", class_="gpArticleDate")
                title = (pe or a).get_text(" ", strip=True)
                if de:
                    date = de.get_text(strip=True)
                else:
                    # 先把点分日期统一成横线，再匹配
                    m = re.search(r"\d{4}-\d{1,2}-\d{1,2}", title.replace(".", "-"))
                    if not m and a.parent:   # 日期 span 在 a 外层的情况
                        m = re.search(r"\d{4}-\d{1,2}-\d{1,2}",
                                      a.parent.get_text(" ", strip=True).replace(".", "-"))
                    date = m.group() if m else ""
                    # 去掉标题末尾粘连的日期
                    title = re.sub(r"\s*\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}\s*$", "", title).strip()
                link = urljoin(cur, a.get("href", ""))  # 基准用列表页 cur，不是 site["base"]（站点根）
                if title and link:
                    cat = site.get("category")
                    label = f"[{cat}] {title}" if cat else title
                    items.append((label, link, date))
                    added += 1
            if added:
                used_sel = sel
                break
        if added == 0:
            break
        time.sleep(REQ_DELAY)
    return items

def build_feed(max_pages=3, out_dir="."):
    fg = FeedGenerator()
    fg.title("北京工商大学 · 通知公告聚合")
    fg.link(href=CFG["home"], rel="alternate")
    fg.language("zh-CN")
    fg.description(CFG.get("desc", "北京工商大学多站点通知聚合"))
    fg.id(CFG["home"])             # feed 级别的唯一 id

    collected, seen = [], set()
    for site in CFG["sites"]:
        try:
            for title, link, date in parse_site(site, max_pages):
                if link in seen:   # 全局按 link 去重，跨栏目也不重复
                    continue
                seen.add(link)
                collected.append((title, link, date))
        except Exception as e:
            log.error("site error %s %s", site.get("base"), e)   # 单站失败不影响整体

    # 按日期倒序（无日期的排最后），让订阅端优先看到最新内容
    collected.sort(key=lambda x: x[2] or "", reverse=True)

    for title, link, date in collected:
        fe = fg.add_entry()
        fe.title(title)
        fe.link(href=link)
        fe.id(link)                # ← 关键：guid/id
        fe.description(title)
        r = to_rfc822(date)
        if r:
            fe.published(r)
            fe.updated(r)

    # 输出 .html 后缀：GitHub Pages 对 .xml 的 UTF-8 支持不佳，
    # 用 .html 可确保浏览器正确渲染，同时 RSS 阅读器也能正常解析
    rss_path = os.path.join(out_dir, "feed.html")
    atom_path = os.path.join(out_dir, "atom.html")
    fg.rss_file(rss_path, pretty=True)     # RSS 2.0
    fg.atom_file(atom_path, pretty=True)   # Atom 1.0
    log.info("生成完成，共 %d 条 -> %s / %s", len(collected), rss_path, atom_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="北工商网站 RSS/Atom 聚合")
    ap.add_argument("--pages", type=int, default=3, help="每个栏目最多抓取页数")
    ap.add_argument("--out-dir", default=".", help="输出目录")
    args = ap.parse_args()
    try:
        build_feed(args.pages, args.out_dir)
    except Exception as e:
        log.fatal("fatal: %s", e)
        sys.exit(1)
