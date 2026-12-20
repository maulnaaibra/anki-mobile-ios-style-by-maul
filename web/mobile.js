(function () {
  "use strict";

  function block(e) {
    try { e.preventDefault(); } catch (err) {}
  }

  // Cegah elemen digeser/di-drag (termasuk gambar/link/baris deck)
  document.addEventListener("dragstart", block, true);
  document.addEventListener("drop", block, true);
  document.addEventListener("gesturestart", block, { passive: false });

  // Cegah seleksi teks di UI (kecuali input/edit)
  document.addEventListener(
    "selectstart",
    function (e) {
      var t = e.target;
      if (t && t.closest && t.closest("input, textarea, [contenteditable='true']")) return;
      e.preventDefault();
    },
    true
  );

  // Cegah zoom pinch / geser 2 jari
  document.addEventListener(
    "touchmove",
    function (e) {
      if (e.touches && e.touches.length > 1) e.preventDefault();
    },
    { passive: false }
  );

  // Cegah menu long-press / callout di UI (kecuali input/edit)
  document.addEventListener(
    "contextmenu",
    function (e) {
      var t = e.target;
      if (t && t.closest && t.closest("input, textarea, [contenteditable='true']")) return;
      e.preventDefault();
    },
    true
  );

  // Highlight sederhana saat baris deck disentuh (tanpa efek getar/geser)
  function markTouch(e) {
    var row = e.target && e.target.closest ? e.target.closest("tr.deck") : null;
    if (row) row.classList.add("ml-touch");
  }
  function clearTouch(e) {
    var row = e.target && e.target.closest ? e.target.closest("tr.deck") : null;
    if (!row) return;
    setTimeout(function () { row.classList.remove("ml-touch"); }, 180);
  }
  document.addEventListener("touchstart", markTouch, { passive: true, capture: true });
  document.addEventListener("touchend", clearTouch, { passive: true, capture: true });
  document.addEventListener("touchcancel", clearTouch, { passive: true, capture: true });

  // Beri kedalaman (indentasi & gaya) untuk subdeck
  function markDepths() {
    try {
      var rows = document.querySelectorAll("tr.deck");
      for (var i = 0; i < rows.length; i++) {
        var tr = rows[i];
        var td = tr.querySelector("td.decktd");
        if (!td) continue;
        var html = td.innerHTML || "";
        var pre = html.split("<a")[0];
        var n = (pre.match(/&nbsp;|\u00a0/g) || []).length;
        var depth = Math.round(n / 6);
        tr.setAttribute("data-depth", String(depth));
        tr.style.setProperty("--ml-depth", String(depth));
        if (depth > 0) tr.classList.add("ml-subdeck");
        else tr.classList.remove("ml-subdeck");
      }
    } catch (err) {}
  }

  // Pisahkan angka New + Learn + Review dari tombol Show Answer (taruh di atasnya)
  function fixShowAnswerCounts() {
    try {
      var btn = document.getElementById("ansbut");
      if (!btn) return;
      var stat = btn.querySelector(".stattxt");
      if (!stat) return;
      var parent = btn.parentElement;
      if (!parent) return;
      var box = parent.querySelector(".ml-counts");
      if (!box) {
        box = document.createElement("div");
        box.className = "ml-counts";
        box.innerHTML = stat.innerHTML;
        parent.insertBefore(box, btn);
      }
      stat.remove();
    } catch (err) {}
  }

  // Matikan drag & drop baris deck bawaan Anki (jQuery UI)
  function disableDeckDrag() {
    try {
      if (window.jQuery) {
        window.jQuery("tr.deck").draggable("destroy");
        window.jQuery("tr.deck").droppable("destroy");
        window.jQuery("tr.top-level-drag-row").droppable("destroy");
      }
    } catch (err) {}
    try {
      document.documentElement.style.overflowX = "hidden";
      document.body.style.overflowX = "hidden";
    } catch (err) {}
  }

  function runAll() {
    markDepths();
    disableDeckDrag();
    fixShowAnswerCounts();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      runAll();
      setTimeout(runAll, 100);
      setTimeout(runAll, 400);
      setTimeout(runAll, 1000);
    });
  } else {
    runAll();
    setTimeout(runAll, 100);
    setTimeout(runAll, 400);
    setTimeout(runAll, 1000);
  }

  // Kalau konten deck list di-update tanpa reload halaman
  try {
    var obs = new MutationObserver(function () {
      clearTimeout(window.__mlDepthTimer);
      window.__mlDepthTimer = setTimeout(function () {
        markDepths();
        disableDeckDrag();
        fixShowAnswerCounts();
      }, 60);
    });
    if (document.body) obs.observe(document.body, { childList: true, subtree: true });
    else document.addEventListener("DOMContentLoaded", function () {
      obs.observe(document.body, { childList: true, subtree: true });
    });
  } catch (err) {}
})();
