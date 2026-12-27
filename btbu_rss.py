#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""北工商网站 -> RSS/Atom 聚合。依赖: pip install requests beautifulsoup4 feedgen lxml pyyaml
用法: python3 btbu_rss.py [--pages N] [--out-dir DIR]
输出 feed.html(RSS 2.0) 与 atom.html(Atom 1.0)，文件名与 workflow 保持一致；
综合 feed.html/atom.html 只放公共通知（教务处/图书馆等），且综合/公共每个栏目只抓第一页、不翻页；
各学院（标 college: true）不进综合，仅单独生成 <slug>_feed.html / <slug>_atom.html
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


def extract_title(a):
    """标题节点优先级：div.title(经济/商学院) > h3/h4(语传) > p.gpArticleTitle(gp 系) > p，
    再回退锚点全文；末尾粘连的日期一并去掉。"""
    nd = (a.find("div", class_="title") or a.find("h3") or a.find("h4")
          or a.find("p", class_="gpArticleTitle") or a.find("p"))
    title = (nd or a).get_text(" ", strip=True)
    # 去掉标题末尾粘连的日期（YYYY[.-/年]M[.-/月]D日 / 裸 MM-DD），不误伤标题中间的 2026 等
    title = re.sub(r"[\s\[（(]*\d{4}\s*[年.\-/]\s*\d{1,2}(?:\s*[月.\-/]\s*\d{1,2}\s*日?)?[\s\]）)]*$", "", title)
    title = re.sub(r"[\s\[（(]*\d{1,2}\s*[.\-/]\s*\d{1,2}[\s\]）)]*$", "", title)
    return title.strip()


def extract_date(a):
    """统一收口四类日期模板，向后兼容教务处/图书馆/校医院/网信/体育/新闻网。
    返回 YYYY-MM-DD 或 MM-DD（无年份，交给 to_rfc822 补年份），失败返回空串。"""
    parent_txt = a.parent.get_text(" ", strip=True) if a.parent else ""
    # A. month/day 拆分：经济学院 div.day(12.23)+div.month(2026)；新闻网 div.month(2026.11)+div.day(13)
    day = a.find("div", class_="day") or (a.parent.find("div", class_="day") if a.parent else None)
    month = a.find("div", class_="month") or (a.parent.find("div", class_="month") if a.parent else None)
    if day and month:
        # 注意：合并顺序必须是 month 在前、day 在后——
        # 校园公告/新闻网是 month="2026.12"+day="24"(年在月块里)，经济学院是 month="2026"+day="12.23"(年在月块里)，
        # 两者都是"月块含年(月)"，故 month 块数字须排在 day 块前，否则 xygg 会被拼成 2026-24-12
        toks = re.findall(r"\d+", month.get_text() + " " + day.get_text())
        year = next((t for t in toks if len(t) == 4), None)
        rest = [t for t in toks if len(t) != 4]           # 余下即 月、日
        if year and len(rest) >= 2:
            return f"{int(year):04d}-{int(rest[0]):02d}-{int(rest[1]):02d}"
    txt = a.get_text(" ", strip=True) + " " + parent_txt
    # B. 中文年月日：商学院 2026年12月24日
    m = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", txt)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    # C. gpArticleDate 节点（教务/多数学院/食品），文本里再抽日期
    de = a.find(class_="gpArticleDate") or (a.parent.find(class_="gpArticleDate") if a.parent else None)
    if de:
        s = re.sub(r"[.\s]", "-", de.get_text(strip=True)).strip("-")
        mm = re.search(r"\d{4}-\d{1,2}-\d{1,2}", s)
        if mm:
            return mm.group()
        mm = re.search(r"\d{1,2}-\d{1,2}", s)
        if mm:
            return mm.group()
    # D. 无年份 rightDate：法学 span.rightDate="12/15" -> MM-DD
    rd = a.find("span", class_="rightDate") or (a.parent.find("span", class_="rightDate") if a.parent else None)
    if rd:
        mm = re.search(r"(\d{1,2})[.\-/](\d{1,2})", rd.get_text())
        if mm:
            return f"{int(mm.group(1)):02d}-{int(mm.group(2)):02d}"
    # E. 通用 年月日：马院 [2026-12-16]、语传、其余散站
    m = re.search(r"(\d{4})[年.\-/]\s*(\d{1,2})[月.\-/]\s*(\d{1,2})", txt)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return ""


