# -*- coding: utf-8 -*-
"""
搜尋引擎用的網站地圖與物件頁摘要
==================================
1. 每張物件頁的 <head> 補上 description、canonical、og:url
   （搜尋結果顯示的摘要；內容取自 104woo.html 的 BASE_ITEMS，不另外編寫），
   並改寫 og:description（分享時的文字：拍次、開標日、底價、經紀業資訊）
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
SITE = "https://queen-of-auctions.pages.dev/"  # 2026-12-29 由 GitHub Pages 搬到 Cloudflare Pages；換網域改這裡與 publish_new.py
DRY = "--dry-run" in sys.argv
BLOCK = re.compile(r"\n<!-- seo -->\n.*?\n<!-- /seo -->", re.S)
ANCHOR = re.compile(r'<meta property="og:image" content="[^"]*">')
OG_DESC = re.compile(r'<meta property="og:description" content="[^"]*">')
# 廣告必須註明經紀業名稱（不動產經紀業管理條例第 21 條第 2 項）；圖片上的同一段文字在 burn_price.ps1
FIRM = "一零四高欣仲介經紀有限公司"
FIRM_FULL = f"{FIRM}（統一編號 13197081）｜不動產經紀人 鄭淑靜(96)高市字第0330號"


COVER = "104woo-assets/og-cover.jpg"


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


def read_stopped():
    """停拍、拍定或查不到公告的物件；名單只放在 delist.js"""
    js = read(REPO / "104woo-assets" / "delist.js")
    return json.loads(re.search(r"var STOPPED = (\{.*?\});", js).group(1))


def stop_reason(it, stopped):
    date, why = stopped.get(it["code"], ("", ""))
    return why if date == it["dateISO"] else ""


STOP_TEXT = {"停拍": "本物件已停拍", "拍定": "本物件已經拍定", "待確認": "本物件暫停刊登"}


def auc_of(it):
    """公告寫的拍次和來源網站不同時用 aucText；auc 是來源的寫法，留給上架程式比對"""
    return it.get("aucText") or it["auc"]


def describe(it):
    y, m, d = it["dateISO"].split("-")
    bits = [f"{it['addr']}法拍屋", f"{auc_of(it)} {y}/{int(m)}/{int(d)} 開標"]
    if it.get("price"):
        bits.append(f"底價 {number(it['price'])} 萬")
    if it.get("bld"):
        bits.append(f"建坪 {number(it['bld'])} 坪")
    if it.get("hand"):
        bits.append(it["hand"])
    return "，".join(bits) + f"。{FIRM} 陳慧瑜專業代標，電話 0917-270-656。"


def share_text(it):
    """LINE／FB 分享時縮圖下方的文字。底價只對這一拍有效，拍次與開標日排最前面。"""
    y, m, d = it["dateISO"].split("-")
    bits = [f"{auc_of(it)} {y}/{int(m)}/{int(d)} 開標"]
    if it.get("price"):
        bits.append(f"底價 {number(it['price'])} 萬")
    if it.get("hand"):
        bits.append(it["hand"])
    return "｜".join(bits + [FIRM_FULL])


def main():
    src = read(REPO / "104woo.html")
    items = json.loads(re.search(r"const BASE_ITEMS = (\[.*?\]);\r?\nconst QUEEN_IMG", src, re.S).group(1))

    stopped = read_stopped()
    changed = same = 0
    broken = []
    for it in items:
        page = REPO / it["code"] / "index.html"
        if not page.exists():
            broken.append(it["code"])
            continue
        text = BLOCK.sub("", read(page).replace("\r\n", "\n"))
        url = f"{SITE}{it['code']}/"
        why = stop_reason(it, stopped)
        desc, share = ((f"{STOP_TEXT[why]}。{FIRM_FULL}",) * 2) if why else (describe(it), share_text(it))
        block = "\n".join([
            "", "<!-- seo -->",
            f'<meta name="description" content="{html.escape(desc)}">',
            f'<link rel="canonical" href="{url}">',
            f'<meta property="og:url" content="{url}">',
            "<!-- /seo -->"])
        # og:image 一併換成目前網址（舊頁面寫的是搬家前的）
        img = lambda m: re.sub(r'content="https?://.*?/(w\d+/[^"]+)"', lambda k: f'content="{SITE}{k.group(1)}"', m.group(0))
        # 停拍的物件不能再分享印有開標日的圖，換成全站共用的封面
        if why:
            text = ANCHOR.sub(f'<meta property="og:image" content="{SITE}{COVER}">', text, count=1)
        elif COVER in text:
            text = ANCHOR.sub(f'<meta property="og:image" content="{SITE}{it["code"]}/hero.jpg">', text, count=1)
        text, n = ANCHOR.subn(lambda m: img(m) + block, text, count=1)
        og = f'<meta property="og:description" content="{html.escape(share)}">'
        text, n2 = OG_DESC.subn(lambda m: og, text, count=1)
        if n != 1 or n2 != 1:
            broken.append(it["code"])
            continue
        if write_if_changed(page, text):
            changed += 1
        else:
            same += 1

    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    live = sorted((i for i in items if i["dateISO"] >= today and not stop_reason(i, stopped)), key=lambda i: int(i["code"][1:]))
    # Cloudflare 會把 104woo.html 轉到 104woo，網站地圖直接寫最終網址
    urls = [f"{SITE}104woo"] + [f"{SITE}{i['code']}/" for i in live]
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
