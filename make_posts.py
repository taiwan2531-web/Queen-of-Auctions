# -*- coding: utf-8 -*-
"""make_posts.py — 產生推廣貼文草稿（只寫檔，不會自動貼出）

用法：python make_posts.py                 每次更新完物件後跑，貼文前務必重跑（底價、拍次會變）
      python make_posts.py --days 8        只挑 N 天後才開標的（預設 6，留時間給客人準備保證金）
輸出：output/YYYYMMDD_HHMM_推廣貼文/（不進版控）——每個主題一個 .txt，配圖同名編號，照順序上傳即可。

挑選條件（全部要符合）：上架中、有點交、建物持分全、照片可用（見 load_photos）、已有 hero.jpg。
🔴 貼文一定要帶拍次、開標日、公司名稱與經紀人；不要手動刪掉（見 CLAUDE.md 廣告標示一節）。
"""
import argparse, csv, datetime, glob, json, os, re, shutil, sys

from build_seo import read_stopped, stop_reason
from item_facts import area_words, auc_of, clock, is_offer

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = "https://queen-of-auctions.pages.dev/"
FIRM = "一零四高欣仲介經紀有限公司（統一編號 13197081）｜不動產經紀人 鄭淑靜(96)高市字第0330號"
# 檔名, 標題, 縣市, 底價下限, 底價上限(萬), 類型
THEMES = [
    ("01_高雄700萬內大樓", "高雄 700 萬以內電梯大樓", "高雄市", 0, 700, ("大樓",)),
    ("02_台南800萬內", "台南 800 萬以內法拍屋", "台南市", 0, 800, ("大樓", "公寓", "透天")),
    ("03_高雄1000萬內", "高雄 700～1,000 萬法拍屋", "高雄市", 700, 1000, ("大樓", "公寓", "透天")),
]
MAX_ITEMS = 4
# 照片裡有小朋友等可辨識的人，不拿來宣傳
SKIP = {"w1393"}
OK_PHOTO = ("公司104浮水印", "相機日期戳")
STOPPED = read_stopped()   # 已停拍、已拍定或查不到公告的，不寫進貼文


def load_photos():
    """照片分類表（人工看過的）。沒列在表上的新物件不會被挑中，要先補分類。"""
    fs = sorted(glob.glob(os.path.join(ROOT, "output", "*推廣準備", "*照片來源分類.csv")))
    if not fs:
        sys.exit("找不到照片來源分類表，無法判斷哪些照片可用")
    with open(fs[-1], encoding="utf-8-sig") as f:
        return {r["代號"]: r["照片類型"] for r in csv.DictReader(f)}


def num(p):
    return f"{float(p):,.2f}".rstrip("0").rstrip(".")


def usable(i, photos, first_day):
    main = (i.get("detail") or "").splitlines()[:1]
    return (i["code"] not in SKIP and not stop_reason(i, STOPPED) and i["dateISO"] >= first_day and i["hand"] == "有點交" and photos.get(i["code"]) in OK_PHOTO
            and main and "持分全" in main[0] and os.path.exists(os.path.join(ROOT, i["code"], "hero.jpg")))


def item_text(n, i):
    d = datetime.date.fromisoformat(i["dateISO"])
    name = i["name"] + (f"「{i['comm']}」" if i.get("comm") else "")
    biz = "｜登記商業用" if "商業用" in i["detail"].splitlines()[0] and "住商用" not in i["detail"].splitlines()[0] else ""
    day = f"{d.month}/{d.day}({'一二三四五六日'[d.weekday()]})"
    if is_offer(i):
        when = f"應買期限到 {day}"
    elif i.get("openTime"):
        when = f"{day} {clock(i)} 起投標，{i['openTime']} 開標"
    else:
        when = " ".join(x for x in (day, clock(i), "開標") if x)
    return (f"【{n}】{name}\n"
            f"拍賣底價 {num(i['price'])} 萬｜{auc_of(i)}｜{when}\n"
            f"{area_words(i)}｜{i['floor']}｜{i['hand']}{biz}\n"
            f"{SITE}{i['code']}/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=6)
    a = ap.parse_args()
    today = datetime.date.today()
    first = (today + datetime.timedelta(days=a.days)).isoformat()
    s = open(os.path.join(ROOT, "104woo.html"), encoding="utf-8").read()
    items = json.loads(re.search(r"const BASE_ITEMS = (\[.*?\]);\r?\nconst QUEEN_IMG", s, re.S)[1])
    photos, used = load_photos(), set()
    out = os.path.join(ROOT, "output", f"{datetime.datetime.now():%Y%m%d_%H%M}_推廣貼文")   # 每次新資料夾，不混到舊圖
    os.makedirs(out)
    for fn, title, city, low, cap, types in THEMES:
        pick = sorted((i for i in items if i["city"] == city and i["type"] in types and low < float(i["price"]) <= cap
                       and i["code"] not in used and usable(i, photos, first)), key=lambda i: i["dateISO"])[:MAX_ITEMS]
        if len(pick) < 2:
            print(f"{fn}：符合的只有 {len(pick)} 筆，略過")
            continue
        used |= {i["code"] for i in pick}
        body = "\n\n".join(item_text(n, i) for n, i in enumerate(pick, 1))
        txt = (f"{title}｜精選 {len(pick)} 間，全部有點交\n\n{body}\n\n"
               f"底價是法院公告的最低投標價，不是成交價。拍賣可能停拍或變更，投標前請以法院公告為準。\n\n"
               f"想看更多物件：{SITE}104woo\n"
               f"專人諮詢：陳慧瑜 0917-270-656（電話／LINE）\n\n{FIRM}\n")
        open(os.path.join(out, fn + ".txt"), "w", encoding="utf-8-sig").write(txt)
        for n, i in enumerate(pick, 1):
            shutil.copyfile(os.path.join(ROOT, i["code"], "hero.jpg"), os.path.join(out, f"{fn}_圖{n}.jpg"))
        print(f"{fn}：" + "、".join(i["code"] for i in pick))
    print("→", out)


if __name__ == "__main__":
    main()
