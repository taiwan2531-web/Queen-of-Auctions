# -*- coding: utf-8 -*-
"""
搜尋引擎用的網站地圖與物件頁摘要
==================================
1. 每張物件頁的 <head> 補上 description、canonical、og:url
   （搜尋結果顯示的摘要；內容取自 104woo.html 的 BASE_ITEMS，不另外編寫）
2. 產生 sitemap.xml：總覽頁＋所有尚未開標的物件頁

可重複執行：內容沒變就不寫檔。上架或就地更新會整頁重寫物件頁，
所以每次都要在 publish_new.py 之後補跑（run_pipeline.ps1 第 7 步已包含）。

用法：
  python build_seo.py --dry-run
  python build_seo.py
"""
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent
SITE = "https://taiwan2531-web.github.io/Queen-of-Auctions/"
DRY = "--dry-run" in sys.argv
BLOCK = re.compile(r"\n<!-- seo -->\n.*?\n<!-- /seo -->", re.S)
ANCHOR = re.compile(r'<meta property="og:image" content="[^"]*">')


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_if_changed(path, new):
    """內容不同才寫；回傳是否有變。沿用原檔的換行格式。"""
    old = read(path) if path.exists() else None
    if old is not None and "\r\n" in old:
        new = new.replace("\r\n", "\n").replace("\n", "\r\n")
    if old == new:
        return False
    if not DRY:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new)
    return True


def number(v):
    return f"{float(v):,.2f}".rstrip("0").rstrip(".")


def describe(it):
    y, m, d = it["dateISO"].split("-")
    bits = [f"{it['addr']}法拍屋", f"{it['auc']} {y}/{int(m)}/{int(d)} 開標"]
    if it.get("price"):
        bits.append(f"底價 {number(it['price'])} 萬")
    if it.get("bld"):
        bits.append(f"建坪 {number(it['bld'])} 坪")
    if it.get("hand"):
        bits.append(it["hand"])
    return "，".join(bits) + "。法拍女王陳慧瑜專業代標，電話 0917-270-656。"


def main():
    src = read(REPO / "104woo.html")
    items = json.loads(re.search(r"const BASE_ITEMS = (\[.*?\]);\r?\nconst QUEEN_IMG", src, re.S).group(1))

    changed = same = 0
    broken = []
    for it in items:
        page = REPO / it["code"] / "index.html"
        if not page.exists():
            broken.append(it["code"])
            continue
        text = BLOCK.sub("", read(page).replace("\r\n", "\n"))
        url = f"{SITE}{it['code']}/"
        block = "\n".join([
            "", "<!-- seo -->",
            f'<meta name="description" content="{html.escape(describe(it))}">',
            f'<link rel="canonical" href="{url}">',
            f'<meta property="og:url" content="{url}">',
            "<!-- /seo -->"])
        text, n = ANCHOR.subn(lambda m: m.group(0) + block, text, count=1)
        if n != 1:
            broken.append(it["code"])
            continue
        if write_if_changed(page, text):
            changed += 1
        else:
            same += 1

    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    live = sorted((i for i in items if i["dateISO"] >= today), key=lambda i: int(i["code"][1:]))
    urls = [f"{SITE}104woo.html"] + [f"{SITE}{i['code']}/" for i in live]
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n'
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls)
               + "</urlset>\n")
    sm = write_if_changed(REPO / "sitemap.xml", sitemap)

    tail = "（DRY，未寫檔）" if DRY else ""
    print(f"物件頁摘要：更新 {changed} 頁、不變 {same} 頁{tail}")
    print(f"sitemap.xml：{len(urls)} 個網址，{'已更新' if sm else '不變'}{tail}")
    if broken:
        print(f"⚠ 找不到頁面或插入點：{'、'.join(broken)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
