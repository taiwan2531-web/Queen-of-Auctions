# -*- coding: utf-8 -*-
"""item_facts.py 的測試。資料都是虛構的，不連網、不動網站檔案。用法：python test_item_facts.py"""
import item_facts as F

OK = FAIL = 0


def check(name, got, want):
    global OK, FAIL
    if got == want:
        OK += 1
    else:
        FAIL += 1
        print(f"✗ {name}\n    得到 {got!r}\n    應為 {want!r}")


def item(**kw):
    it = dict(code="w9999", city="高雄市", case="KSD115司執字第1號", auc="第三拍", dateISO="2099-02-05", time="09：30",
              price=700.0, bld=30.2, land=10.0, unit="24", hand="有點交", map="https://example.com/?q=1",
              detail="1‧測試路1號，建號1，1層：100，持分全，合計：100.00㎡【底價1萬】",
              feat="座落高雄市測試區，透天厝使用彈性大，建坪約30.2坪，鄰近測試國小，交通進出便捷，三拍價格甜蜜點。",
              traffic="—", shop="1 公里內無大型連鎖商店，採買需短程車程。", school="1 公里內無中小學，就學需短程接送。")
    it.update(kw)
    F.correct(it)
    return it


def area(**kw):
    it = item(**kw)
    return it.get("reg"), it.get("unreg"), it.get("addOn")


# ---------- 坪數 ----------
A = "1‧測試路1號，建號1，1層：100，持分全，合計：100.00㎡【底價1萬】"
check("整棟都有登記", area(), (30.2, None, None))
check("同址未保存", area(bld=45.4, detail=A + "\r\n2‧同址(未保存)，建號9，1層：50，持分全，合計：50.00㎡【底價1萬】"), (30.2, 15.1, None))
check("備註寫未辦保存登記", area(detail=A + "(未辦保存登記建物)"), (0, 30.2, None))
check("備註寫增建部分", area(bld=45.4, detail=A + "\n2‧同址，建號9，1層：50，合計：50㎡(為增建部分)"), (30.2, 15.1, None))
check("暫編建號", area(detail=A.replace("建號1", "建號暫71")), (0, 30.2, None))
check("連同未保存的部分一起拍，不算這棟沒登記", area(detail=A + "(包含未保存登記建物全部)"), (30.2, None, "未保存登記的部分"))
check("換行切開也認得", area(detail=A + "(包含未保存登\n記建物全部)"), (30.2, None, "未保存登記的部分"))
check("備註說含增建", area(detail=A + "(含一層屋後鐵皮棚增建等全部)"), (30.2, None, "增建"))
check("公設持分算登記面積", area(bld=33.3, detail=A + "(公設建號5，面積80.3，持分10/80，計10.04㎡)"), (33.3, None, None))
check("公設沒寫小計就用持分算", area(bld=33.3, detail=A + "(公設建號5，面積80.3，持分10/80)")[0], 33.3)
check("有增建但沒寫面積", area(detail=A + "\n2‧同址增建部分，持分全"), (30.2, None, "增建"))
check("拆出來的合計和來源不同，不猜", area(bld=60.0, detail=A + "\n2‧同址(未保存)，合計：10㎡"), (None, None, None))
check("棟次編號看不出來", area(detail=A.replace("建號1", "建號3棟次")), (None, None, None))
check("來源沒有屋齡看不出來", area(age="0000000"), (None, None, None))
check("有屋齡就算有登記", area(age="35"), (30.2, None, None))
check("沒有明細", area(detail=""), (None, None, None))
check("只拍土地", F.area_rows(item(bld=None, detail="", unit="")), "<dt>登記面積</dt><dd>土地 10.0 坪</dd>")
F.AREA_CHECK.update(w1="已登記", w2="未登記", w3="待查", w4=95.5)
check("公告寫明增建有幾坪", area(code="w4", detail=A + "(含增建A,面積:315.68平方公尺)"), (30.2, 95.5, None))
check("人工查過已登記", area(code="w1", age="0000000"), (30.2, None, None))
check("人工查過未登記", area(code="w2"), (0, 30.2, None))
check("人工標為待查", area(code="w3"), (None, None, None))

part = item(bld=45.4, detail=A + "\n2‧同址(未保存)，合計：50㎡")
check("特色分開寫", part["feat"].split("，")[2:4], ["登記建坪約30.2坪", "另有未保存登記約15.1坪"])
check("特色重跑不會再變", F.AREA_WORDS.sub(lambda m: F.area_words(part), part["feat"]), part["feat"])
more = item(detail=A + "(包含未保存登記建物全部)")
check("沒寫面積的，照樣說還有沒登記的部分", F.area_rows(more),
      "<dt>登記面積</dt><dd>建物 30.2 坪／土地 10.0 坪</dd>\n        <dt>未保存登記面積</dt><dd>有未保存登記的部分，面積請看法院公告</dd>")
check("特色也說，重跑不會再變", (more["feat"].split("，")[2:4], F.AREA_WORDS.sub(lambda m: F.area_words(more), more["feat"]) == more["feat"]),
      (["登記建坪約30.2坪", "另有未保存登記的部分"], True))
