#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""北工商网站 -> RSS 聚合推送脚本
依赖: pip install requests beautifulsoup4 feedgen
用法: python3 btbu_rss.py   # 生成 btbu_feed.xml，部署后可用 crontab 定时刷新
"""
import urllib3, email.utils, calendar, requests
from urllib.parse import urljoin
from datetime import datetime
from bs4 import BeautifulSoup
from feedgen.feed import FeedGenerator
urllib3.disable_warnings()

BASE = "https://jwc.btbu.edu.cn/"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0"}

# 栏目目录取自站点首页真实链接，已核对到最新数据源
COLUMNS = [
    ("通知公告", "jwtz"),          # 首页"通知公告"模块的真实数据源
    ("教务动态", "ypcj/xwdt"),     # 新闻动态
    ("政策文件", "ypcj/zcwj"),
]

def fetch(url):
    try:
        r = requests.get(url, headers=HDR, timeout=15, verify=False)
        if r.status_code != 200:
            return None
        r.encoding = "utf-8"
        return r.text
    except Exception as e:
        print("fetch fail", url, e); return None

def parse_list(col_dir, max_pages=3):
    """gp 系 CMS 列表页解析；分页规则: index.htm, index_1.htm, index_2.htm ..."""
    items = []
    for p in range(max_pages):
        page = "index.htm" if p == 0 else f"index_{p}.htm"
        html = fetch(urljoin(BASE, col_dir + "/" + page))
        if not html:
            break
        soup = BeautifulSoup(html, "html.parser")
        added = 0
        for a in soup.select("ul.block-list li a"):
            p_el = a.find("p")
            d_el = a.find("span", class_="gpArticleDate")
            title = (p_el or a).get_text(" ", strip=True)
            date = d_el.get_text(strip=True) if d_el else ""
            link = urljoin(BASE, a.get("href", ""))   # 兼容相对/绝对/上级目录三种 href
            if title and link:
                items.append((title, link, date)); added += 1
        if added == 0:
            break
    seen, out = set(), []
    for t, l, d in items:
        if l not in seen: seen.add(l); out.append((t, l, d))
    return out

def to_rfc822(d):
    try:
        dt = datetime.strptime(d, "%Y-%m-%d")
        return email.utils.formatdate(calendar.timegm(dt.timetuple()), usegmt=True)
    except Exception:
        return None

def build_feed():
    fg = FeedGenerator()
    fg.title("北京工商大学 · RSS 聚合")
    fg.link(href=BASE, rel="alternate")
    fg.language("zh-CN")
    fg.description("教务处通知公告 / 教务动态 / 政策文件 自动聚合")
    n = 0
    for col, d in COLUMNS:
        for title, link, date in parse_list(d):
            fe = fg.add_entry()
            fe.title(f"[{col}] {title}")
            fe.link(href=link)
            fe.description(title)
            r = to_rfc822(date)
            if r: fe.published(r); fe.updated(r)
            n += 1
    fg.rss_file("btbu_jwc_feed.xml", pretty=True)
    print(f"生成完成，共 {n} 条 -> btbu_feed.xml")
if __name__ == "__main__":
    build_feed()
