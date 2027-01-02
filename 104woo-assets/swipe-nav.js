/*
 * swipe-nav.js — 物件頁的「上物件／下物件」：跳過已下架的物件，並支援手機滑動
 *
 * 一、跳過已下架（liveNav）
 *   頁面裡寫死的導覽連結是照代號排的，隔壁物件開標後就會連到「已下架」的頁面。
 *   這裡在頁面載入後把連結改指向最近一個仍在架上的物件：
 *     1. 從總覽點進來 -> 照總覽當時的篩選結果與排序走（sessionStorage 的 qa_list）
 *     2. 直接開連結進來 -> 順著各頁既有的導覽鏈往下找，直到遇到沒下架的
 *   下架與否一律問 delist.js；斷線或找不到時保留原本的連結。
 *
 * 二、照片區的左右滑動切換
 * 手機上在大圖區域滑動即可換物件：
 *   左滑（手指往左）-> 上一個物件
 *   右滑（手指往右）-> 下一個物件
 * 方向對應畫面上導覽列的位置：「⬅ 上物件」在左、「下物件 ➡」在右，
 * 往哪邊滑就去哪邊的物件。
 *
 * 目的地直接讀頁面既有的導覽連結，所以不需要每頁另外寫死網址；
 * 連結是 class="off"（沒有上／下一個）時該方向就不作用。
 */
(function liveNav() {
  "use strict";

  var LABEL = { prev: "上物件", next: "下物件" };
  var MAX_HOPS = 40;    // 防呆：導覽鏈接成迴圈時不要一直抓

  function linkOf(root, dir) {
    var links = root.querySelectorAll(".nav-row a");
    for (var i = 0; i < links.length; i++) {
      if (links[i].textContent.indexOf(LABEL[dir]) >= 0) return links[i];
    }
    return null;
  }
  function codeOf(a) {
    var m = a && !a.classList.contains("off") && /(w\d+)\/?$/.exec(a.getAttribute("href") || "");
    return m ? m[1] : null;
  }
  function point(a, code, text) {
    a.classList.remove("off");
    a.setAttribute("href", "../" + code + "/");
    a.textContent = text;
  }
  function turnOff(a, dir) {
    a.classList.add("off");
    a.setAttribute("href", "#");
    a.textContent = dir === "prev" ? "⬅ 上物件" : "下物件 ➡";
  }

  // 總覽存下來的清單：[[代號, 名稱, 開標日, 開標時間], ...]；本頁不在清單裡就不用
  function fromList(here) {
    var list, at = -1;
    try { list = JSON.parse(sessionStorage.getItem("qa_list")); } catch (e) { return false; }
    if (!Array.isArray(list)) return false;
    for (var i = 0; i < list.length; i++) if (list[i][0] === here) { at = i; break; }
    if (at < 0) return false;
    ["prev", "next"].forEach(function (dir) {
      var a = linkOf(document, dir), step = dir === "prev" ? -1 : 1;
      if (!a) return;
      for (var j = at + step; j >= 0 && j < list.length; j += step) {
        if (Delist.isOff(list[j][0], list[j][2], list[j][3])) continue;
        point(a, list[j][0], dir === "prev" ? "⬅ 上物件｜" + list[j][1] : "下物件｜" + list[j][1] + " ➡");
        return;
      }
      turnOff(a, dir);
    });
    return true;
  }

  // 順著導覽鏈找：抓隔壁頁，已下架就再看它的隔壁
  function follow(dir) {
    var a = linkOf(document, dir), hops = 0;
    function look(code, text) {
      if (++hops > MAX_HOPS) return;
      fetch("../" + code + "/").then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.text();
      }).then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        var d = doc.body.dataset;
        if (!Delist.isOff(code, d.auction, d.auctionTime)) {
          if (hops > 1) point(a, code, text);
          return;
        }
        var b = linkOf(doc, dir), next = codeOf(b);
        if (next) look(next, b.textContent); else turnOff(a, dir);
      }).catch(function () {});
    }
    var first = codeOf(a);
    if (first) look(first, a.textContent);
  }

  if (!window.Delist || !document.querySelector(".nav-row")) return;
  var me = /(w\d+)\/(?:index\.html)?$/.exec(location.pathname);
  if (me && fromList(me[1])) return;
  if (!window.fetch || !window.DOMParser) return;
  follow("prev");
  follow("next");
})();

(function () {
  "use strict";

  var mid = document.querySelector(".hero .mid");
  if (!mid || !("ontouchstart" in window)) return;

  // 從導覽列取出上／下物件的網址（class="off" 代表到頭了）
  function targetOf(label) {
    var links = document.querySelectorAll(".nav-row a");
    for (var i = 0; i < links.length; i++) {
      var a = links[i];
      if (a.textContent.indexOf(label) < 0) continue;
      if (a.classList.contains("off")) return null;
      var href = a.getAttribute("href");
      return href && href !== "#" ? href : null;
    }
    return null;
  }

  var MIN_DIST = 60;    // 至少要滑這麼多 px 才算數
  var MAX_TIME = 800;   // 太慢的拖曳不算滑動
  var RATIO = 1.5;      // 水平位移要明顯大於垂直，避免和上下捲動打架

  var x0 = 0, y0 = 0, t0 = 0, tracking = false;

  mid.addEventListener("touchstart", function (e) {
    if (e.touches.length !== 1) { tracking = false; return; }
    var t = e.touches[0];
    x0 = t.clientX; y0 = t.clientY; t0 = Date.now();
    tracking = true;
  }, { passive: true });

  mid.addEventListener("touchend", function (e) {
    if (!tracking) return;
    tracking = false;

    var t = e.changedTouches[0];
    var dx = t.clientX - x0;
    var dy = t.clientY - y0;
    if (Date.now() - t0 > MAX_TIME) return;
    if (Math.abs(dx) < MIN_DIST) return;
    if (Math.abs(dx) < Math.abs(dy) * RATIO) return;   // 判定為上下捲動

    var href = dx < 0 ? targetOf("上物件") : targetOf("下物件");
    if (href) location.href = href;
  }, { passive: true });

  mid.addEventListener("touchcancel", function () { tracking = false; }, { passive: true });
})();
