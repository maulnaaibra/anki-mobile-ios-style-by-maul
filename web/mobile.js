(function () {
  "use strict";

  function block(e) {
    try { e.preventDefault(); } catch (err) {}
  }

  document.addEventListener("dragstart", block, true);
  document.addEventListener("drop", block, true);
  document.addEventListener("gesturestart", block, { passive: false });

  document.addEventListener(
    "selectstart",
    function (e) {
      var t = e.target;
      if (t && t.closest && t.closest("input, textarea, [contenteditable='true']")) return;
      e.preventDefault();
    },
    true
  );

  document.addEventListener(
    "touchmove",
    function (e) {
      if (e.touches && e.touches.length > 1) e.preventDefault();
    },
    { passive: false }
  );

  document.addEventListener(
    "contextmenu",
    function (e) {
      var t = e.target;
      if (t && t.closest && t.closest("input, textarea, [contenteditable='true']")) return;
      e.preventDefault();
    },
    true
  );

  // Tombol gerigi (pengaturan deck): pastikan selalu kebuka + area sentuh besar
  document.addEventListener(
    "click",
    function (e) {
      try {
        var opts = e.target && e.target.closest ? e.target.closest("td.opts") : null;
        if (!opts) return;
        var row = opts.closest("tr.deck");
        if (!row) return;
        e.preventDefault();
        e.stopPropagation();
        if (window.pycmd) pycmd("opts:" + row.id);
      } catch (err) {}
    },
    true
  );

  // Tekan lama (long-press) baris deck = buka menu pengaturan deck (seperti AnkiDroid)
  var lpTimer = null, lpRow = null, lpX = 0, lpY = 0, lpFired = false;
  function cancelLp() {
    if (lpTimer) { clearTimeout(lpTimer); lpTimer = null; }
  }
  document.addEventListener(
    "touchstart",
    function (e) {
      try {
        if (!e.touches || e.touches.length !== 1) return;
        var row = e.target && e.target.closest ? e.target.closest("tr.deck") : null;
        if (!row) return;
        if (e.target.closest("a.deck, a.collapse, td.opts")) return;
        lpRow = row;
        lpX = e.touches[0].clientX;
        lpY = e.touches[0].clientY;
        lpFired = false;
        cancelLp();
        lpTimer = setTimeout(function () {
          lpTimer = null;
          if (!lpRow) return;
          lpFired = true;
          var id = lpRow.id;
          lpRow.classList.add("ml-touch");
          if (window.pycmd) pycmd("opts:" + id);
        }, 500);
      } catch (err) {}
    },
    { passive: true, capture: true }
  );
  document.addEventListener(
    "touchmove",
    function (e) {
      try {
        if (!lpTimer || !e.touches || e.touches.length !== 1) return;
        var dx = e.touches[0].clientX - lpX;
        var dy = e.touches[0].clientY - lpY;
        if (Math.abs(dx) > 12 || Math.abs(dy) > 12) cancelLp();
      } catch (err) {}
    },
    { passive: true, capture: true }
  );
  document.addEventListener(
    "touchend",
    function (e) {
      cancelLp();
      if (lpFired) {
        lpFired = false;
        try { e.preventDefault(); e.stopPropagation(); } catch (err) {}
        if (lpRow) lpRow.classList.remove("ml-touch");
        lpRow = null;
      }
    },
    { passive: false, capture: true }
  );
  document.addEventListener(
    "touchcancel",
    function () {
      cancelLp();
      lpFired = false;
      if (lpRow) lpRow.classList.remove("ml-touch");
      lpRow = null;
    },
    { passive: true, capture: true }
  );

  // Highlight sederhana saat baris deck disentuh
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

  // Kedalaman subdeck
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

  // Pisahkan angka New + Learn + Review dari tombol Show Answer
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

  // Hanya tampilkan Again (1) & Good (3); sembunyikan Hard (2) & Easy (4)
  function filterAnswerButtons() {
    try {
      var tds = document.querySelectorAll("#middle td");
      for (var i = 0; i < tds.length; i++) {
        var td = tds[i];
        var b = td.querySelector("button[data-ease]");
        if (!b) continue;
        var ease = String(b.getAttribute("data-ease"));
        if (ease === "2" || ease === "4") {
          td.classList.add("ml-hide-ease");
          td.style.display = "none";
          b.style.display = "none";
        }
      }
    } catch (err) {}
  }

  // Swipe dari tepi kiri ke kanan (atau tepi kanan ke kiri) = kembali ke daftar deck
  function installSwipeBack() {
    try {
      if (!document.getElementById("qa") && !document.getElementById("study")) return;
      if (window.__mlSwipeBackInstalled) return;
      window.__mlSwipeBackInstalled = true;
      var tracking = false, sx = 0, sy = 0, lx = 0, ly = 0, st = 0, edge = "";
      function goBack() {
        try { if (window.pycmd) pycmd("ml_back"); } catch (err) {}
      }
      function check() {
        var dx = lx - sx, dy = ly - sy;
        if (Date.now() - st > 1500) return false;
        if (Math.abs(dy) > 80) return false;
        if (edge === "left" && dx > 60) { goBack(); return true; }
        if (edge === "right" && dx < -60) { goBack(); return true; }
        return false;
      }
      document.addEventListener(
        "touchstart",
        function (e) {
          if (!e.touches || e.touches.length !== 1) return;
          var t = e.touches[0];
          var w = window.innerWidth || 400;
          if (t.clientX <= 180) edge = "left";
          else if (t.clientX >= w - 180) edge = "right";
          else { tracking = false; return; }
          tracking = true;
          sx = lx = t.clientX;
          sy = ly = t.clientY;
          st = Date.now();
        },
        { passive: true, capture: true }
      );
      document.addEventListener(
        "touchmove",
        function (e) {
          if (!tracking || !e.touches || e.touches.length !== 1) return;
          var t = e.touches[0];
          lx = t.clientX;
          ly = t.clientY;
          if (check()) tracking = false;
        },
        { passive: true, capture: true }
      );
      document.addEventListener(
        "touchend",
        function (e) {
          if (!tracking) return;
          try {
            if (e.changedTouches && e.changedTouches.length) {
              lx = e.changedTouches[0].clientX;
              ly = e.changedTouches[0].clientY;
            }
          } catch (err) {}
          if (!check()) { /* tidak cukup jauh */ }
          tracking = false;
        },
        { passive: true, capture: true }
      );
      document.addEventListener(
        "touchcancel",
        function () { tracking = false; },
        { passive: true, capture: true }
      );
    } catch (err) {}
  }

  // Toggle AnkiConnect di bar paling atas (khusus TopToolbar, jangan di preview/card)
  function setupACToggle() {
    try {
      if (window.__ML_IS_TOPBAR !== true) return;
      var header = document.querySelector(".header");
      if (!header || !header.querySelector(".toolbar") || document.getElementById("ml-ac-bar")) return;
      var bar = document.createElement("div");
      bar.id = "ml-ac-bar";
      bar.className = "ml-ac-bar";
      bar.innerHTML =
        '<span class="ml-ac-item"><span class="ml-ac-text">AnkiConnect</span>' +
        '<label class="ml-switch"><input type="checkbox" id="ml-ac-checkbox">' +
        '<span class="ml-slider"></span></label></span>';
      header.insertBefore(bar, header.firstChild);
      var cb = bar.querySelector("#ml-ac-checkbox");
      cb.checked = !!window.__ML_AC_ENABLED;
      cb.addEventListener("change", function () {
        try {
          if (window.pycmd) pycmd("ml_ac:" + (cb.checked ? "1" : "0"));
        } catch (err) {}
      });
    } catch (err) {}
  }

  function disableDeckDrag() {
    try {
      if (window.jQuery) {
        window.jQuery("tr.deck").draggable("destroy");
        window.jQuery("tr.deck").droppable("destroy");
        window.jQuery("tr.top-level-drag-row").droppable("destroy");
      }
    } catch (err) {}
    try {
      document.documentElement.style.overflowX = "clip";
      document.body.style.overflowX = "clip";
      document.documentElement.style.webkitOverflowScrolling = "touch";
      document.body.style.webkitOverflowScrolling = "touch";
      document.documentElement.style.scrollBehavior = "smooth";
      document.body.style.scrollBehavior = "smooth";
    } catch (err) {}
  }

  // Kunci bar atas/bawah supaya nggak bisa digeser/di-scroll sama sekali
  function lockBars() {
    try {
      if (window.__mlBarsLocked) return;
      var isBar =
        window.__ML_IS_TOPBAR === true ||
        (!!document.querySelector(".header .toolbar") && !document.getElementById("qa") && !document.querySelector("tr.deck") && !document.getElementById("study")) ||
        (!!document.getElementById("outer") && !document.getElementById("qa") && !document.querySelector("tr.deck") && !document.getElementById("study"));
      if (!isBar) return;
      window.__mlBarsLocked = true;
      document.documentElement.style.overflow = "hidden";
      document.body.style.overflow = "hidden";
      document.documentElement.style.touchAction = "none";
      document.body.style.touchAction = "none";
      document.addEventListener(
        "touchmove",
        function (e) { e.preventDefault(); },
        { passive: false, capture: true }
      );
    } catch (err) {}
  }

  function runAll() {
    markDepths();
    disableDeckDrag();
    fixShowAnswerCounts();
    filterAnswerButtons();
    setupACToggle();
    installSwipeBack();
    lockBars();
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

  try {
    var obs = new MutationObserver(function () {
      clearTimeout(window.__mlDepthTimer);
      window.__mlDepthTimer = setTimeout(function () {
        markDepths();
        disableDeckDrag();
        fixShowAnswerCounts();
        filterAnswerButtons();
      }, 60);
    });
    if (document.body) obs.observe(document.body, { childList: true, subtree: true });
    else document.addEventListener("DOMContentLoaded", function () {
      obs.observe(document.body, { childList: true, subtree: true });
    });
  } catch (err) {}
})();