# 选择器兜底链：站点自带 list_selector 优先，命中为空再依次试通用写法
FALLBACK_SELECTORS = ["ul.block-list li a", "ul.gp-article-list li a",
                      "div.news_list li a", ".list-item a", "ul.list li a"]

def parse_site(site, max_pages=1):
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
                title = extract_title(a)
                date = extract_date(a)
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


def _make_feedgen(title):
    fg = FeedGenerator()
    fg.title(title)
    fg.link(href=CFG["home"], rel="alternate")
    fg.language("zh-CN")
    fg.id(CFG["home"])             # feed 级别的唯一 id
    return fg


def _fill_entries(fg, items):
    """把 (title, link, date) 列表写入 fg，并按日期倒序（无日期排最后）。"""
    items = sorted(items, key=lambda x: x[2] or "", reverse=True)
    for title, link, date in items:
        fe = fg.add_entry()
        fe.title(title)
        fe.link(href=link)
        fe.id(link)                # ← 关键：guid/id
        fe.description(title)
        fe.content(title)          # Atom 需要 content；部分 feedgen 版本缺 content 时 atom_file 会报错
        r = to_rfc822(date)
        if r:
            fe.published(r)
            fe.updated(r)


def build_feed(max_pages=1, out_dir="."):
    fg = _make_feedgen("北京工商大学 · 通知公告聚合")
    fg.description(CFG.get("desc", "北京工商大学多站点通知聚合"))

    collected, seen = [], set()
    # 每个配了 slug 的站点单独攒一份 (display_title, [(t,l,d)]) -> 产出 <slug>_feed.html / <slug>_atom.html
    groups = {}
    for site in CFG["sites"]:
        slug = site.get("slug")
        is_college = bool(site.get("college"))   # college: true 的站点=学院，不进综合、只出独立源
        gitems = []
        try:
            mp = site.get("max_pages", max_pages)   # 站点级覆盖：学院配 max_pages:1 只抓一页
            for title, link, date in parse_site(site, mp):
                if link in seen:   # 全局按 link 去重，跨栏目也不重复
                    continue
                seen.add(link)
                gitems.append((title, link, date))
                if not is_college:   # 学院通知不进综合 feed.html/atom.html，综合只放公共通知
                    collected.append((title, link, date))
        except Exception as e:
            log.error("site error %s %s", site.get("base"), e)   # 单站失败不影响整体
        if slug and is_college:      # 公共栏目不再单独生成订阅源，只有学院出独立源
            groups[slug] = (site.get("category") or slug, gitems)

    # 按日期倒序（无日期的排最后），让订阅端优先看到最新内容
    collected.sort(key=lambda x: x[2] or "", reverse=True)

    for title, link, date in collected:
        fe = fg.add_entry()
        fe.title(title)
        fe.link(href=link)
        fe.id(link)                # ← 关键：guid/id
        fe.description(title)
        fe.content(title)          # Atom 需要 content；部分 feedgen 版本缺 content 时 atom_file 会报错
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
    log.info("综合源完成，共 %d 条 -> %s / %s", len(collected), rss_path, atom_path)

    # 独立订阅源：<slug>_feed.html / <slug>_atom.html（如 caai_feed.html）
    n_group = 0
    for slug, (disp, items) in groups.items():
        gfg = _make_feedgen("北工商 · " + disp)
        gfg.description(disp + " 通知自动聚合")
        _fill_entries(gfg, items)
        gfg.rss_file(os.path.join(out_dir, slug + "_feed.html"), pretty=True)
        gfg.atom_file(os.path.join(out_dir, slug + "_atom.html"), pretty=True)
        n_group += 1
    log.info("独立订阅源完成，共 %d 个（每个 _feed/_atom 两份）", n_group)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="北工商网站 RSS/Atom 聚合")
    ap.add_argument("--pages", type=int, default=1, help="每个栏目最多抓取页数（默认 1：综合/公共只抓第一页，不翻页）")
    ap.add_argument("--out-dir", default=".", help="输出目录")
    args = ap.parse_args()
    try:
        build_feed(args.pages, args.out_dir)
    except Exception as e:
        log.fatal("fatal: %s", e)
        sys.exit(1)