check("沒寫面積的也不算單價", more["unit"], "")
check("講稿去掉小數", F.area_words(part, say=True), "登記建坪約30坪，另有未保存登記約15坪")
check("不到 1 坪的唸法", F.area_words({"reg": 30.2, "unreg": 0.4, "bld": 30.6}, say=True), "登記建坪約30坪，另有未保存登記不到1坪")
check("有沒登記的面積就不算單價", part["unit"], "")
check("單價被進位就改用算出來的", item()["unit"], "23.2")
check("單價差不到 0.1 就照來源", item(unit="23.1")["unit"], "23.1")

# ---------- 拍賣 ----------
offer = item(time="00:00")
check("公告應買", (F.auc_of(offer), offer["when"], F.date_words(offer)),
      ("公告應買", "公告應買　期限到 2099/2/5", "公告應買，期限到 2099/2/5"))
check("應買不再寫甜蜜點", offer["feat"][-6:], "公告應買中。")
check("來源的拍次和時間不動", (offer["auc"], offer["time"]), ("第三拍", "00:00"))
gold = item(case="PTD115屏金職午字第1號", time="10：30")
check("金拍的開標時間和地點", (gold["openTime"], gold["court"].split("，")[0]), ("11:00", "台灣金融資產服務公司（受臺灣屏東地方法院委託）"))
check("金拍短格式案號", F.is_tfasc({"case": "KSD115酉375金"}), True)
check("一般案件不是金拍", F.is_tfasc({"case": "KSD115司執金字第1號"}), False)
F.AUC_FIX["w4"] = ("2099-02-05", "第六拍")
check("公告的拍次", (item(code="w4")["when"], item(code="w4")["feat"][-9:]), ("第六拍　2099/2/5 開標", "，六拍破盤價機會。"))
check("開標日變了就不再套用", F.auc_of(item(code="w4", dateISO="2099-03-05")), "第三拍")
check("查不到不寫成沒有", (item()["school"], item()["shop"]), (F.NO_SCHOOL, F.NO_SHOP))

# ---------- 物件頁 ----------
PAGE = """<body data-auction="2099-02-05" data-auction-time="09:30">
<div class="expired-banner">⚠ 舊</div>
<span class="chip">透天</span><span class="chip">第三拍</span>
<dt>登記坪數</dt><dd>建坪 45.4 坪／地坪 10.0 坪 <span class="sub">（單價約 24 萬/坪）</span></dd>
<dt>拍賣單位、法院</dt><dd>臺灣高雄地方法院</dd>
<dt>拍賣日期</dt><dd>2 月 5 日（2099-02-05）　09:30 開標</dd>
<dt>目前拍別</dt><dd>第三拍</dd>
<dt>物件特色</dt><dd>舊</dd>
<dt>交通機能</dt><dd>舊</dd>
<dt>生活購物</dt><dd>舊</dd>
<dt>鄰近學校</dt><dd>舊</dd>
<a href="舊" target="_blank" rel="noopener">📍 地圖定位</a>
<li><b>下架規則：</b>舊</li>
<li><b>投標時限：</b>舊</li>
<span id="narrText" hidden>透天厝，建坪約45坪，鄰近測試國小，交通進出便捷，三拍價格甜蜜點。地坪約10坪。2月5號第三拍，底價七百萬，有點交。</span>
"""
mix = item(time="00:00", bld=45.4, detail=A + "\n2‧同址(未保存)，合計：50㎡")
new = F.page(mix, PAGE)
check("物件頁重跑不會再變", F.page(mix, new), new)
for text in ('data-auction-time="00:00"', '<span class="chip">公告應買</span>', "<dt>登記面積</dt><dd>建物 30.2 坪／土地 10.0 坪</dd>",
             "<dt>未保存登記面積</dt><dd>15.1 坪</dd>", "<dt>應買期限</dt><dd>到 2 月 5 日（2099-02-05）止</dd>", "應買期限到 2099-02-05 止",
             "登記建坪約30坪，另有未保存登記約15坪，鄰近測試國小", "公告應買中。地坪約10坪。公告應買，期限到2月5號，底價七百萬"):
    check(text, text in new, True)
check("應買頁沒有開標和第幾拍", ("開標" in new, "第三拍" in new, "單價" in new), (False, False, False))
back = F.page(item(bld=45.4, detail=A + "\n2‧同址，合計：50㎡"), new)
check("改回一般拍賣也能換回來", ("應買" in back, "2月5號第三拍，底價" in back, back.count("<dt>未保存登記面積")), (False, True, 0))
check("金拍的拍賣日期", "　10:30 起投標，11:00 開標</dd>" in F.page(gold, PAGE), True)
try:
    F.page(mix, PAGE.replace("投標時限", "別的"))
    check("頁面對不上要停下來", "沒有", "丟出 ValueError")
except ValueError:
    OK += 1

print(f"{'✗' if FAIL else '✓'} {OK} 項通過" + (f"、{FAIL} 項失敗" if FAIL else ""))
raise SystemExit(bool(FAIL))
