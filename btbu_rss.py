#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""北工商网站 -> RSS/Atom 聚合。依赖: pip install requests beautifulsoup4 feedgen lxml pyyaml
用法: python3 btbu_rss.py [--pages N] [--out-dir DIR]
输出 feed.html(RSS 2.0) 与 atom.html(Atom 1.0)，文件名与 workflow 保持一致
"""
import argparse, os, sys, time, email.utils, calendar, requests, urllib3
from urllib.parse import urljoin
from datetime import datetime
from bs4 import BeautifulSoup
from feedgen.feed import FeedGenerator

import yaml

urllib3.disable_warnings()

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0"}
CFG_PATH = os.environ.get("BTBU_CFG", "sources.yaml")
# 多源配置：加新站点/学院/新闻网只改 sources.yaml，不碰代码
CFG = yaml.safe_load(open(CFG_PATH, encoding="utf-8"))

# 礼貌抓取：请求间隔 + 失败重试（指数退避），避免给对方服务器压力
REQ_DELAY = float(CFG.get("delay", 1.0))
MAX_RETRY = int(CFG.get("retry", 3))


def fetch(url):
    """带重试与退避的抓取；失败返回 None，不抛异常中断整个流程。"""
    for attempt in range(1, MAX_RETRY + 1):
        try:
            r = requests.get(url, headers=HDR, timeout=15, verify=False)
            if r.status_code == 200:
                # 关键：别让 requests 用 ISO-8859-1 猜，让它按字节真实编码识别
                r.encoding = r.apparent_encoding
                return r.text
            # 4xx/5xx 重试意义不大，直接放弃这一页
            if 400 <= r.status_code < 500:
                print("fetch http", r.status_code, url)
                return None
        except Exception as e:
            print(f"fetch fail({attempt}/{MAX_RETRY})", url, e)
        time.sleep(REQ_DELAY * attempt)
    return None


def to_rfc822(d):
    """兼容 2026-12-25 / 2026/12/25 / 12-25 等常见写法，解析失败返回 None。"""
    if not d:
        return None
    d = d.strip().replace("/", "-")
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%m-%d"):
        try:
            dt = datetime.strptime(d, fmt)
            if fmt == "%m-%d":          # 无年份时补当前年
                dt = dt.replace(year=datetime.now().year)
            return email.utils.formatdate(calendar.timegm(dt.timetuple()), usegmt=True)
        except ValueError:
            continue
    return None


def page_url(site, p):
    """分页文件名可配置：默认 index.htm / index_1.htm，
    部分站点用 index_2.htm 起始或 ?page= 参数，在 yaml 里写 page_pattern 即可。"""
    col = site["col"].rstrip("/") + "/"
    if p == 0:
        return urljoin(site["base"], col + "index.htm")
    pattern = site.get("page_pattern", "index_{p}.htm")
    return urljoin(site["base"], col + pattern.format(p=p))


def parse_site(site, max_pages=3):
    items = []
    for p in range(max_pages):
        cur = page_url(site, p)          # 列表页完整URL，带 /col/ 目录
        html = fetch(cur)
        if not html:
            break
        soup = BeautifulSoup(html, "html.parser")
        added = 0
        for a in soup.select(site["list_selector"]):
            pe = a.find("p")
            de = a.find("span", class_="gpArticleDate")
            title = (pe or a).get_text(" ", strip=True)
            date = de.get_text(strip=True) if de else ""
            # ★ 关键改动：base 用 cur（列表页），不是 site["base"]（站点根）
            link = urljoin(cur, a.get("href", ""))
            if title and link:
                cat = site.get("category")
                label = f"[{cat}] {title}" if cat else title
                items.append((label, link, date))
                added += 1
        if added == 0:
            break
        time.sleep(REQ_DELAY)
    return items


def build_feed(max_pages=3, out_dir="."):
    fg = FeedGenerator()
    fg.title("北京工商大学 · 信息聚合")
    fg.link(href=CFG["home"], rel="alternate")
    fg.language("zh-CN")
    fg.description(CFG.get("desc", "北京工商大学多站点信息聚合"))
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
            print("site error", site.get("base"), e)   # 单站失败不影响整体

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

    rss_path = os.path.join(out_dir, "feed.html")
    atom_path = os.path.join(out_dir, "atom.html")
    fg.rss_file(rss_path, pretty=True)     # RSS 2.0
    fg.atom_file(atom_path, pretty=True)   # Atom 1.0
    print(f"生成完成，共 {len(collected)} 条 -> {rss_path} / {atom_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="北工商网站 RSS/Atom 聚合")
    ap.add_argument("--pages", type=int, default=3, help="每个栏目最多抓取页数")
    ap.add_argument("--out-dir", default=".", help="输出目录")
    args = ap.parse_args()
    try:
        build_feed(args.pages, args.out_dir)
    except Exception as e:
        print("fatal:", e)
        sys.exit(1)
