#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""北工商网站 -> RSS/Atom 聚合。依赖: pip install requests beautifulsoup4 feedgen lxml pyyaml
用法: python3 btbu_rss.py   输出 feed.html(RSS) 与 atom.html(Atom)，文件名与 workflow 保持一致
"""
import yaml, email.utils, calendar, requests, urllib3
from urllib.parse import urljoin
from datetime import datetime
from bs4 import BeautifulSoup
from feedgen.feed import FeedGenerator
urllib3.disable_warnings()

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0"}
# 多源配置：加新站点/学院/新闻网只改 sources.yaml，不碰代码
CFG = yaml.safe_load(open("sources.yaml", encoding="utf-8"))

def fetch(url):
    try:
        r = requests.get(url, headers=HDR, timeout=15, verify=False)
        if r.status_code != 200:
            return None
        # 关键：别让 requests 用 ISO-8859-1 猜，让它按字节真实编码识别
        r.encoding = r.apparent_encoding
        return r.text
    except Exception as e:
        print("fetch fail", url, e); return None

def to_rfc822(d):
    try:
        dt = datetime.strptime(d, "%Y-%m-%d")
        return email.utils.formatdate(calendar.timegm(dt.timetuple()), usegmt=True)
    except Exception:
        return None

def parse_site(site, max_pages=3):
    base = site["base"]; items = []
    for p in range(max_pages):
        page = "index.htm" if p == 0 else f"index_{p}.htm"
        html = fetch(urljoin(base, site["col"] + "/" + page))
        if not html: break
        soup = BeautifulSoup(html, "html.parser")
        added = 0
        for a in soup.select(site["list_selector"]):
            pe = a.find("p"); de = a.find("span", class_="gpArticleDate")
            title = (pe or a).get_text(" ", strip=True)
            date = de.get_text(strip=True) if de else ""
            link = urljoin(base, a.get("href", ""))
            if title and link:
                items.append((f'[{site["category"]}] {title}', link, date)); added += 1
        if added == 0: break
    return items

def build_feed():
    fg = FeedGenerator()
    fg.title("北京工商大学 · 信息聚合")
    fg.link(href=CFG["home"], rel="alternate")
    fg.language("zh-CN"); fg.description(CFG["desc"])
    fg.id(CFG["home"])   #feed 级别的唯一 id
    seen, n = set(), 0
    for site in CFG["sites"]:
        for title, link, date in parse_site(site):   # 全局按 link 去重，跨栏目也不重复
            if link in seen: continue
            seen.add(link)
            fe = fg.add_entry()
            fe.title(title); fe.link(href=link); fe.id(link)   # ← 关键：guid/id
            fe.description(title)
            r = to_rfc822(date)
            if r: fe.published(r); fe.updated(r)
            n += 1
    fg.rss_file("feed.html", pretty=True)     # RSS 2.0
    fg.atom_file("atom.html", pretty=True)    # Atom 1.0
    print(f"生成完成，共 {n} 条 -> feed.html / atom.html")
if __name__ == "__main__":
    build_feed()
