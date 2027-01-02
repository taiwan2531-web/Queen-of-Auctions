/*!
 * delist.js — 法拍物件「下架判定」單一真理源（deep module）
 * ------------------------------------------------------------------
 * 下架規則只在這裡定義一次，總覽（104woo.html）與每一張物件頁都消費它。
 * 規則：開標時刻 + DELIST_HOURS 小時後自動下架。
 *       開標時間為 "00:00"（公告應買，日期是應買期限）、空或無法解析時，
 *       以當日 17:00 起算，避免在期限結束或真正開標前就下架。
 *       時區固定台灣 +08:00，與檢視者所在時區無關。
 *
 * 對外 interface（小）：
 *   Delist.isExpired(dateISO, time, nowMs?) -> boolean   純函式，不碰 DOM
 *   Delist.stopReason(code, dateISO)        -> string     停拍／拍定／待確認；沒有就是空字串
 *   Delist.isOff(code, dateISO, time, nowMs?) -> boolean  已過期，或在下面的 STOPPED 名單裡
 *   Delist.applyToPage()                    -> void       讀 body.dataset 套用下架 UI
 *   Delist.DELIST_HOURS                     -> number     下架時窗常數
 */
(function (global) {
  'use strict';

  // 2026-12-29 網站由 GitHub Pages 搬到 Cloudflare Pages。
  // 已發出去的 tinyurl 與分享連結仍指向舊網址，在這裡轉到新站的同一頁。
  // 放在本檔是因為總覽與每張物件頁都已載入它，不必改動 593 頁。
  if (typeof location !== 'undefined' && location.hostname === 'taiwan2531-web.github.io'
      && location.pathname.indexOf('/Queen-of-Auctions/') === 0) {
    location.replace('https://queen-of-auctions.pages.dev/'
      + location.pathname.slice('/Queen-of-Auctions/'.length) + location.search + location.hash);
  }

  var DELIST_HOURS = 3;

  // 開標日還沒到，但官方公告已停拍、已拍定，或查不到公告的物件。
  // 格式：代號: [網站上的開標日, 原因]。重新排定拍賣後開標日會變，對不上就自動恢復刊登。
  // 要有人看過公告才加進來，不要由程式自動加：104 上找不到的物件不一定是停拍。
  // build_seo.py 和 make_posts.py 也讀這一行，維持單行 JSON。
  var STOPPED = {"w1372":["2027-01-05","停拍"],"w1128":["2027-01-06","停拍"],"w1156":["2027-01-06","停拍"],"w433":["2027-01-12","拍定"],"w795":["2027-01-28","拍定"],"w1040":["2027-02-19","拍定"],"w999":["2027-03-16","待確認"],"w1006":["2027-03-16","待確認"],"w960":["2027-03-09","待確認"],"w1396":["2027-03-16","待確認"],"w950":["2027-02-22","待確認"],"w975":["2027-03-03","待確認"],"w1016":["2027-03-17","待確認"],"w1017":["2027-03-17","待確認"],"w1077":["2027-03-20","待確認"],"w1079":["2027-03-20","待確認"],"w1099":["2027-03-17","待確認"]};
  var STOP_TEXT = {
    '停拍': '本物件已停拍，原訂的拍賣不舉行。之後會不會再拍，以法院公告為準。',
    '拍定': '本物件已經拍定，不再接受投標或應買。',
    '待確認': '本物件暫停刊登，目前查不到官方公告。'
  };

  // 內部：由 dateISO + time 算出開標時刻 Date；時間未知回退 17:00；無日期回 null
  function aucStart(dateISO, time) {
    if (!dateISO) return null;
    var m = String(time || '').replace(/：/g, ':').match(/(\d{1,2}):(\d{2})/);
    var hh = '17', mm = '00';                 // 預設：時間未知 → 保守 17:00
    if (m) {
      var h = m[1].length < 2 ? '0' + m[1] : m[1];
      var mi = m[2];
      if (!(h === '00' && mi === '00')) {      // "00:00" 是公告應買，沒有開標時間，維持 17:00
        hh = h; mm = mi;
      }
    }
    var t = new Date(dateISO + 'T' + hh + ':' + mm + ':00+08:00');
    return isNaN(t.getTime()) ? null : t;
  }

  // 純判斷式：這個開標時刻 + N 小時是否已過。可注入 nowMs 供測試。
  function isExpired(dateISO, time, nowMs) {
    var t = aucStart(dateISO, time);
    if (t == null) return false;
    if (nowMs == null) nowMs = Date.now();
    return nowMs - t.getTime() > DELIST_HOURS * 3600000;
  }

  function stopReason(code, dateISO) {
    var s = STOPPED[code];
    return s && s[0] === dateISO ? s[1] : '';
  }

  function isOff(code, dateISO, time, nowMs) {
    return !!stopReason(code, dateISO) || isExpired(dateISO, time, nowMs);
  }

  // 停拍或拍定的物件頁：拿掉照片上的開標日和全部拍賣資訊，只留名稱、說明和聯絡資訊。
  // 聯絡資訊那一塊有經紀業名稱，廣告必須註明，不能一起拿掉。
  function showStopped(why) {
    document.documentElement.classList.add('expired');
    document.title = '物件已下架｜法拍找慧瑜';
    document.querySelectorAll('.wrap .tags, .wrap .hero .mid, .wrap .grid .panel').forEach(function (el) {
      var h = el.querySelector('h3');
      if (h && h.textContent.indexOf('聯絡與服務資訊') >= 0) el.style.gridColumn = '1/-1';
      else el.remove();
    });
    var n = document.querySelector('.wrap .expired-banner');
    if (n) n.textContent = '⚠ ' + STOP_TEXT[why];
  }

  // 物件頁專用：讀取 <body data-auction="YYYY-MM-DD" data-auction-time="HH:mm">
  // 若已過期，套上 expired class、改標題（隱藏語音由 CSS 的 html.expired 規則負責）。
  function applyToPage() {
    var b = (typeof document !== 'undefined') && document.body;
    if (!b || !b.dataset || !b.dataset.auction) return;
    var me = /\/(w\d+)\/(?:index\.html)?$/.exec(location.pathname);
    var why = me ? stopReason(me[1], b.dataset.auction) : '';
    if (why) { showStopped(why); return; }
    if (isExpired(b.dataset.auction, b.dataset.auctionTime || '')) {
      document.documentElement.classList.add('expired');
      document.title = '物件已下架｜法拍找慧瑜';
    }
  }

  var Delist = { isExpired: isExpired, stopReason: stopReason, isOff: isOff, STOP_TEXT: STOP_TEXT,
                 applyToPage: applyToPage, DELIST_HOURS: DELIST_HOURS };

  // 匯出：瀏覽器掛 global.Delist；CommonJS（測試用 node）也可 require
  global.Delist = Delist;
  if (typeof module !== 'undefined' && module.exports) module.exports = Delist;

  // 物件頁載入即套用；<script src> 置於語音 script 之前，故 body 已存在可同步執行，
  // 確保 expired class 在語音 player script 執行前就設好。
  if (typeof document !== 'undefined') {
    if (document.body) applyToPage();
    else document.addEventListener('DOMContentLoaded', applyToPage);
  }

  // 順便載入推廣成效統計（track.js 內沒填 GA_ID 就什麼都不做）。
  // 同樣因為總覽與每張物件頁都已掛本檔，不必改動每一頁。
  if (typeof document !== 'undefined' && document.currentScript && document.head) {
    var tr = document.createElement('script');
    tr.async = true;
    tr.src = document.currentScript.src.replace(/delist\.js.*$/, 'track.js');
    document.head.appendChild(tr);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this);
