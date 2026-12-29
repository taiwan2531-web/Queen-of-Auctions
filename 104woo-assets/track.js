/*
 * track.js — 推廣成效統計（Google Analytics 4）
 *
 * 只要把 GA_ID 填成 GA4 的「評估 ID」（G- 開頭）就會啟用；留空＝完全不載入、不送任何資料。
 * GA_ID 會公開在網頁原始碼裡，這是正常的，它不是金鑰。
 * 🔴 啟用前，總覽頁尾要先加上使用 Google Analytics 與 Cookie 的說明。
 *
 * 除了瀏覽量，另記三種代表「客人有興趣」的動作：
 *   line_click  點「加 LINE」        phone_click  點電話        voice_play  按「聽介紹」
 * 每筆都帶物件代號 item_code（總覽頁為 overview），不送姓名、電話等個人資料。
 *
 * 由 delist.js 載入（總覽與每張物件頁都已掛它），只在正式網址執行，
 * 本機與 Cloudflare 預覽網址不計入。管理版不計入。
 */
(function () {
  "use strict";
  var GA_ID = "";
  var HOST = "queen-of-auctions.pages.dev";

  if (!GA_ID || location.hostname !== HOST) return;
  if (location.hash.indexOf("#/admin") === 0) return;
  try { if (sessionStorage.getItem("qa_admin_ok") === "1") return; } catch (e) {}

  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }
  gtag("js", new Date());
  // 不開廣告個人化與跨站追蹤，只做站內統計
  gtag("config", GA_ID, { allow_google_signals: false, allow_ad_personalization_signals: false });
  var s = document.createElement("script");
  s.async = true;
  s.src = "https://www.googletagmanager.com/gtag/js?id=" + GA_ID;
  document.head.appendChild(s);

  function itemCode() {
    var m = /\/(w\d+)(\/|$)/.exec(location.pathname);
    return m ? m[1] : "overview";
  }
  function send(name) {
    gtag("event", name, { item_code: itemCode(), transport_type: "beacon" });
  }

  // capture 階段監聽：頁面自己的程式攔下點擊時也記得到
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var a = t.closest("a[href]");
    if (a) {
      var href = a.getAttribute("href");
      if (href.indexOf("tel:") === 0) send("phone_click");
      else if (/^https:\/\/(line\.me|lin\.ee)\//.test(href)) send("line_click");
      return;
    }
    var b = t.closest("#voiceBtn");
    if (b && !b.classList.contains("playing")) send("voice_play");   // 播放中再按是停止，不記
  }, true);
})();
