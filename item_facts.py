# -*- coding: utf-8 -*-
"""
把來源資料改成和公告相符的寫法
==============================
104 法拍網的資料有幾種不能照抄。這支統一改正 104woo.html 的 BASE_ITEMS，
和每一張還沒到期的物件頁：

  坪數      來源的「建坪」把沒登記的面積也算進去。從建物明細逐棟拆成登記和未保存登記；
            看不出有沒有登記的，不寫登記，也不算單價
  公告應買  來源用開標時間 00:00 表示。日期是應買期限，不是開標日
  金拍      由台灣金融資產服務公司辦理，地點不在法院，來源給的是開始投標的時間
  拍次      公告和來源不同的，記在 AUC_FIX
  學校商店  查不到不等於沒有，不能寫「無」

來源的欄位（auc、time、bld……）不改，publish_new.py 要拿它們比對有沒有新的拍賣。
改正後的值放在 DERIVED 那幾個欄位，每次都從來源欄位重算。
例外是 unit、feat、school、shop：publish_new.py 不比對這四個，直接改。

fix_city_labels.py 跑完會接著跑這支，產線和手動上架都不必另外執行。
可重複執行，已經正確的不會再動。改了這支的規則，要跑 python test_item_facts.py。

用法：
  python item_facts.py --dry-run
  python item_facts.py
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent
HTML_104 = REPO / "104woo.html"
DERIVED = ("reg", "unreg", "addOn", "aucText", "when", "openTime", "court")

# ---------- 人工查證過的更正 ----------
# 公告的拍次和來源不同：代號: (開標日, 公告上的拍次)。開標日一變就不再套用，不必手動移除
AUC_FIX = {"w665": ("2027-01-06", "第六拍")}

# 從建物明細看不出有沒有登記的物件。查過公告後，把「待查」改成「已登記」或「未登記」。
# 本棟有登記、公告也寫明增建有幾坪的，直接寫增建的坪數
AREA_CHECK = {
    "w403": "待查", "w923": "待查", "w1102": "待查", "w1259": "待查", "w1312": "待查", "w1432": "待查",
    "w1354": 95.5,                               # 增建 A、B、C 共 315.68 平方公尺
    "w1374": "已登記",
}

# ---------- 坪數 ----------
PING = 0.3025
SPLIT = re.compile(r"\r?\n(?=\s*\d+\s*‧)")
# 項目名稱就寫明沒登記的。「建號暫71」是法院替沒登記的建物編的暫時建號
UNREG_HEAD = re.compile(r"未保存|未辦理?保存|未保登|增建|附屬建物|建號\s*暫")
# 面積後面的備註寫明沒登記的
UNREG_NOTE = re.compile(
    r"未保登|未辦理?建物所有權第一次登記|未保存登記建物|未辦理?保存登記"
    r"|(?:為|係|之|[（(]|。|、|^)\s*增建(?:部[分份]|物|所增設)|建物之增建|就增建所")
# 「包含未保存登記建物全部」是說連同沒登記的部分一起拍，不是指這一棟沒登記
INCLUDES = re.compile(r"(?:包含|包括|含)[^。；;)）]*?未(?:辦理?)?保存登記建物(?:全部)?")
PRICE_TAG = re.compile(r"^[\s,，。;；]*(?:【[^】]*】)?[\s,，。;；]*")
SHARED = re.compile(r"公設建號[^，,]*[，,]\s*(?:總)?面積\s*([\d,.]+)[^，,]*[，,]\s*持分\s*"
                    r"(?:([\d,]+)\s*/\s*([\d,]+)|全)(?:[，,]\s*計\s*([\d,.]+)\s*㎡)?")


def _num(s):
    return float(s.replace(",", ""))


def buildings(detail):
    """建物明細逐棟拆開，回傳 [(有沒有登記, 平方公尺 或 None)]。公設持分算登記面積。"""
    out = []
    for row in SPLIT.split(detail or ""):
        row = re.sub(r"[\r\n]+", "", row).strip()
        if not row:
            continue
        head, _, tail = row.partition("合計")
        m = re.match(r"：\s*([\d,.]+)\s*㎡", tail)
        note = PRICE_TAG.sub("", tail[m.end():] if m else tail)
        registered = not (UNREG_HEAD.search(head) or UNREG_NOTE.search(INCLUDES.sub("", note)))
        size = _num(m.group(1)) if m else None
        if registered:
            for s in SHARED.finditer(tail):
                share = _num(s.group(2)) / _num(s.group(3)) if s.group(2) else 1
                size = (size or 0) + (_num(s.group(4)) if s.group(4) else _num(s.group(1)) * share)
        out.append((registered, size))
    return out


def areas(it):
    """回傳 reg（登記坪數）、unreg（未保存登記坪數）、addOn（沒寫面積的增建或未保存登記部分）。
    看不出有沒有登記時回傳空的 dict，畫面只寫「建物面積」。"""
    total = float(it.get("bld") or 0)
    checked = AREA_CHECK.get(it["code"])
    if checked == "未登記":
        return {"reg": 0, "unreg": total}
    rows = buildings(it.get("detail"))
    if not rows or not total or checked == "待查":
        return {}
    unreg = round(sum(s or 0 for ok, s in rows if not ok) * PING, 1)
    reg = round(sum(s or 0 for ok, s in rows if ok) * PING, 1)
    if any(not ok for ok, _ in rows):
        if abs(reg + unreg - total) > 0.3:      # 和來源的合計對不上，代表明細沒拆對
            return {}
        if unreg < 0.1:
            return {"reg": total, "addOn": "增建"}
        return {"reg": reg, "unreg": unreg}
    if isinstance(checked, (int, float)):
        return {"reg": total, "unreg": checked}
    if checked != "已登記":
        # 嘉義的「棟次」編號多半是沒登記的建物；來源沒有屋齡（age）的也可能是
        no_age = "age" in it and not re.search(r"[1-9]", str(it["age"] or ""))
        if no_age or "棟次" in str(it.get("detail")) or "未保存" in str(it.get("addr")):
            return {}
    # 這一棟有登記，但公告說連同沒登記的部分一起拍，又沒寫面積
    note = re.sub(r"\s", "", str(it.get("detail")))
    if INCLUDES.search(note):
        return {"reg": total, "addOn": "未保存登記的部分"}
    return {"reg": total, "addOn": "增建"} if "增建" in note else {"reg": total}


def area_words(it, say=False, label="建坪"):
    """一句話的坪數，特色、講稿和搜尋摘要共用。say=True 是講稿唸法（去掉小數）。"""
    def n(v):
        v = float(v)
        if say:
            return f"約{int(v)}坪" if v >= 1 else "不到1坪"
        return f"約{v:g}坪"
    reg, unreg = it.get("reg"), it.get("unreg")
    if reg is None:
        return "建物" + n(it["bld"])
    if it.get("addOn"):
        return f"登記{label}{n(reg)}，另有{it['addOn']}"
    if not unreg:
        return label + n(reg)
    return f"登記{label}{n(reg)}，另有未保存登記{n(unreg)}" if reg else f"未保存登記建物{n(unreg)}"


AREA_WORDS = re.compile(r"(?:登記建坪|建坪|未保存登記建物|建物)(?:約[\d.]+|不到1)坪"
                        r"(?:，另有(?:增建|未保存登記(?:的部分|(?:約[\d.]+|不到1)坪)))?")


def unit_price(it):
    """每坪單價。有沒登記的面積時，除以哪一個都會誤導，所以不算。
    來源有一百多筆把單價進位成整數（20.1 寫成 21），差太多就改用算出來的。"""
    if it.get("reg") is None or it.get("unreg") or it.get("addOn") or not it.get("price"):
        return ""
    value = round(float(it["price"]) / float(it["bld"]), 1)
    try:
        if abs(float(it.get("unit")) - value) < 0.11:
            return it["unit"]
    except (TypeError, ValueError):
        pass
    return f"{value:g}"


# ---------- 拍賣 ----------
COURTS = {"TND": "臺灣臺南地方法院", "KSD": "臺灣高雄地方法院", "CTD": "臺灣橋頭地方法院",
          "CYD": "臺灣嘉義地方法院", "PTD": "臺灣屏東地方法院"}
TFASC = "台灣金融資產服務公司（受{}委託），高雄市前鎮區中山二路 91 號 18 樓之 8"
OFFER = "公告應買"


def clock(it):
    """來源的時間統一成 HH:MM；沒有或看不懂就是空字串。"""
    m = re.search(r"(\d{1,2})[:：](\d{2})", str(it.get("time") or ""))
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else ""


def is_tfasc(it):
    """金拍：案號字軌是 南金／雄金／橋金／屏金，短格式則在最後面標「金」。"""
    return bool(re.match(r"[A-Z]+\d+(?:[一-鿿]金|.*金$)", re.sub(r"\s", "", str(it.get("case") or ""))))


def auction(it):
    """這筆拍賣和來源不同的地方。when 是印在照片上的字，burn_price.ps1 會用。"""
    out, y_m_d = {}, [int(x) for x in it["dateISO"].split("-")]
    if clock(it) == "00:00":
        out["aucText"] = OFFER
        out["when"] = "{}　期限到 {}/{}/{}".format(OFFER, *y_m_d)
    elif AUC_FIX.get(it["code"], ("",))[0] == it["dateISO"]:
        out["aucText"] = AUC_FIX[it["code"]][1]
        out["when"] = "{}　{}/{}/{} 開標".format(out["aucText"], *y_m_d)
    if is_tfasc(it):
        out["court"] = TFASC.format(COURTS.get(it["case"][:3], (it.get("city") or "") + "管轄地方法院"))
        if clock(it) == "10:30":
            out["openTime"] = "11:00"           # 10:30 開始投標，11:00 開標（2027-01-02 對過 48 份公告）
    return out


def auc_of(it):
    return it.get("aucText") or it["auc"]


def is_offer(it):
    return it.get("aucText") == OFFER


def date_words(it, fmt="{y}/{m}/{d}"):
    """「第三拍 2027/2/5 開標」或「公告應買，期限到 2027/2/5」。"""
    y, m, d = (int(x) for x in it["dateISO"].split("-"))
    day = fmt.format(y=y, m=m, d=d)
    return f"{OFFER}，期限到 {day}" if is_offer(it) else f"{auc_of(it)} {day} 開標"


AUC_FEAT = re.compile(r"一拍市價行情標的|二拍價格具吸引力|三拍價格甜蜜點|[四-龥]拍破盤價機會|公告應買中")
NO_SCHOOL = "1 公里內的學校，地圖資料沒有列出，請以現場為準。"
NO_SHOP = "1 公里內的便利商店和超市，地圖資料沒有列出，請以現場為準。"


def correct(it):
    """就地改正一筆 BASE_ITEMS。"""
    for k in DERIVED:
        it.pop(k, None)
    it.update(areas(it))
    it.update(auction(it))
    it["unit"] = unit_price(it)
    feat = str(it.get("feat") or "")
    if it.get("bld"):
        feat = AREA_WORDS.sub(lambda m: area_words(it), feat)
    if it.get("aucText"):
        now = "公告應買中" if is_offer(it) else it["aucText"].strip("第") + "破盤價機會"
        feat = AUC_FEAT.sub(now, feat)
    it["feat"] = feat
    if str(it.get("school") or "").startswith("1 公里內無"):
        it["school"] = NO_SCHOOL
    if str(it.get("shop") or "").startswith("1 公里內無"):
        it["shop"] = NO_SHOP


# ---------- 物件頁 ----------
def area_rows(it):
    land = f"／土地 {it['land']} 坪" if it.get("land") else ""
    unit = f' <span class="sub">（單價約 {it["unit"]} 萬/坪）</span>' if it.get("unit") else ""
    reg = it.get("reg")
    if not it.get("bld"):                        # 只拍土地
        return f"<dt>登記面積</dt><dd>{land[1:] or '—'}</dd>"
    if reg is None:
        return (f"<dt>建物面積</dt><dd>建物 {it['bld']} 坪{land}"
                ' <span class="sub">（有沒有登記，以法院公告為準）</span></dd>')
    built = f"建物 {reg} 坪" if reg else "建物未辦保存登記"
    out = f"<dt>登記面積</dt><dd>{built}{land}{unit}</dd>"
    if it.get("unreg") or it.get("addOn"):
        more = f"{it['unreg']} 坪" if it.get("unreg") else f"有{it['addOn']}，面積請看法院公告"
        out += f"\n        <dt>未保存登記面積</dt><dd>{more}</dd>"
    return out


def date_row(it):
    _, m, d = (int(x) for x in it["dateISO"].split("-"))
    day = f"{m} 月 {d} 日（{it['dateISO']}）"
    if is_offer(it):
        return f"<dt>應買期限</dt><dd>到 {day}止</dd>"
    at = clock(it) or "—"
    if it.get("openTime"):
        return f"<dt>拍賣日期</dt><dd>{day}　{at} 起投標，{it['openTime']} 開標</dd>"
    if it.get("court"):
        return f"<dt>拍賣日期</dt><dd>{day}　{at} 起投標，開標時間請看公告</dd>"
    return f"<dt>拍賣日期</dt><dd>{day}　{at} 開標</dd>"


def notes(it):
    """(到期橫幅, 下架規則, 投標時限)"""
    day = it["dateISO"]
    if is_offer(it):
        who = "拍賣單位" if it.get("court") else "法院"
        return (f"⚠ 本物件已到期下架（應買期限到 {day} 止），以下資訊僅供參考。",
                f"應買期限到 {day} 止，當天 20:00 後自動顯示「本物件已到期下架」。",
                f"期限內可以照原條件向{who}表示要買，有人先買走就會提前結束；<b>未得標免付費</b>。")
    return (f"⚠ 本物件已到期下架（拍賣日 {day} 開標已逾 3 小時），以下資訊僅供參考。",
            f"本物件於拍賣日（{day}）開標後 3 小時，即自動顯示「本物件已到期下架」。",
            "投標有日期限制，請於開標日前完成投標準備；<b>未得標免付費</b>。")


def page(it, t):
    """把物件頁上的事實換成 BASE_ITEMS 現在的值。找不到位置就丟 ValueError。"""
    def put(pattern, new):
        nonlocal t
        t, n = re.subn(pattern, lambda m: new, t, count=1, flags=re.S)
        if not n:
            raise ValueError(pattern[:40])
    dd = r"</dt><dd>.*?</dd>"
    banner, rule, limit = notes(it)
    put(r'(?<=<body )data-auction="[^"]*" data-auction-time="[^"]*"',
        f'data-auction="{it["dateISO"]}" data-auction-time="{it.get("openTime") or clock(it) or "—"}"')
    put(r'(?<=<div class="expired-banner">).*?(?=</div>)', banner)
    put(r'(?<=<span class="chip">)(?:第[一-龥]拍|(?:公告)?應買)(?=</span>)', auc_of(it))
    put(rf"<dt>(?:登記坪數|登記面積|建物面積){dd}(?:\s*<dt>未保存登記面積{dd})?", area_rows(it))
    if it.get("court"):
        put(rf"<dt>拍賣單位、法院{dd}", f"<dt>拍賣單位、法院</dt><dd>{it['court']}</dd>")
    put(rf"<dt>(?:拍賣日期|應買期限){dd}", date_row(it))
    put(rf"<dt>目前拍別{dd}", f"<dt>目前拍別</dt><dd>{auc_of(it)}</dd>")
    for name, key in (("物件特色", "feat"), ("交通機能", "traffic"), ("生活購物", "shop"), ("鄰近學校", "school")):
        put(rf"<dt>{name}{dd}", f"<dt>{name}</dt><dd>{it.get(key) or '—'}</dd>")
    put(r'<a href="[^"]*"(?= target="_blank" rel="noopener">📍 地圖定位</a>)', f'<a href="{it["map"]}"')
    put(r"(?<=<li><b>下架規則：</b>).*?(?=</li>)", rule)
    put(r"(?<=<li><b>投標時限：</b>).*?(?=</li>)", limit)

    m = re.search(r'(?<=<span id="narrText" hidden>).*?(?=</span>)', t, re.S)
    say = AREA_WORDS.sub(lambda _: area_words(it, say=True), m.group(0)) if it.get("bld") else m.group(0)
    _, mo, d = (int(x) for x in it["dateISO"].split("-"))
    when = f"{OFFER}，期限到{mo}月{d}號" if is_offer(it) else f"{mo}月{d}號{auc_of(it)}"
    say, n = re.subn(r"(?:公告應買，期限到)?\d+月\d+號(?:第[一-龥]拍|(?:公告)?應買)?(?=，底價)", when, say, count=1)
    if not n:
        raise ValueError("講稿的拍次")
    for words in (AUC_FEAT, re.compile(r"，鄰近[^，。]+")):      # 這兩句和特色寫的一樣
        now = words.search(it["feat"])
        if now:
            say = words.sub(now.group(0), say, count=1)
    return t[:m.start()] + say + t[m.end():]


def main():
    dry = "--dry-run" in sys.argv
    raw = HTML_104.read_text(encoding="utf-8")
    m = re.search(r"const BASE_ITEMS = (\[.*?\]);\r?\nconst QUEEN_IMG", raw, re.S)
    items = json.loads(m.group(1))
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")

    pages, voices, heroes, ask, broken = [], [], [], [], []
    for it in items:
        if str(it.get("dateISO") or "") < today:
            continue                             # 已經下架的不動；重新排拍時日期會更新，到時再改
        code, before = it["code"], dict(it)
        correct(it)
        if it.get("reg") is None and it.get("bld"):
            ask.append(code)
        f = REPO / code / "index.html"
        try:
            with open(f, encoding="utf-8", newline="") as fh:
                old = fh.read()
            crlf = "\r\n" in old
            old = old.replace("\r\n", "\n")
            new = page(it, old)
        except (OSError, ValueError, AttributeError) as e:
            broken.append(f"{code}（{e}）")
            continue
        narr = lambda s: s[s.index('id="narrText"'):s.index("</span>", s.index('id="narrText"'))]
        stale = []
        if narr(old) != narr(new):
            stale.append(("voice.mp3", voices))
        if any(before.get(k) != it.get(k) for k in ("aucText", "when", "unit")):
            stale.append(("hero.jpg", heroes))
        for name, seen in stale:                 # 內容過時的語音和照片刪掉，後面的步驟會重做
            if (REPO / code / name).exists():
                seen.append(code)
                if not dry:
                    (REPO / code / name).unlink()
        if new != old:
            pages.append(code)
            if not dry:
                with open(f, "w", encoding="utf-8", newline="") as fh:
                    fh.write(new.replace("\n", "\r\n") if crlf else new)

    out = raw[:m.start(1)] + json.dumps(items, ensure_ascii=False, separators=(",", ":")) + raw[m.end(1):]
    if out != raw and not dry:
        HTML_104.write_text(out, encoding="utf-8")
    tail = "（DRY，未寫檔）" if dry else ""
    print(f"和公告相符的寫法：更新 {len(pages)} 頁、BASE_ITEMS {'有' if out != raw else '沒有'}變動{tail}")
    if voices or heroes:
        print(f"  移除過時的語音 {len(voices)} 筆、照片 {len(heroes)} 張，"
              f"要接著跑 burn_price.ps1 和 local_voice_batch.py{tail}")
    if ask:
        print(f"⚠ 看不出有沒有登記 {len(ask)} 筆，請查公告後寫進 AREA_CHECK：{'、'.join(ask)}")
    if broken:
        print(f"⚠ 物件頁找不到要改的位置：{'、'.join(broken)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
