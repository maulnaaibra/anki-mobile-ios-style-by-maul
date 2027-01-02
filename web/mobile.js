(function () {
  "use strict";
  var ML_JS_VERSION = "178";
  window.__ML_JS_VERSION = ML_JS_VERSION;
  // Pause animasi latar (Memory Forest / CSS animation) saat dialog native
  // terbuka supaya UI Qt di atasnya tetap 60fps dan tidak ngelag.
  var ML_rafOrig = window.requestAnimationFrame ? window.requestAnimationFrame.bind(window) : null;
  var ML_rafCanc = window.cancelAnimationFrame ? window.cancelAnimationFrame.bind(window) : null;
  var ML_bgPaused = false;
  var ML_pausedRafs = {};
  var ML_pausedSeq = 0;
  if (ML_rafOrig) {
    window.requestAnimationFrame = function (cb) {
      try {
        if (ML_bgPaused && typeof cb === "function") {
          var id = --ML_pausedSeq;
          ML_pausedRafs[id] = cb;
          return id;
        }
      } catch (err) {}
      return ML_rafOrig(cb);
    };
    window.cancelAnimationFrame = function (id) {
      try {
        if (typeof id === "number" && id < 0) {
          delete ML_pausedRafs[id];
          return;
        }
      } catch (err) {}
      try { if (ML_rafCanc) return ML_rafCanc(id); } catch (err) {}
    };
  }
  window.__mlPauseBg = function (paused) {
    try {
      paused = !!paused;
      if (paused === ML_bgPaused) return;
      ML_bgPaused = paused;
      try { document.documentElement.classList.toggle("ml-bg-paused", paused); } catch (err) {}
      if (!paused) {
        var q = ML_pausedRafs;
        ML_pausedRafs = {};
        if (ML_rafOrig) {
          for (var k in q) {
            if (Object.prototype.hasOwnProperty.call(q, k)) {
              try { ML_rafOrig(q[k]); } catch (err) {}
            }
          }
        }
      }
    } catch (err) {}
  };
  var ML_UI_STYLE = window.__ML_UI_STYLE === "classic" ? "classic" : "ios";
  var ML_PHILIA_LOGO = "data:image/png;base64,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";

  window.__mlSetWallpaper = function (url) {
    try {
      var st = document.getElementById("ml-wallpaper-dyn");
      function ensureStyle() {
        if (!st) {
          st = document.createElement("style");
          st.id = "ml-wallpaper-dyn";
          (document.head || document.documentElement).appendChild(st);
        }
        return st;
      }
      function normUrl(u) {
        try {
          return new URL(String(u), location.href).href;
        } catch (err) {
          return String(u || "");
        }
      }
      function currentBg() {
        try {
          var cs = getComputedStyle(document.documentElement, "::before");
          var bg = (cs && cs.backgroundImage) || "";
          var m = bg.match(/url\(["']?(.*?)["']?\)/);
          return m ? normUrl(m[1]) : "";
        } catch (err) {
          return "";
        }
      }
      function baseOpacity() {
        try {
          var o = getComputedStyle(document.documentElement, "::before").opacity;
          if (o === "" || o === null || isNaN(parseFloat(o))) return "1";
          return String(o);
        } catch (err) {
          return "1";
        }
      }
      function removeOverlay() {
        try {
          var ov0 = document.getElementById("ml-wp-cross");
          if (ov0 && ov0.parentNode) ov0.parentNode.removeChild(ov0);
        } catch (err) {}
      }
      function stopFade() {
        try {
          if (window.__mlWpFadeT1) clearTimeout(window.__mlWpFadeT1);
          if (window.__mlWpFadeRAF) cancelAnimationFrame(window.__mlWpFadeRAF);
        } catch (err) {}
        window.__mlWpFadeT1 = null;
        window.__mlWpFadeRAF = null;
      }
      window.__mlWpFadeToken = (window.__mlWpFadeToken || 0) + 1;
      var token = window.__mlWpFadeToken;
      if (!url) {
        stopFade();
        removeOverlay();
        try {
          if (st) st.remove();
        } catch (err) {}
        window.__mlWpCurrent = "";
        window.__mlWpBaseOpacity = null;
        return;
      }
      var clean = String(url).replace(/["\\\n\r]/g, "");
      var target = normUrl(clean);
      if (!window.__mlWpCurrent) {
        var cur0 = currentBg();
        window.__mlWpCurrent = cur0 || "";
      }
      var old = window.__mlWpCurrent || currentBg();
      if (old && target === old) {
        return;
      }
      var baseOp = window.__mlWpBaseOpacity || baseOpacity();
      window.__mlWpBaseOpacity = baseOp;
      if (!old) {
        // Halaman belum punya wallpaper: langsung pasang tanpa crossfade.
        ensureStyle().textContent =
          'html::before{background-image:url("' + clean + '") !important; opacity:' +
          baseOp + ' !important; transition:none !important;}';
        window.__mlWpCurrent = target;
        return;
      }

      function runCrossfade() {
        if (token !== window.__mlWpFadeToken) return;
        // Crossfade langsung foto lama -> foto baru (tanpa layar hitam):
        // tunggu foto baru selesai dimuat/di-decode, lalu overlay berisi
        // foto LAMA diletakkan di atas, base langsung diganti ke foto BARU,
        // dan overlay foto lama memudar (fade out) ke 0.
        stopFade();
        removeOverlay();
        var oldCssUrl = String(old).replace(/["\\\n\r]/g, "");
        var cs = getComputedStyle(document.documentElement, "::before");
        var ov = document.createElement("div");
        ov.id = "ml-wp-cross";
        ov.style.cssText =
          "position:fixed !important; pointer-events:none !important; z-index:-2 !important; " +
          "top:" + ((cs && cs.top) || "0px") + " !important; " +
          "left:" + ((cs && cs.left) || "0px") + " !important; " +
          "width:" + ((cs && cs.width) || "100vw") + " !important; " +
          "height:" + ((cs && cs.height) || "100vh") + " !important; " +
          "right:auto !important; bottom:auto !important; " +
          'background-image:url("' + oldCssUrl + '") !important; ' +
          "background-size:cover !important; background-position:center center !important; " +
          "background-repeat:no-repeat !important; " +
          "filter:" + ((cs && cs.filter) || "none") + " !important; " +
          "transform:" + ((cs && cs.transform) || "none") + " !important; " +
          "opacity:" + baseOp + " !important; transition:none !important; will-change:opacity;";
        try {
          (document.body || document.documentElement).appendChild(ov);
          void ov.offsetWidth;
        } catch (err) {}
        // Ganti base di bawah overlay ke foto baru.
        ensureStyle().textContent =
          'html::before{background-image:url("' + clean + '") !important; opacity:' +
          baseOp + ' !important; transition:none !important;}';
        window.__mlWpCurrent = target;
        try {
          void getComputedStyle(document.documentElement, "::before").opacity;
        } catch (err) {}
        window.__mlWpFadeRAF = requestAnimationFrame(function () {
          window.__mlWpFadeRAF = requestAnimationFrame(function () {
            if (token !== window.__mlWpFadeToken) return;
            try {
              ov.style.transition = "opacity 520ms ease";
              ov.style.opacity = "0";
            } catch (err) {}
          });
        });
        window.__mlWpFadeT1 = setTimeout(function () {
          window.__mlWpFadeT1 = null;
          try {
            if (window.__mlWpCurrent === target) {
              var cur = document.getElementById("ml-wp-cross");
              if (cur === ov && cur.parentNode) cur.parentNode.removeChild(cur);
            }
          } catch (err) {}
        }, 640);
      }

      // Pastikan foto baru sudah ter-load/decode sebelum mulai fade supaya
      // tidak ada kilatan hitam di iOS saat foto berikutnya belum ter-cache.
      var started = false;
      function proceed() {
        if (started) return;
        started = true;
        runCrossfade();
      }
      try {
        var pre = new Image();
        pre.onload = proceed;
        pre.onerror = function () {};
        pre.src = clean;
        if (pre.complete && pre.naturalWidth > 0) {
          proceed();
        } else if (pre.decode) {
          pre.decode().then(proceed, function () {});
        }
      } catch (err) {
        proceed();
      }
    } catch (err) {}
  };
  window.__mlSetWallpaperMap = function (map) {
    try {
      var slot = window.__ML_WP_SLOT || "home";
      if (map && Object.prototype.hasOwnProperty.call(map, slot)) {
        window.__mlSetWallpaper(map[slot]);
      }
    } catch (err) {}
  };

  var suppressClickUntil = 0;
  var lastUserInputAt = 0;
  var lastTouchActive = false;
  var lastTouchMoved = false;
  var lastTouchStartAt = 0;
  var lastTouchStartX = 0;
  var lastTouchStartY = 0;
  var lastTouchEndAt = 0;
  var lastTouchTapAt = 0;
  var lastScrollAt = 0;
  var lastScrollPos = -1;
  try {
    window.addEventListener("scroll", function () {
      try {
        var y = window.scrollY || window.pageYOffset || 0;
        if (lastScrollPos < 0 || Math.abs(y - lastScrollPos) > 1) {
          lastScrollPos = y;
          lastScrollAt = Date.now();
        }
      } catch (err) {}
    }, { passive: true, capture: true });
  } catch (err) {}
  function mlNoteInput() { lastUserInputAt = Date.now(); }
  document.addEventListener("touchstart", mlNoteInput, { capture: true, passive: true });
  document.addEventListener("pointerdown", mlNoteInput, { capture: true, passive: true });
  document.addEventListener("mousedown", mlNoteInput, { capture: true });
  document.addEventListener(
    "touchstart",
    function (e) {
      try {
        if (!e.touches || e.touches.length !== 1) {
          lastTouchMoved = true;
          return;
        }
        lastTouchActive = true;
        lastTouchMoved = false;
        lastTouchStartAt = Date.now();
        lastTouchStartX = e.touches[0].clientX;
        lastTouchStartY = e.touches[0].clientY;
      } catch (err) {}
    },
    { capture: true, passive: true }
  );
  document.addEventListener(
    "touchmove",
    function (e) {
      try {
        if (!lastTouchActive || !e.touches || e.touches.length !== 1) return;
        var dx = e.touches[0].clientX - lastTouchStartX;
        var dy = e.touches[0].clientY - lastTouchStartY;
        if (Math.abs(dx) > 10 || Math.abs(dy) > 10) lastTouchMoved = true;
      } catch (err) {}
    },
    { capture: true, passive: true }
  );
  document.addEventListener(
    "touchend",
    function (e) {
      try {
        if (!lastTouchActive) return;
        lastTouchActive = false;
        lastTouchEndAt = Date.now();
        var dur = lastTouchEndAt - lastTouchStartAt;
        lastTouchTapAt = (!lastTouchMoved && dur <= 520) ? lastTouchEndAt : 0;
      } catch (err) {}
    },
    { capture: true, passive: true }
  );
  document.addEventListener(
    "touchcancel",
    function () {
      lastTouchActive = false;
      lastTouchTapAt = 0;
    },
    { capture: true, passive: true }
  );
  function mlIsCleanClick(e) {
    try {
      if (e && e.pointerType === "mouse") return true;
      // Tap untuk menghentikan momentum scroll tidak boleh ikut membuka deck.
      if (!(e && e.detail === 0) && Date.now() - lastScrollAt < 200) {
        return false;
      }
      // Click sintetis setelah sentuhan hanya boleh kalau sentuhan tadi tap
      // singkat tanpa geser. Drag/scroll/tekan lama tidak boleh membuka apa pun.
      if (Date.now() - lastTouchEndAt < 1200) {
        return !!lastTouchTapAt && (Date.now() - lastTouchTapAt < 1200);
      }
    } catch (err) {}
    return true;
  }

  // Blokir click "hantu" (tanpa didahului sentuhan/mouse) pada baris deck.
  document.addEventListener(
    "click",
    function (e) {
      try {
        var t = e.target;
        if (!t || !t.closest) return;
        if (!t.closest("tr.deck")) return;
        if (Date.now() < suppressClickUntil) {
          e.preventDefault();
          e.stopPropagation();
          try { e.stopImmediatePropagation(); } catch (err) {}
          return;
        }
        var real = (Date.now() - lastUserInputAt < 1500) || e.detail === 0;
        if (!real || !mlIsCleanClick(e)) {
          e.preventDefault();
          e.stopPropagation();
          try { e.stopImmediatePropagation(); } catch (err) {}
        }
      } catch (err) {}
    },
    true
  );

  function block(e) {
    try { e.preventDefault(); } catch (err) {}
  }

  function stop(e) {
    try { e.preventDefault(); e.stopPropagation(); } catch (err) {}
  }

  var mlSelectMode = false;
  var mlSelected = {};
  var mlSelBarActive = false;

  function deckNameOfRow(row) {
    try {
      var a = row.querySelector("a.deck");
      if (a) return (a.textContent || "").trim();
    } catch (err) {}
    return row.id || "Deck";
  }

  function syncSelectionUI() {
    try {
      var rows = document.querySelectorAll("tr.deck");
      for (var i = 0; i < rows.length; i++) {
        var tr = rows[i];
        if (mlSelected[tr.id]) tr.classList.add("ml-selected");
        else tr.classList.remove("ml-selected");
      }
      var count = Object.keys(mlSelected).length;
      var bar = document.getElementById("ml-select-bar");
      var fbar = document.getElementById("ml-floating-bar");
      if (!mlSelectMode || count === 0) {
        if (count === 0) mlSelectMode = false;
        if (bar) bar.remove();
        if (fbar) fbar.style.display = "";
        if (mlSelBarActive) {
          mlSelBarActive = false;
          try { if (window.pycmd) pycmd("ml_sel_mode:0"); } catch (err) {}
        }
        return;
      }
      if (fbar) fbar.style.display = "none";
      if (!bar) {
        bar = document.createElement("div");
        bar.id = "ml-select-bar";
        bar.innerHTML =
          '<span class="ml-sel-count"></span>' +
          '<button type="button" class="ml-sel-filtered">Filtered Deck</button>' +
          '<button type="button" class="ml-sel-cancel">Batal</button>';
        bar.querySelector(".ml-sel-filtered").addEventListener("click", function (e) {
          stop(e);
          var ids = Object.keys(mlSelected);
          mlSelected = {};
          mlSelectMode = false;
          syncSelectionUI();
          try {
            if (window.pycmd && ids.length) pycmd("ml_filtered:" + ids.join(","));
          } catch (err) {}
        });
        bar.querySelector(".ml-sel-cancel").addEventListener("click", function (e) {
          stop(e);
          mlSelected = {};
          mlSelectMode = false;
          syncSelectionUI();
        });
        document.body.appendChild(bar);
      }
      if (!mlSelBarActive) {
        mlSelBarActive = true;
        try { if (window.pycmd) pycmd("ml_sel_mode:1"); } catch (err) {}
      }
      var lbl = bar.querySelector(".ml-sel-count");
      if (lbl) lbl.textContent = count + " dipilih";
    } catch (err) {}
  }

  function toggleDeckSelection(row) {
    try {
      if (!row) return;
      if (mlSelected[row.id]) delete mlSelected[row.id];
      else mlSelected[row.id] = deckNameOfRow(row);
      syncSelectionUI();
    } catch (err) {}
  }

  function enterSelectMode(row) {
    mlSelectMode = true;
    mlSelected = {};
    if (row) mlSelected[row.id] = deckNameOfRow(row);
    syncSelectionUI();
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
    "click",
    function (e) {
      try {
        var a = e.target && e.target.closest ? e.target.closest("tr.deck a.deck") : null;
        if (!a) return;
        if (mlSelectMode || Date.now() < suppressClickUntil || !mlIsCleanClick(e)) {
          stop(e);
          try { e.stopImmediatePropagation(); } catch (err) {}
          return;
        }
        if (window.pycmd) pycmd("ml_pre_trans");
      } catch (err) {}
    },
    true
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

  // ================= Kompatibilitas Anki Leaderboard V2 =================
  var ML_LB_SHADOW_CSS = [
    ":host { display:block !important; width:100% !important; max-width:100% !important; box-sizing:border-box !important; }",
    ":host * { box-sizing:border-box !important; max-width:100% !important; font-family:-apple-system,BlinkMacSystemFont,'SF Pro Text','Helvetica Neue',system-ui,sans-serif !important; color:var(--ios-text,#ffffff) !important; }",
    ":host > div { display:flex !important; flex-wrap:wrap !important; align-items:center !important; justify-content:flex-start !important; gap:6px !important; margin:0 0 8px 0 !important; padding:0 !important; max-width:100% !important; min-width:0 !important; }",
    "table.lb_table { width:100% !important; max-width:100% !important; table-layout:fixed !important; margin:0 !important; transform:none !important; -webkit-transform:none !important; transform-origin:initial !important; display:table !important; border-collapse:collapse !important; border-spacing:0 !important; border:1px solid var(--ios-sep,rgba(84,84,88,.55)) !important; border-radius:12px !important; background:var(--ios-card,#1c1c1e) !important; box-shadow:none !important; overflow:hidden !important; color:var(--ios-text,#ffffff) !important; }",
    "table.lb_table th, table.lb_table td { white-space:normal !important; overflow-wrap:anywhere !important; word-break:break-word !important; padding:4px 1px !important; text-align:center !important; vertical-align:middle !important; font-size:9px !important; line-height:1.15 !important; border-bottom:0.5px solid rgba(128,128,128,.22) !important; background:transparent !important; color:var(--ios-text,#ffffff) !important; }",
    "table.lb_table th { font-size:7px !important; font-weight:700 !important; letter-spacing:-.2px !important; white-space:nowrap !important; color:var(--ios-muted,rgba(235,235,245,.65)) !important; background:var(--ios-card2,#2c2c2e) !important; padding:5px 1px !important; }",
    "table.lb_table tr { background:transparent; }",
    "table.lb_table tr:nth-child(even) { background:rgba(128,128,128,.08); }",
    "table.lb_table tr:last-child td { border-bottom:none !important; }",
    "table.lb_table img { width:12px !important; height:12px !important; max-width:12px !important; max-height:12px !important; vertical-align:middle !important; object-fit:cover !important; border-radius:50% !important; }",
    "table.lb_table td:nth-child(2) img { width:16px !important; height:16px !important; max-width:16px !important; max-height:16px !important; }",
    "table.lb_table td > div, table.lb_table td div[style*='display:flex'], table.lb_table td div[style*='display: flex'] { display:flex !important; align-items:center !important; justify-content:center !important; gap:1px !important; width:100% !important; min-width:0 !important; margin:0 !important; }",
    "table.lb_table td div { min-width:0 !important; margin:0 !important; }",
    "table.lb_table button { display:inline-flex !important; align-items:center !important; justify-content:center !important; gap:1px !important; padding:0 !important; margin:0 !important; background:transparent !important; border:none !important; color:var(--ios-text,#ffffff) !important; font-size:9px !important; font-weight:700 !important; white-space:normal !important; max-width:100% !important; }",
    "table.lb_table b { font-weight:700 !important; font-size:9px !important; }",
    "table.lb_table span { font-size:7.5px !important; }",
    "table.lb_table th:nth-child(1), table.lb_table td:nth-child(1) { width:10% !important; }",
    "table.lb_table th:nth-child(2), table.lb_table td:nth-child(2) { width:19% !important; }",
    "table.lb_table th:nth-child(3), table.lb_table td:nth-child(3) { width:14% !important; }",
    "table.lb_table th:nth-child(4), table.lb_table td:nth-child(4) { width:10% !important; }",
    "table.lb_table th:nth-child(5), table.lb_table td:nth-child(5) { width:9% !important; }",
    "table.lb_table th:nth-child(6), table.lb_table td:nth-child(6) { width:13% !important; }",
    "table.lb_table th:nth-child(7), table.lb_table td:nth-child(7) { width:12% !important; }",
    "table.lb_table th:nth-child(8), table.lb_table td:nth-child(8) { width:13% !important; }",
    "table.lb_table td:nth-child(8) img { width:10px !important; height:10px !important; max-width:10px !important; max-height:10px !important; }",
    "table.lb_table td:nth-child(8) span { font-size:7px !important; white-space:nowrap !important; }",
    "table.lb_table.ml-lb-league th:nth-child(3), table.lb_table.ml-lb-league td:nth-child(3) { width:12% !important; }",
    "table.lb_table.ml-lb-league th:nth-child(5), table.lb_table.ml-lb-league td:nth-child(5) { width:15% !important; }",
    "table.lb_table.ml-lb-league th:nth-child(6), table.lb_table.ml-lb-league td:nth-child(6) { width:11% !important; }",
    "table.lb_table.ml-lb-league th:nth-child(7), table.lb_table.ml-lb-league td:nth-child(7) { width:11% !important; }",
    "table.lb_table.ml-lb-league th:nth-child(8), table.lb_table.ml-lb-league td:nth-child(8) { width:11% !important; }",
    ".ml-lb-list { display:flex !important; flex-direction:column !important; width:100% !important; max-width:100% !important; border:1px solid var(--ios-sep,rgba(84,84,88,.55)) !important; border-radius:14px !important; overflow:hidden !important; background:var(--ios-card2,#ececf2) !important; margin:4px 0 8px 0 !important; }",
    ".ml-lb-card { display:flex !important; flex-direction:column !important; gap:5px !important; width:100% !important; padding:10px 12px !important; box-sizing:border-box !important; border-bottom:0.5px solid rgba(128,128,128,.22) !important; background:transparent !important; }",
    ".ml-lb-card:last-child { border-bottom:none !important; }",
    ".ml-lb-head { display:flex !important; flex-direction:column !important; gap:3px !important; width:100% !important; padding:8px 12px 7px 12px !important; box-sizing:border-box !important; background:rgba(128,128,128,.16) !important; border-bottom:0.5px solid rgba(128,128,128,.26) !important; color:var(--ios-muted,rgba(235,235,245,.62)) !important; font-size:10.5px !important; font-weight:700 !important; letter-spacing:.2px !important; }",
    ".ml-lb-head-row { display:flex !important; align-items:center !important; gap:8px !important; width:100% !important; min-width:0 !important; }",
    ".ml-lb-head-rank { flex:0 0 auto !important; min-width:52px !important; }",
    ".ml-lb-head-user { flex:1 1 auto !important; min-width:0 !important; }",
    ".ml-lb-head-rev { flex:0 0 auto !important; text-align:right !important; }",
    ".ml-lb-head-meta { display:flex !important; flex-wrap:wrap !important; gap:2px 0 !important; width:100% !important; font-weight:600 !important; }",
    ".ml-lb-head-meta span { white-space:nowrap !important; }",
    ".ml-lb-head-meta span + span::before { content:'·'; margin:0 6px; opacity:.55; }",
    ".ml-lb-card.ml-lb-self { box-shadow:inset 3px 0 0 var(--ios-blue,#0a84ff) !important; }",
    ".ml-lb-top { display:flex !important; align-items:center !important; flex-wrap:wrap !important; gap:6px 8px !important; width:100% !important; min-width:0 !important; }",
    ".ml-lb-card td { padding:0 !important; margin:0 !important; border:none !important; background:transparent !important; vertical-align:middle !important; line-height:1.25 !important; }",
    ".ml-lb-rank { flex:0 0 auto !important; display:inline-flex !important; align-items:center !important; gap:1px !important; white-space:nowrap !important; font-size:10.5px !important; font-weight:700 !important; color:var(--ios-muted) !important; min-width:0 !important; }",
    ".ml-lb-rank img { width:19px !important; height:19px !important; max-width:19px !important; object-fit:contain !important; vertical-align:middle !important; border-radius:0 !important; }",
    ".ml-lb-rank span { font-size:10.5px !important; white-space:nowrap !important; }",
    ".ml-lb-user { flex:1 1 auto !important; min-width:0 !important; overflow:visible !important; display:block !important; }",
    ".ml-lb-user button { display:flex !important; align-items:center !important; gap:6px !important; max-width:100% !important; min-width:0 !important; width:auto !important; padding:0 !important; margin:0 !important; background:transparent !important; border:none !important; box-shadow:none !important; color:var(--ios-text) !important; font-size:13.5px !important; font-weight:600 !important; line-height:1.2 !important; text-align:left !important; overflow:visible !important; white-space:normal !important; flex-wrap:wrap !important; }",
    ".ml-lb-user button img { width:24px !important; height:24px !important; flex:0 0 auto !important; border-radius:50% !important; object-fit:cover !important; }",
    ".ml-lb-user b { display:block !important; white-space:normal !important; overflow-wrap:anywhere !important; font-weight:600 !important; max-width:100% !important; }",
    ".ml-lb-user b br { display:none !important; }",
    ".ml-lb-mainstat { flex:0 1 auto !important; max-width:52% !important; text-align:right !important; white-space:normal !important; overflow:visible !important; font-size:12.5px !important; font-weight:600 !important; line-height:1.25 !important; overflow-wrap:anywhere !important; }",
    ".ml-lb-mainstat * { white-space:normal !important; overflow-wrap:anywhere !important; }",
    ".ml-lb-mainstat img { width:18px !important; height:18px !important; max-width:18px !important; vertical-align:middle !important; }",
    ".ml-lb-mainstat span { font-size:10px !important; font-weight:500 !important; opacity:.8; }",
    ".ml-lb-meta { display:flex !important; flex-wrap:wrap !important; align-items:center !important; gap:4px 9px !important; width:100% !important; padding-left:2px !important; }",
    ".ml-lb-meta td { display:inline-flex !important; align-items:center !important; gap:2px !important; white-space:normal !important; overflow-wrap:anywhere !important; font-size:10.5px !important; font-weight:500 !important; line-height:1.2 !important; color:var(--ios-muted) !important; max-width:100% !important; }",
    ".ml-lb-meta td * { font-size:10.5px !important; color:var(--ios-muted) !important; }",
    ".ml-lb-meta img { width:14px !important; height:14px !important; max-width:14px !important; object-fit:contain !important; vertical-align:middle !important; border-radius:0 !important; }",
    ".dropdown { display:inline-flex !important; position:relative !important; align-items:center !important; max-width:100% !important; }",
    ".dropdown-button { background:var(--ios-fill,rgba(118,118,128,.24)) !important; color:var(--ios-text,#ffffff) !important; border:none !important; border-radius:10px !important; height:auto !important; min-height:32px !important; max-width:100% !important; padding:7px 24px 7px 10px !important; font-size:12.5px !important; font-weight:600 !important; line-height:1.3 !important; cursor:pointer !important; white-space:normal !important; overflow-wrap:anywhere !important; text-align:left !important; }",
    ".dropdown-button::after { right:7px !important; width:10px !important; height:10px !important; }",
    ".dropdown-content { background:var(--ios-card,#1c1c1e) !important; border:1px solid var(--ios-sep,rgba(84,84,88,.55)) !important; border-radius:12px !important; padding:5px !important; min-width:120px !important; left:0 !important; box-shadow:0 12px 30px rgba(0,0,0,.4) !important; }",
    ".dropdown.ml-open .dropdown-content { display:block !important; }",
    ".dropdown-content a { display:block !important; color:var(--ios-text,#ffffff) !important; font-size:13px !important; font-weight:500 !important; padding:8px 10px !important; border-radius:8px !important; text-decoration:none !important; }",
    ".dropdown-content a:hover { background:var(--ios-blue,#0a84ff) !important; color:#ffffff !important; }",
    ".dropdown-title { color:var(--ios-muted,rgba(235,235,245,.6)) !important; font-size:11px !important; font-weight:700 !important; padding:3px 8px 5px !important; text-transform:uppercase !important; }",
    ".lb_box_text { display:inline-flex !important; flex-wrap:wrap !important; align-items:center !important; gap:3px 5px !important; background:transparent !important; color:var(--ios-muted,rgba(235,235,245,.6)) !important; box-shadow:none !important; border-radius:0 !important; padding:0 !important; margin:0 !important; font-size:12px !important; }",
    ".lb_box_text .lb_link, .lb_link { color:var(--ios-blue,#0a84ff) !important; font-size:12px !important; font-weight:600 !important; text-decoration:none !important; }",
    ".lb_button { background:var(--ios-fill,rgba(118,118,128,.24)) !important; color:var(--ios-text,#ffffff) !important; border:none !important; border-radius:10px !important; padding:6px 10px !important; font-size:12.5px !important; font-weight:600 !important; max-width:100% !important; white-space:normal !important; overflow-wrap:anywhere !important; }",
    "label { color:var(--ios-muted,rgba(235,235,245,.6)) !important; font-size:12px !important; }",
    "input[type=checkbox] { accent-color:var(--ios-blue,#0a84ff) !important; }",
    "svg { max-width:100% !important; }"
  ].join("\n");

  function fitLbTable(t, sr) {
    try {
      t.style.zoom = "";
      var avail = 0;
      try {
        if (sr && sr.host) {
          avail = sr.host.clientWidth || 0;
          var cs = getComputedStyle(sr.host);
          avail -= (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
        }
      } catch (e0) {}
      if (!avail && t.parentElement) avail = t.parentElement.clientWidth || 0;
      if (!avail) avail = window.innerWidth || 400;
      var w = t.scrollWidth || t.getBoundingClientRect().width;
      if (avail > 60 && w > avail + 1) {
        var z = Math.max(0.45, avail / w);
        t.style.zoom = String(z);
      }
    } catch (e) {}
  }

  function enhanceLeaderboard() {
    try {
      var host = document.getElementById("shige-lb-container");
      if (!host) return;
      var sr = host.shadowRoot;
      if (!sr) return;
      if (!sr.getElementById("ml-lb-shadow-style")) {
        var st = document.createElement("style");
        st.id = "ml-lb-shadow-style";
        st.textContent = ML_LB_SHADOW_CSS;
        sr.appendChild(st);
      }
      var tables = Array.prototype.slice.call(sr.querySelectorAll("table.lb_table"));
      for (var i = 0; i < tables.length; i++) {
        var t = tables[i];
        t.classList.add("ml-lb-compact");
        try {
          var ths = t.querySelectorAll("th");
          var isLeague = false;
          for (var h = 0; h < ths.length; h++) {
            var tx = (ths[h].textContent || "").trim().toLowerCase();
            if (tx === "xp" || tx.indexOf("days learned") >= 0) { isLeague = true; break; }
          }
          if (isLeague) t.classList.add("ml-lb-league");
          else t.classList.remove("ml-lb-league");
        } catch (e1) {}
        fitLbTable(t, sr);
      }
      if (!sr.__mlLbBound) {
        sr.__mlLbBound = true;
        sr.addEventListener("click", function (e) {
          try {
            var el = e.target;
            if (!el || !el.closest) return;
            var btn = el.closest(".dropdown-button");
            if (btn) {
              var dd = btn.closest(".dropdown");
              var wasOpen = dd && dd.classList.contains("ml-open");
              var all = sr.querySelectorAll(".dropdown.ml-open");
              for (var k = 0; k < all.length; k++) all[k].classList.remove("ml-open");
              if (dd && !wasOpen) dd.classList.add("ml-open");
              return;
            }
            if (el.closest(".dropdown-content a")) {
              var open = sr.querySelectorAll(".dropdown.ml-open");
              for (var j = 0; j < open.length; j++) open[j].classList.remove("ml-open");
              return;
            }
            var open2 = sr.querySelectorAll(".dropdown.ml-open");
            for (var m = 0; m < open2.length; m++) open2[m].classList.remove("ml-open");
          } catch (err) {}
        }, true);
      }
      if (!sr.__mlLbObs) {
        sr.__mlLbObs = new MutationObserver(function () {
          setTimeout(enhanceLeaderboard, 30);
        });
        try { sr.__mlLbObs.observe(sr, { childList: true, subtree: true }); } catch (err) {}
      }
    } catch (err) {}
  }

  // ================= Action sheet pengaturan deck =================
  function lockSheetScroll() {
    try {
      document.documentElement.style.overflow = "hidden";
      document.body.style.overflow = "hidden";
      document.documentElement.style.touchAction = "none";
      document.body.style.touchAction = "none";
      if (!window.__mlSheetScrollLock) {
        window.__mlSheetScrollLock = function (e) {
          try { e.preventDefault(); } catch (err) {}
        };
        document.addEventListener("touchmove", window.__mlSheetScrollLock, { passive: false, capture: true });
      }
    } catch (err) {}
  }

  function unlockSheetScroll() {
    try {
      document.documentElement.style.overflow = "";
      document.body.style.overflow = "";
      document.documentElement.style.touchAction = "";
      document.body.style.touchAction = "";
      if (window.__mlSheetScrollLock) {
        document.removeEventListener("touchmove", window.__mlSheetScrollLock, { capture: true });
        window.__mlSheetScrollLock = null;
      }
    } catch (err) {}
  }

  function closeDeckSheet() {
    try {
      var ov = document.getElementById("ml-sheet-overlay");
      if (ov) ov.remove();
    } catch (err) {}
    unlockSheetScroll();
  }

  function enableSheetDragSelect(sheet) {
    try {
      if (!sheet || sheet.__mlDragSel) return;
      sheet.__mlDragSel = true;
      var hot = null;
      var startBtn = null;
      var sx = 0, sy = 0, moved = false;
      function btnAt(x, y) {
        try {
          var el = document.elementFromPoint(x, y);
          if (!el || !el.closest) return null;
          var b = el.closest(".ml-sheet-btn");
          if (!b || !sheet.contains(b)) return null;
          return b;
        } catch (err) { return null; }
      }
      function setHot(b) {
        if (hot === b) return;
        if (hot) hot.classList.remove("ml-hot");
        hot = b;
        if (hot) hot.classList.add("ml-hot");
      }
      sheet.addEventListener("touchstart", function (e) {
        try {
          if (!e.touches || e.touches.length !== 1) return;
          var t = e.touches[0];
          sx = t.clientX;
          sy = t.clientY;
          moved = false;
          startBtn = btnAt(t.clientX, t.clientY);
          setHot(startBtn);
        } catch (err) {}
      }, { passive: true, capture: true });
      sheet.addEventListener("touchmove", function (e) {
        try {
          if (!startBtn || !e.touches || e.touches.length !== 1) return;
          var t = e.touches[0];
          if (Math.abs(t.clientX - sx) > 10 || Math.abs(t.clientY - sy) > 10) {
            moved = true;
          }
          // Hanya tombol yang sejak awal ditekan yang boleh tetap highlight.
          // Geser ke tombol lain = batal (bukan memilih lalu otomatis klik).
          if (moved || btnAt(t.clientX, t.clientY) !== startBtn) {
            setHot(null);
          } else {
            setHot(startBtn);
          }
          e.preventDefault();
        } catch (err) {}
      }, { passive: false, capture: true });
      sheet.addEventListener("touchend", function (e) {
        try {
          if (!startBtn) {
            setHot(null);
            return;
          }
          var b = startBtn;
          var t = e.changedTouches && e.changedTouches[0];
          var over = t ? btnAt(t.clientX, t.clientY) : null;
          var dx = t ? Math.abs(t.clientX - sx) : 99;
          var dy = t ? Math.abs(t.clientY - sy) : 99;
          var ok = !moved && dx <= 12 && dy <= 12 && over === b;
          startBtn = null;
          setHot(null);
          // Selalu cegah click native supaya tidak dobel; klik hanya sekali
          // untuk tap bersih pada tombol yang sama.
          e.preventDefault();
          if (ok) b.click();
        } catch (err) {}
      }, { passive: false, capture: true });
      sheet.addEventListener("touchcancel", function () {
        startBtn = null;
        moved = false;
        setHot(null);
      }, { passive: true, capture: true });
    } catch (err) {}
  }

  function openSimpleSheet(titleText, items) {
    try {
      closeDeckSheet();
      var ov = document.createElement("div");
      ov.id = "ml-sheet-overlay";
      var sheet = document.createElement("div");
      sheet.id = "ml-sheet";
      if (titleText) {
        var title = document.createElement("div");
        title.className = "ml-sheet-title";
        title.textContent = titleText;
        sheet.appendChild(title);
      }
      for (var i = 0; i < items.length; i++) {
        (function (item) {
          var b = document.createElement("button");
          b.type = "button";
          b.className = "ml-sheet-btn" + (item.danger ? " ml-danger" : "");
          b.textContent = item.label;
          b.addEventListener("click", function (e) {
            stop(e);
            closeDeckSheet();
            try { item.fn(); } catch (err) {}
          });
          sheet.appendChild(b);
        })(items[i]);
      }
      var cancelWrap = document.createElement("div");
      cancelWrap.style.padding = "6px 0 0 0";
      var cancel = document.createElement("button");
      cancel.type = "button";
      cancel.className = "ml-sheet-btn ml-sheet-cancel";
      cancel.textContent = "Batal";
      cancel.addEventListener("click", function (e) {
        stop(e);
        closeDeckSheet();
      });
      cancelWrap.appendChild(cancel);
      sheet.appendChild(cancelWrap);
      enableSheetDragSelect(sheet);
      ov.appendChild(sheet);
      ov.addEventListener("click", function (e) {
        if (e.target === ov) closeDeckSheet();
      });
      document.body.appendChild(ov);
      lockSheetScroll();
    } catch (err) {}
  }

  function openDeckSheet(row) {
    try {
      if (!row) return;
      closeDeckSheet();
      var id = row.id;
      var name = "";
      var isSubdeck = false;
      try {
        var a = row.querySelector("a.deck");
        if (a) name = (a.textContent || "").trim();
        isSubdeck = row.classList.contains("ml-subdeck") || (name && name.indexOf("::") >= 0) || (parseInt(row.getAttribute("data-depth") || "0", 10) || 0) > 0;
      } catch (err) {}
      var ov = document.createElement("div");
      ov.id = "ml-sheet-overlay";
      var sheet = document.createElement("div");
      sheet.id = "ml-sheet";
      var title = document.createElement("div");
      title.className = "ml-sheet-title";
      title.textContent = name || "Deck";
      sheet.appendChild(title);

      function addBtn(label, cls, fn) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "ml-sheet-btn" + (cls ? " " + cls : "");
        b.textContent = label;
        b.addEventListener("click", function (e) {
          stop(e);
          closeDeckSheet();
          try { fn(); } catch (err) {}
        });
        sheet.appendChild(b);
      }

      if (isSubdeck) {
        addBtn("Keluarkan Deck", "", function () {
          if (window.pycmd) pycmd("ml_dopt:extract:" + id);
        });
      } else {
        addBtn("Buka Deck", "", function () {
          suppressClickUntil = Date.now() + 300;
          if (window.pycmd) pycmd("open:" + id);
        });
      }
      try {
        var _mv = _mlDeckSiblingInfo(row);
        if (_mv.index > 0) {
          addBtn("Naikkan Deck", "", function () { _mlMoveDeck(row, -1); });
        }
        if (_mv.index >= 0 && _mv.index < _mv.siblings.length - 1) {
          addBtn("Turunkan Deck", "", function () { _mlMoveDeck(row, 1); });
        }
      } catch (err) {}
      addBtn("Pilih Deck", "", function () {
        enterSelectMode(row);
      });
      addBtn("Filtered Deck", "", function () {
        if (window.pycmd) pycmd("ml_filtered:" + id);
      });
      addBtn("Opsi Deck", "", function () {
        if (window.pycmd) pycmd("ml_dopt:options:" + id);
      });
      addBtn("Rename Deck", "", function () {
        if (window.pycmd) pycmd("ml_dopt:rename:" + id);
      });
      addBtn("Export Deck", "", function () {
        if (window.pycmd) pycmd("ml_dopt:export:" + id);
      });
      addBtn("Hapus Deck", "ml-danger", function () {
        if (window.pycmd) pycmd("ml_dopt:delete:" + id);
      });

      var cancelWrap = document.createElement("div");
      cancelWrap.style.padding = "6px 0 0 0";
      var cancel = document.createElement("button");
      cancel.type = "button";
      cancel.className = "ml-sheet-btn ml-sheet-cancel";
      cancel.textContent = "Batal";
      cancel.addEventListener("click", function (e) {
        stop(e);
        closeDeckSheet();
      });
      cancelWrap.appendChild(cancel);
      sheet.appendChild(cancelWrap);
      enableSheetDragSelect(sheet);

      ov.appendChild(sheet);
      ov.addEventListener("click", function (e) {
        if (e.target === ov) closeDeckSheet();
      });
      document.body.appendChild(ov);
      lockSheetScroll();
    } catch (err) {}
  }

  // Tap tombol gerigi = buka action sheet (kecuali sedang mode pilih)
  document.addEventListener(
    "click",
    function (e) {
      try {
        var et = e.target;
        if (et && et.closest && (et.closest("#ml-sheet-overlay") || et.closest("#ml-select-bar"))) return;
        if (Date.now() < suppressClickUntil) {
          stop(e);
          return;
        }
        var opts = e.target && e.target.closest ? e.target.closest("td.opts") : null;
        if (!opts) return;
        var row = opts.closest("tr.deck");
        if (!row) return;
        stop(e);
        openDeckSheet(row);
      } catch (err) {}
    },
    true
  );

  // Mode pilih deck: tap baris mana pun = pilih/batalkan pilih
  document.addEventListener(
    "click",
    function (e) {
      try {
        if (!mlSelectMode) return;
        var t = e.target;
        if (!t || !t.closest) return;
        if (t.closest("#ml-select-bar") || t.closest("#ml-sheet-overlay") || t.closest("td.opts")) return;
        var row = t.closest("tr.deck");
        if (!row) return;
        stop(e);
        try { e.stopImmediatePropagation(); } catch (err) {}
        toggleDeckSelection(row);
      } catch (err) {}
    },
    true
  );

  // Buka/tutup subdeck: animasi tinggi halus, teks tetap solid (tanpa fade bening).
  function _mlSetImp(el, prop, val) {
    try { el.style.setProperty(prop, val, "important"); } catch (err) {}
  }
  function _mlClrAnim(el) {
    try {
      var st = el._mlAnimState;
      if (st && st.timer) clearTimeout(st.timer);
      el._mlAnimState = null;
      ["max-height", "margin-bottom", "padding-top", "padding-bottom", "overflow", "box-shadow", "transition"].forEach(function (p) {
        try { el.style.removeProperty(p); } catch (err) {}
      });
    } catch (err) {}
  }
  function _mlRowMetrics(el) {
    var cs = getComputedStyle(el);
    var rect = el.getBoundingClientRect();
    return {
      height: rect.height,
      marginBottom: cs.marginBottom,
      paddingTop: cs.paddingTop,
      paddingBottom: cs.paddingBottom
    };
  }
  function _mlAnimateRow(el, expand, done) {
    try {
      var reversing = !!el._mlAnimState;
      var prevH = 0, prevMb = "", prevPt = "", prevPb = "";
      if (reversing) {
        try {
          var pcs = getComputedStyle(el);
          prevH = el.getBoundingClientRect().height;
          prevMb = pcs.marginBottom;
          prevPt = pcs.paddingTop;
          prevPb = pcs.paddingBottom;
        } catch (err) {}
      }
      _mlClrAnim(el);
      el.setAttribute("data-ml-hidden", "0");
      var m = _mlRowMetrics(el);
      if (!(m.height > 0)) {
        if (done) done();
        return;
      }
      var startH = expand ? 0 : m.height;
      var startMb = expand ? "0px" : m.marginBottom;
      var startPt = expand ? "0px" : m.paddingTop;
      var startPb = expand ? "0px" : m.paddingBottom;
      if (reversing && prevH > 0) {
        startH = prevH;
        startMb = prevMb;
        startPt = prevPt;
        startPb = prevPb;
      }
      _mlSetImp(el, "overflow", "hidden");
      _mlSetImp(el, "box-shadow", "none");
      _mlSetImp(el, "transition", "none");
      _mlSetImp(el, "max-height", startH + "px");
      _mlSetImp(el, "margin-bottom", startMb);
      _mlSetImp(el, "padding-top", startPt);
      _mlSetImp(el, "padding-bottom", startPb);
      void el.offsetHeight;
      _mlSetImp(el, "transition", "max-height .18s ease, margin-bottom .18s ease, padding-top .18s ease, padding-bottom .18s ease");
      if (expand) {
        _mlSetImp(el, "max-height", m.height + "px");
        _mlSetImp(el, "margin-bottom", m.marginBottom);
        _mlSetImp(el, "padding-top", m.paddingTop);
        _mlSetImp(el, "padding-bottom", m.paddingBottom);
      } else {
        _mlSetImp(el, "max-height", "0px");
        _mlSetImp(el, "margin-bottom", "0px");
        _mlSetImp(el, "padding-top", "0px");
        _mlSetImp(el, "padding-bottom", "0px");
      }
      var st = { timer: null };
      el._mlAnimState = st;
      st.timer = setTimeout(function () {
        try {
          if (el._mlAnimState !== st) return;
          _mlClrAnim(el);
          if (expand) el.setAttribute("data-ml-hidden", "0");
          else el.setAttribute("data-ml-hidden", "1");
          if (done) done();
        } catch (err) {}
      }, 200);
    } catch (err) {
      try { _mlClrAnim(el); } catch (e) {}
      if (done) done();
    }
  }
  document.addEventListener(
    "click",
    function (e) {
      try {
        if (Date.now() < suppressClickUntil) return;
        var a = e.target && e.target.closest ? e.target.closest("a.collapse") : null;
        if (!a) return;
        var tr = a.closest("tr.deck");
        if (!tr) return;
        stop(e);
        try { e.stopImmediatePropagation(); } catch (err) {}
        var did = parseInt(tr.id, 10);
        if (isNaN(did)) return;
        var rows = Array.prototype.slice.call(document.querySelectorAll("tr.deck"));
        var idx = rows.indexOf(tr);
        if (idx < 0) return;
        function depthOf(r) {
          return parseInt(r.getAttribute("data-ml-depth") || r.getAttribute("data-depth") || "0", 10) || 0;
        }
        var targetDepth = depthOf(tr);
        var desc = [];
        for (var i = idx + 1; i < rows.length; i++) {
          var d = depthOf(rows[i]);
          if (d <= targetDepth) break;
          desc.push(rows[i]);
        }
        if (!desc.length) return;
        var willCollapse = tr.getAttribute("data-ml-collapsed") !== "1";
        tr.setAttribute("data-ml-collapsed", willCollapse ? "1" : "0");
        var colIcon = tr.querySelector("a.collapse");
        if (colIcon) setCollapseArrow(colIcon, willCollapse);
        var reduce = false;
        try { reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (err) {}
        function colStateOf(r) {
          if (r === tr) return false;
          return r.getAttribute("data-ml-collapsed") === "1";
        }
        function visibleAfter(r, ri) {
          var dd = depthOf(r);
          var need = dd - 1;
          for (var j = ri - 1; j >= idx && need >= targetDepth; j--) {
            var dj = depthOf(rows[j]);
            if (dj === need) {
              if (colStateOf(rows[j])) return false;
              need--;
            }
          }
          return true;
        }
        var toCollapse = [];
        var toExpand = [];
        for (var k = 0; k < desc.length; k++) {
          var r = desc[k];
          var vis = visibleAfter(r, idx + 1 + k);
          var wasHidden = r.getAttribute("data-ml-hidden") === "1";
          if (willCollapse) {
            if (vis && !wasHidden) toCollapse.push(r);
            else {
              _mlClrAnim(r);
              r.setAttribute("data-ml-hidden", "1");
            }
          } else {
            if (vis) {
              if (wasHidden || r._mlAnimState) toExpand.push(r);
              else r.setAttribute("data-ml-hidden", "0");
            } else {
              _mlClrAnim(r);
              r.setAttribute("data-ml-hidden", "1");
            }
          }
        }
        if (reduce) {
          toCollapse.forEach(function (r) { _mlClrAnim(r); r.setAttribute("data-ml-hidden", "1"); });
          toExpand.forEach(function (r) { _mlClrAnim(r); r.setAttribute("data-ml-hidden", "0"); });
        } else {
          toCollapse.forEach(function (r) { _mlAnimateRow(r, false); });
          toExpand.forEach(function (r) {
            _mlAnimateRow(r, true, function () {
              try {
                var m = r.querySelector(".ml-deck-meta");
                if (m) fitDeckMeta(m);
              } catch (err) {}
            });
          });
        }
        try { if (window.pycmd) pycmd("ml_collapse:" + did + ":" + (willCollapse ? "1" : "0")); } catch (err) {}
      } catch (err) {}
    },
    true
  );

  // Mode klasik: tap di mana saja pada kartu deck = buka deck
  document.addEventListener(
    "click",
    function (e) {
      try {
        if (ML_UI_STYLE !== "classic") return;
        if (!mlIsCleanClick(e)) {
          stop(e);
          try { e.stopImmediatePropagation(); } catch (err) {}
          return;
        }
        if (Date.now() < suppressClickUntil) {
          stop(e);
          try { e.stopImmediatePropagation(); } catch (err) {}
          return;
        }
        if (mlSelectMode) return;
        var t = e.target;
        if (!t || !t.closest) return;
        if (t.closest("td.opts") || t.closest("a.collapse") || t.closest("#ml-sheet-overlay")) return;
        var row = t.closest("tr.deck");
        if (!row) return;
        if (t.closest("a.deck")) return;
        stop(e);
        try { if (window.pycmd) pycmd("open:" + row.id); } catch (err) {}
      } catch (err) {}
    },
    true
  );

  // Mode iOS: tap di area kartu mana pun (meta, total, new, review) = buka deck.
  // Sebelumnya hanya teks nama deck yang bisa ditekan.
  document.addEventListener(
    "click",
    function (e) {
      try {
        if (ML_UI_STYLE !== "ios") return;
        if (!mlIsCleanClick(e)) {
          stop(e);
          try { e.stopImmediatePropagation(); } catch (err) {}
          return;
        }
        if (Date.now() < suppressClickUntil) {
          stop(e);
          try { e.stopImmediatePropagation(); } catch (err) {}
          return;
        }
        if (mlSelectMode) return;
        var t = e.target;
        if (!t || !t.closest) return;
        if (t.closest("#ml-sheet-overlay") || t.closest("#ml-select-bar")) return;
        if (t.closest("a.deck") || t.closest("a.collapse") || t.closest("td.opts")) return;
        var row = t.closest("tr.deck");
        if (!row) return;
        stop(e);
        try { e.stopImmediatePropagation(); } catch (err) {}
        try { if (window.pycmd) pycmd("ml_pre_trans"); } catch (err) {}
        try { if (window.pycmd) pycmd("open:" + row.id); } catch (err) {}
      } catch (err) {}
    },
    true
  );

  // Tekan lama baris deck = buka action sheet (Opsi Deck, Rename, Export, dll)
  var lpTimer = null, lpRow = null, lpX = 0, lpY = 0, lpFired = false, lpStartT = 0, lpStartY = 0;
  function cancelLp() {
    if (lpTimer) { clearTimeout(lpTimer); lpTimer = null; }
  }
  document.addEventListener(
    "touchstart",
    function (e) {
      try {
        if (mlSelectMode) return;
        if (!e.touches || e.touches.length !== 1) return;
        var row = e.target && e.target.closest ? e.target.closest("tr.deck") : null;
        if (!row) return;
        if (e.target.closest("a.collapse") || e.target.closest("td.opts")) return;
        lpRow = row;
        lpX = e.touches[0].clientX;
        lpY = e.touches[0].clientY;
        lpStartT = Date.now();
        try { lpStartY = window.scrollY || 0; } catch (err) { lpStartY = 0; }
        lpFired = false;
        cancelLp();
        lpTimer = setTimeout(function () {
          lpTimer = null;
          if (!lpRow) return;
          try {
            if (document.visibilityState === "hidden") return;
            if (!document.body || !document.body.contains(lpRow)) return;
            if (Date.now() - lpStartT > 900) return;
            if (Math.abs((window.scrollY || 0) - lpStartY) > 4) return;
          } catch (err) {}
          lpFired = true;
          suppressClickUntil = Date.now() + 400;
          lpRow.classList.add("ml-touch");
          openDeckSheet(lpRow);
        }, 550);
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
        if (Math.abs(dx) > 10 || Math.abs(dy) > 10) {
          cancelLp();
          if (lpRow) lpRow.classList.remove("ml-touch");
          lpRow = null;
        }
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
        stop(e);
        suppressClickUntil = Date.now() + 400;
        if (lpRow) lpRow.classList.remove("ml-touch");
      }
      lpRow = null;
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
  function mlCancelTouchState() {
    try {
      cancelLp();
      lpFired = false;
      if (lpRow) lpRow.classList.remove("ml-touch");
      lpRow = null;
      lastUserInputAt = 0;
    } catch (err) {}
  }
  try {
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) mlCancelTouchState();
      else lastUserInputAt = 0;
    });
    window.addEventListener("blur", mlCancelTouchState);
    window.addEventListener("pagehide", mlCancelTouchState);
    window.addEventListener("scroll", function () {
      if (lpTimer) {
        cancelLp();
        if (lpRow) lpRow.classList.remove("ml-touch");
        lpRow = null;
      }
    }, { passive: true, capture: true });
  } catch (err) {}

  // Highlight solid saat baris deck disentuh (tanpa transparan / tanpa geser teks).
  function markTouch(e) {
    try {
      var row = e.target && e.target.closest ? e.target.closest("tr.deck") : null;
      if (row) row.classList.add("ml-touch");
    } catch (err) {}
  }
  function clearTouch(e) {
    try {
      var row = e.target && e.target.closest ? e.target.closest("tr.deck") : null;
      if (!row) return;
      setTimeout(function () { row.classList.remove("ml-touch"); }, 160);
    } catch (err) {}
  }
  document.addEventListener("touchstart", markTouch, { passive: true, capture: true });
  document.addEventListener("touchend", clearTouch, { passive: true, capture: true });
  document.addEventListener("touchcancel", clearTouch, { passive: true, capture: true });

  // Urutan deck manual (naik/turun) - disimpan di config add-on.
  function _mlDeckDepth(row) {
    return parseInt(row.getAttribute("data-ml-depth") || row.getAttribute("data-depth") || "0", 10) || 0;
  }
  function _mlDeckParentId(row, rows) {
    try {
      var idx = rows.indexOf(row);
      if (idx <= 0) return "";
      var d = _mlDeckDepth(row);
      for (var i = idx - 1; i >= 0; i--) {
        var dd = _mlDeckDepth(rows[i]);
        if (dd < d) return dd === d - 1 ? rows[i].id : "";
      }
    } catch (err) {}
    return "";
  }
  function _mlDeckOrderMap() {
    var m = window.__ML_DECK_ORDER;
    if (!m || typeof m !== "object" || Object.prototype.toString.call(m) === "[object Array]") {
      m = {};
      window.__ML_DECK_ORDER = m;
    }
    return m;
  }
  function _mlOrderListFor(parentKey, siblingIds) {
    var map = _mlDeckOrderMap();
    var saved = map[parentKey];
    if (!Array.isArray(saved)) saved = [];
    var res = [];
    for (var i = 0; i < saved.length; i++) {
      var id = String(saved[i]);
      if (siblingIds.indexOf(id) >= 0 && res.indexOf(id) < 0) res.push(id);
    }
    for (var j = 0; j < siblingIds.length; j++) {
      if (res.indexOf(siblingIds[j]) < 0) res.push(siblingIds[j]);
    }
    return res;
  }
  function _mlSortLevel(rows, parentId, parentDepth) {
    try {
      var childDepth = parentDepth + 1;
      var children = [];
      for (var i = 0; i < rows.length; i++) {
        if (_mlDeckDepth(rows[i]) === childDepth && _mlDeckParentId(rows[i], rows) === parentId) children.push(i);
      }
      if (!children.length) return;
      var blocks = [];
      for (var c = 0; c < children.length; c++) {
        var start = children[c];
        var block = [];
        for (var j = start; j < rows.length; j++) {
          if (j > start && _mlDeckDepth(rows[j]) <= childDepth) break;
          block.push(rows[j]);
        }
        blocks.push({ id: rows[start].id, rows: block });
      }
      if (blocks.length > 1) {
        var ids = blocks.map(function (b) { return b.id; });
        var order = _mlOrderListFor(parentId || "root", ids);
        blocks.sort(function (a, b) { return order.indexOf(a.id) - order.indexOf(b.id); });
        var changed = false;
        for (var ci = 0; ci < blocks.length; ci++) {
          if (blocks[ci].id !== ids[ci]) { changed = true; break; }
        }
        if (changed) {
          var parentNode = blocks[0].rows[0].parentNode;
          if (parentNode) {
            var marker = document.createComment("ml-order");
            parentNode.insertBefore(marker, blocks[0].rows[0]);
            for (var bi = 0; bi < blocks.length; bi++) {
              for (var ri = 0; ri < blocks[bi].rows.length; ri++) {
                parentNode.insertBefore(blocks[bi].rows[ri], marker);
              }
            }
            parentNode.removeChild(marker);
          }
        }
      }
      for (var k = 0; k < blocks.length; k++) {
        _mlSortLevel(blocks[k].rows, blocks[k].id, childDepth);
      }
    } catch (err) {}
  }
  function groupClassicRows() {
    try {
      if (ML_UI_STYLE !== "classic") return;
      var rows = Array.prototype.slice.call(document.querySelectorAll("tr.deck"));
      if (!rows.length) return;
      var srcTable = rows[0].closest("table");
      var list = document.getElementById("ml-classic-list");
      if (!list) {
        list = document.createElement("div");
        list.id = "ml-classic-list";
        if (srcTable && srcTable.parentNode) srcTable.parentNode.insertBefore(list, srcTable);
        else document.body.appendChild(list);
      }
      var moved = false;
      for (var i = 0; i < rows.length; i++) {
        if (rows[i].parentNode !== list) {
          list.appendChild(rows[i]);
          moved = true;
        }
      }
      if (srcTable) srcTable.classList.add("ml-source-table");
      if (moved) {
        // keep scroll position stable after moving rows out of the table
        try {
          var y = window.scrollY;
          if (y) window.scrollTo(0, y);
        } catch (err) {}
      }
    } catch (err) {}
  }
  function applyDeckOrder() {
    try {
      var allRows = Array.prototype.slice.call(document.querySelectorAll("tr.deck"));
      if (!allRows.length) return;
      if (ML_UI_STYLE === "ios") {
        var list = document.getElementById("ml-deck-list");
        var groups = list ? Array.prototype.slice.call(list.children).filter(function (el) { return el.classList && el.classList.contains("ml-deck-group"); }) : [];
        if (groups.length) {
          if (groups.length > 1) {
            var ids = groups.map(function (g) { var r = g.querySelector("tr.deck"); return r ? r.id : ""; });
            var order = _mlOrderListFor("root", ids);
            var sorted = groups.slice().sort(function (a, b) {
              var ra = a.querySelector("tr.deck"), rb = b.querySelector("tr.deck");
              return order.indexOf(ra ? ra.id : "") - order.indexOf(rb ? rb.id : "");
            });
            var gChanged = false;
            for (var gc = 0; gc < sorted.length; gc++) {
              if (sorted[gc] !== groups[gc]) { gChanged = true; break; }
            }
            if (gChanged) {
              for (var gi = 0; gi < sorted.length; gi++) list.appendChild(sorted[gi]);
            }
          }
          for (var g = 0; g < groups.length; g++) {
            var grp = groups[g];
            var rows = Array.prototype.slice.call(grp.querySelectorAll("tr.deck"));
            if (rows.length > 1) _mlSortLevel(rows, rows[0].id, 0);
          }
          return;
        }
      }
      _mlSortLevel(allRows, "", -1);
    } catch (err) {}
  }
  function _mlDeckSiblingInfo(row) {
    try {
      var allRows = Array.prototype.slice.call(document.querySelectorAll("tr.deck"));
      var depth = _mlDeckDepth(row);
      var parentId = _mlDeckParentId(row, allRows);
      var sibs = [];
      for (var i = 0; i < allRows.length; i++) {
        if (_mlDeckDepth(allRows[i]) === depth && _mlDeckParentId(allRows[i], allRows) === parentId) sibs.push(allRows[i]);
      }
      return { siblings: sibs, index: sibs.indexOf(row), parentId: parentId };
    } catch (err) {
      return { siblings: [], index: -1, parentId: "" };
    }
  }
  function _mlMoveDeck(row, dir) {
    try {
      if (!row) return;
      var info = _mlDeckSiblingInfo(row);
      var sibs = info.siblings;
      var idx = info.index;
      var target = idx + dir;
      if (idx < 0 || target < 0 || target >= sibs.length) return;
      var key = info.parentId || "root";
      var ids = sibs.map(function (r) { return r.id; });
      var list = _mlOrderListFor(key, ids);
      var a = row.id, b = sibs[target].id;
      var ia = list.indexOf(a), ib = list.indexOf(b);
      if (ia < 0 || ib < 0) return;
      list[ia] = b;
      list[ib] = a;
      var map = _mlDeckOrderMap();
      map[key] = list;
      window.__ML_DECK_ORDER = map;
      applyDeckOrder();
      try { if (window.pycmd) pycmd("ml_deck_order:" + encodeURIComponent(JSON.stringify(map))); } catch (err) {}
    } catch (err) {}
  }

  // Kedalaman subdeck
  function markDepths() {
    try {
      var rows = document.querySelectorAll("tr.deck");
      for (var i = 0; i < rows.length; i++) {
        var tr = rows[i];
        var td = tr.querySelector("td.decktd");
        if (!td) continue;
        if (!tr.__mlDepthLocked) {
          var html = td.innerHTML || "";
          var pre = html.split("<a")[0];
          var n = (pre.match(/&nbsp;|\u00a0/g) || []).length;
          var depth = parseInt(tr.getAttribute("data-ml-depth") || "", 10);
          if (isNaN(depth)) depth = Math.round(n / 6);
          tr.setAttribute("data-depth", String(depth));
          tr.style.setProperty("--ml-depth", String(depth));
          if (depth > 0) tr.classList.add("ml-subdeck");
          else tr.classList.remove("ml-subdeck");
          // buang spasi &nbsp; indentasi bawaan Anki, indentasi diatur CSS
          var node = td.firstChild;
          while (node) {
            var next = node.nextSibling;
            if (node.nodeType === 3) {
              var txt = (node.nodeValue || "").replace(/[\s\u00a0]+/g, "");
              if (!txt) {
                td.removeChild(node);
                node = next;
                continue;
              }
              node.nodeValue = (node.nodeValue || "").replace(/^[\s\u00a0]+/, "");
              break;
            }
            if (node.nodeType === 1) {
              if (node.classList && node.classList.contains("collapse")) {
                node = next;
                continue;
              }
              break;
            }
            node = next;
          }
          tr.__mlDepthLocked = true;
        }
      }
    } catch (err) {}
  }

  function syncClassicDeckIcons() {
    if (ML_UI_STYLE !== "classic") return;
    try {
      var rows = document.querySelectorAll("tr.deck");
      for (var i = 0; i < rows.length; i++) {
        var tr = rows[i];
        var a = tr.querySelector("a.collapse");
        if (!a) continue;
        var cs = tr.getAttribute("data-ml-collapsed");
        if (cs === "1") setCollapseArrow(a, true);
        else if (cs === "0") setCollapseArrow(a, false);
        else {
          var t = (a.textContent || "").trim();
          if (t === "+") setCollapseArrow(a, true);
          else if (t === "−" || t === "-") setCollapseArrow(a, false);
        }
      }
    } catch (err) {}
  }

  function setCollapseArrow(a, collapsed) {
    try {
      if (!a) return;
      var key = collapsed ? "1" : "0";
      if (a.getAttribute("data-ml-arrow") === key && a.querySelector("svg")) return;
      var path = collapsed ? "M9 4l8 8-8 8" : "M4 8l8 8 8-8";
      a.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + path + '"/></svg>';
      a.setAttribute("data-ml-arrow", key);
    } catch (err) {}
  }

  function fitDeckMeta(meta) {
    try {
      if (!meta || !meta.clientWidth) return;
      // CSS memakai font-size !important, jadi inline style harus !important
      // juga supaya meta bisa mengecil di layar 320px.
      meta.style.removeProperty("font-size");
      var fs = 12;
      var guard = 0;
      while (meta.scrollWidth > meta.clientWidth + 1 && fs > 9 && guard < 14) {
        fs -= 0.5;
        try { meta.style.setProperty("font-size", fs + "px", "important"); } catch (err) { meta.style.fontSize = fs + "px"; }
        guard++;
      }
    } catch (err) {}
  }

  function decorateDeckRow(tr) {
    try {
      var td = tr.querySelector("td.decktd");
      if (!td) return;
      function cnt(sel) {
        var el = tr.querySelector(sel);
        if (!el) return 0;
        var m = (el.textContent || "").match(/\d+/);
        return m ? parseInt(m[0], 10) : 0;
      }
      var n = cnt(".new-count");
      var l = cnt(".learn-count");
      var r = cnt(".review-count");
      var total = n + l + r;
      var meta = td.querySelector(".ml-deck-meta");
      if (!meta) {
        meta = document.createElement("div");
        meta.className = "ml-deck-meta";
        td.appendChild(meta);
      }
      var html =
        '<span class="ml-total">' + total + " Total</span>" +
        '<span class="ml-sep">|</span>' +
        '<span class="ml-new">' + n + " New</span>" +
        '<span class="ml-dot">·</span>' +
        '<span class="ml-learn">' + l + " Learning</span>" +
        '<span class="ml-dot">·</span>' +
        '<span class="ml-review">' + r + " To Review</span>";
      if (meta.__mlHtml !== html) {
        meta.innerHTML = html;
        meta.__mlHtml = html;
      }
      fitDeckMeta(meta);
      var col = td.querySelector("a.collapse");
      if (col) {
        var cstate = tr.getAttribute("data-ml-collapsed");
        if (cstate === "1") setCollapseArrow(col, true);
        else if (cstate === "0") setCollapseArrow(col, false);
        else {
          var t = (col.textContent || "").trim();
          if (t === "+") setCollapseArrow(col, true);
          else if (t === "−" || t === "-" || t === "–") setCollapseArrow(col, false);
        }
      }
    } catch (err) {}
  }

  function groupDecks() {
    try {
      if (ML_UI_STYLE === "classic") {
        syncClassicDeckIcons();
        return;
      }
      var grouped = document.getElementById("ml-deck-list");
      var all = [];
      var rows = document.querySelectorAll("tr.deck");
      for (var i = 0; i < rows.length; i++) all.push(rows[i]);
      if (!all.length) return;
      if (grouped) {
        var outside = 0;
        for (var j = 0; j < all.length; j++) {
          if (!grouped.contains(all[j])) outside++;
        }
        if (outside === 0) {
          for (var k = 0; k < all.length; k++) decorateDeckRow(all[k]);
          return;
        }
      }
      var first = null;
      for (var m = 0; m < all.length; m++) {
        if (!grouped || !grouped.contains(all[m])) { first = all[m]; break; }
      }
      var srcTable = first ? first.closest("table") : null;
      if (grouped) grouped.remove();
      var list = document.createElement("div");
      list.id = "ml-deck-list";
      list.className = "ml-deck-list";
      var group = null;
      for (var q = 0; q < all.length; q++) {
        var tr = all[q];
        decorateDeckRow(tr);
        var depth = parseInt(tr.getAttribute("data-depth") || "0", 10) || 0;
        if (depth === 0 || !group) {
          group = document.createElement("div");
          group.className = "ml-deck-group";
          list.appendChild(group);
        }
        group.appendChild(tr);
      }
      if (srcTable && srcTable.parentNode) {
        srcTable.parentNode.insertBefore(list, srcTable.nextSibling);
        srcTable.classList.add("ml-source-table");
        srcTable.style.display = "none";
      } else {
        document.body.appendChild(list);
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

  // Anki mengganti isi #middle saat Show Answer ditekan; pasang observer
  // supaya filter 2-tombol (Again/Good) tetap jalan setelah tombol jawaban
  // dibuat ulang.
  function bindBottomAnswerObserver() {
    try {
      var mid = document.getElementById("middle");
      if (!mid || mid.__mlAnsObs) return;
      mid.__mlAnsObs = true;
      var obs = new MutationObserver(function () {
        filterAnswerButtons();
        fixShowAnswerCounts();
      });
      obs.observe(mid, { childList: true, subtree: true });
    } catch (err) {}
  }

  // Swipe tepi kiri/kanan = kembali ke daftar deck
  function installSwipeBack() {
    try {
      if (!document.getElementById("qa") && !document.getElementById("study")) return;
      if (window.__mlSwipeBackInstalled) return;
      window.__mlSwipeBackInstalled = true;
      var isOverview = !!document.getElementById("study") && !document.getElementById("qa");
      var tracking = false, sx = 0, sy = 0, lx = 0, ly = 0, st = 0, edge = "";
      function goBack() {
        try { if (window.pycmd) pycmd("ml_back"); } catch (err) {}
      }
      function check() {
        var dx = lx - sx, dy = ly - sy;
        if (Date.now() - st > 1500) return false;
        if (Math.abs(dy) > 55) return false;
        if (Math.abs(dx) < Math.abs(dy) * 1.4) return false;
        if (isOverview && dx < -60) { goBack(); return true; }
        if (edge === "left" && dx > 60) { goBack(); return true; }
        if (edge === "right" && dx < -60) { goBack(); return true; }
        return false;
      }
      document.addEventListener(
        "touchstart",
        function (e) {
          if (!e.touches || e.touches.length !== 1) return;
          var t = e.touches[0];
          var tg = e.target;
          if (tg && tg.closest && tg.closest("input,textarea,select,button,a,[contenteditable='true'],#ml-dict-popup")) {
            tracking = false;
            return;
          }
          var w = window.innerWidth || 400;
          var edgeW = 30;
          if (t.clientX <= edgeW) edge = "left";
          else if (t.clientX >= w - edgeW) edge = "right";
          else if (isOverview) edge = "overview";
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
          check();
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

  // Tombol menu atas (File/Edit/View/Tools/Help) di TopToolbar custom
  function setupMenuBar() {
    try {
      if (window.__ML_IS_TOPBAR !== true) return;
      var bar = document.getElementById("ml-menu-bar");
      if (!bar || bar.__mlBound) return;
      bar.__mlBound = true;
      if (window.__ML_HAS_LB === true && !bar.querySelector(".ml-menu-lb")) {
        var lbLeft = bar.querySelector(".ml-menu-left");
        if (lbLeft) {
          var lbBtn = document.createElement("button");
          lbBtn.type = "button";
          lbBtn.className = "ml-menu-btn ml-menu-lb";
          lbBtn.setAttribute("data-ml-menu", "Leaderboard");
          lbBtn.setAttribute("aria-label", "Leaderboard");
          lbBtn.title = "Leaderboard";
          lbBtn.textContent = "🏆";
          lbLeft.appendChild(lbBtn);
        }
      }
      var btns = bar.querySelectorAll(".ml-menu-btn");
      for (var i = 0; i < btns.length; i++) {
        (function (b) {
          b.addEventListener("click", function (e) {
            try {
              e.preventDefault();
              e.stopPropagation();
              var name = b.getAttribute("data-ml-menu") || "";
              if (window.pycmd && name) pycmd("ml_menu:" + name);
            } catch (err) {}
          });
        })(btns[i]);
      }
      var discordBtn = bar.querySelector("#ml-discord-link");
      if (discordBtn && !discordBtn.__mlBound) {
        discordBtn.__mlBound = true;
        discordBtn.addEventListener("click", function (e) {
          try {
            e.preventDefault();
            e.stopPropagation();
            if (window.pycmd) pycmd("ml_discord");
          } catch (err) {}
        });
      }
    } catch (err) {}
  }

  function setupIOSToolbarNav() {
    try {
      if (window.__ML_IS_TOPBAR !== true) return;
      var tb = document.querySelector(".header .toolbar");
      if (!tb || tb.__mlNavReady) return;
      var decks = tb.querySelector("#decks");
      if (!decks) return;
      tb.__mlNavReady = true;
      var stats = tb.querySelector("#stats");
      var browse = tb.querySelector("#browse");
      var add = tb.querySelector("#add");
      var sync = tb.querySelector("#sync");
      var icons = {
        stats: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19V5"/><path d="M4 19h16"/><rect x="7" y="11" width="3" height="5" rx="1" fill="currentColor" stroke="none"/><rect x="12" y="7" width="3" height="9" rx="1" fill="currentColor" stroke="none"/><rect x="17" y="9" width="3" height="7" rx="1" fill="currentColor" stroke="none"/></svg>',
        browse: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg>',
        mode: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h14"/><path d="M15 5l3 3-3 3"/><path d="M20 16H6"/><path d="M9 13l-3 3 3 3"/></svg>',
        chevUp: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 15l6-6 6 6"/></svg>',
        chevDown: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>',
        sync: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M20 12a8 8 0 0 1-14.3 4.9"/><path d="M4 12a8 8 0 0 1 14.3-4.9"/><path d="M18.5 3.5v4h-4"/><path d="M5.5 20.5v-4h4"/></svg>'
      };
      function iconify(el, key, label) {
        if (!el) return;
        el.classList.add("ml-nav-btn");
        el.setAttribute("aria-label", label);
        el.innerHTML = icons[key] || "";
        if (key === "sync") {
          var sp = document.createElement("img");
          sp.id = "sync-spinner";
          sp.src = "/_anki/imgs/refresh.svg";
          el.appendChild(sp);
        }
      }
      iconify(stats, "stats", "Stats");
      iconify(browse, "browse", "Browse");
      if (sync) iconify(sync, "sync", "Sync");
      if (add && add.parentNode) add.parentNode.removeChild(add);
      var modeBtn = document.createElement("a");
      modeBtn.className = "hitem ml-nav-btn ml-mode-nav";
      modeBtn.id = "ml-mode-btn";
      modeBtn.setAttribute("href", "#");
      modeBtn.setAttribute("role", "button");
      modeBtn.setAttribute("aria-label", "Ganti mode tampilan");
      modeBtn.title = "Ganti mode tampilan";
      modeBtn.innerHTML = icons.mode || "";
      modeBtn.addEventListener("click", function (e) {
        stop(e);
        try { if (window.pycmd) pycmd("ml_toggle_style"); } catch (err) {}
      });
      decks.classList.add("ml-nav-title");
      var left = document.createElement("div");
      left.className = "ml-toolbar-left";
      var right = document.createElement("div");
      right.className = "ml-toolbar-right";
      if (stats) left.appendChild(stats);
      if (browse) left.appendChild(browse);
      if (modeBtn) right.appendChild(modeBtn);
      if (sync) right.appendChild(sync);
      var topToggle = document.createElement("a");
      topToggle.className = "hitem ml-nav-btn ml-topbar-toggle";
      topToggle.id = "ml-topbar-toggle";
      topToggle.setAttribute("href", "#");
      topToggle.setAttribute("role", "button");
      topToggle.setAttribute("aria-label", "Sembunyikan bagian atas");
      topToggle.title = "Sembunyikan bagian atas";
      function applyTopbarCollapsed(collapsed) {
        try { document.documentElement.classList.toggle("ml-topbar-collapsed", !!collapsed); } catch (err) {}
        topToggle.innerHTML = collapsed ? (icons.chevDown || "") : (icons.chevUp || "");
        topToggle.title = collapsed ? "Tampilkan bagian atas" : "Sembunyikan bagian atas";
        topToggle.setAttribute("aria-label", topToggle.title);
        try { if (window.pycmd) pycmd("ml_topbar_fit"); } catch (err) {}
      }
      topToggle.addEventListener("click", function (e) {
        stop(e);
        var next = !document.documentElement.classList.contains("ml-topbar-collapsed");
        try { localStorage.setItem("ml_topbar_collapsed", next ? "1" : "0"); } catch (err) {}
        try { if (window.pycmd) pycmd("ml_topbar_collapsed:" + (next ? "1" : "0")); } catch (err) {}
        applyTopbarCollapsed(next);
      });
      right.appendChild(topToggle);
      while (tb.firstChild) tb.removeChild(tb.firstChild);
      tb.appendChild(left);
      tb.appendChild(decks);
      tb.appendChild(right);
      var savedCollapsed = false;
      try { savedCollapsed = window.__ML_TOPBAR_COLLAPSED === true; } catch (err) {}
      try {
        if (!savedCollapsed && localStorage.getItem("ml_topbar_collapsed") === "1" && window.__ML_TOPBAR_COLLAPSED !== false) {
          savedCollapsed = true;
        }
      } catch (err) {}
      applyTopbarCollapsed(savedCollapsed);
      setTimeout(function () { try { if (window.pycmd) pycmd("ml_topbar_fit"); } catch (err) {} }, 120);
    } catch (err) {}
  }

  function createIOSPillBar(id, extraItems, baseItems) {
    var nav = document.createElement("div");
    nav.id = id;
    nav.className = "ml-ios-pillbar";
    var items = (baseItems && baseItems.length) ? baseItems.slice() : [
      ["Decks", "decks"],
      ["Add", "add"],
      ["Edit", "edit"],
      ["Browse", "browse"]
    ];
    if (extraItems && extraItems.length) {
      items = items.concat(extraItems);
    }
    for (var i = 0; i < items.length; i++) {
      (function (label, action) {
        var b = document.createElement("button");
        b.type = "button";
        b.textContent = label;
        b.setAttribute("data-nav", action);
        b.addEventListener("click", function (e) {
          stop(e);
          try { if (window.pycmd) pycmd("ml_nav:" + action); } catch (err) {}
        });
        nav.appendChild(b);
      })(items[i][0], items[i][1]);
    }
    return nav;
  }

  var _mlDictSeq = 0;

  function mlDictHide() {
    try {
      var p = document.getElementById("ml-dict-popup");
      if (p) p.classList.remove("ml-open");
    } catch (err) {}
  }

  function mlDictEnsurePopup() {
    var pop = document.getElementById("ml-dict-popup");
    if (pop) return pop;
    pop = document.createElement("div");
    pop.id = "ml-dict-popup";
    pop.innerHTML =
      '<div class="ml-dict-sheet">' +
      '<div class="ml-dict-headbar">' +
      '<div class="ml-dict-head-main">' +
      '<div class="ml-dict-head-title">' +
      '<svg class="ml-dict-head-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"></path><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"></path></svg>' +
      '<span class="ml-dict-dict-name">Kamus</span>' +
      '</div>' +
      '<div class="ml-dict-head-meta"></div>' +
      '</div>' +
      '<div class="ml-dict-head-actions">' +
      '<button type="button" class="ml-dict-close" aria-label="Tutup">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M18 6L6 18M6 6l12 12"></path></svg>' +
      '</button>' +
      '</div>' +
      '</div>' +
      '<div class="ml-dict-body"></div>' +
      '</div>';
    try { document.body.appendChild(pop); } catch (err) { return pop; }
    var stopEv = function (e) {
      try { e.stopPropagation(); } catch (err) {}
    };
    var evs = ["pointerdown", "pointerup", "pointermove", "touchstart", "touchend", "click"];
    for (var i = 0; i < evs.length; i++) {
      pop.addEventListener(evs[i], stopEv, false);
    }
    var closeBtn = pop.querySelector(".ml-dict-close");
    if (closeBtn) {
      closeBtn.addEventListener("click", function (e) {
        try { e.preventDefault(); e.stopPropagation(); } catch (err) {}
        mlDictHide();
      });
    }
    var body = pop.querySelector(".ml-dict-body");
    if (body) {
      body.addEventListener("click", function (e) {
        try {
          var t = e.target;
          if (!t || !t.closest) return;
          var kb = t.closest(".ml-dict-kanji");
          if (kb) {
            e.preventDefault();
            e.stopPropagation();
            var ch = kb.getAttribute("data-k");
            if (ch) mlDictOpenKanji(ch);
            return;
          }
          var bk = t.closest(".ml-dict-back");
          if (bk) {
            e.preventDefault();
            e.stopPropagation();
            mlDictBack();
            return;
          }
        } catch (err) {}
      });
    }
    return pop;
  }

  function mlDictOpenKanji(ch) {
    if (!ch) return;
    var rid = "k" + (++_mlDictSeq) + "_" + Date.now();
    window.__mlDictLastRid = rid;
    window.__mlDictSuppressClick = Date.now();
    window.__mlDictTapAt = (window.performance && performance.now) ? performance.now() : Date.now();
    try { if (window.pycmd) pycmd("ml_dict_kanji:" + JSON.stringify({ rid: rid, char: ch })); } catch (err) {}
  }

  function mlDictBack() {
    try {
      var prev = window.__mlDictLastTermHtml;
      if (!prev) return;
      var pop = document.getElementById("ml-dict-popup");
      if (!pop) return;
      var body = pop.querySelector(".ml-dict-body");
      var name = pop.querySelector(".ml-dict-dict-name");
      var meta = pop.querySelector(".ml-dict-head-meta");
      if (body) {
        body.innerHTML = prev;
        body.scrollTop = 0;
      }
      if (name) name.textContent = window.__mlDictLastTermTitle || "Kamus";
      if (meta) meta.textContent = window.__mlDictLastTermMeta || "";
    } catch (err) {}
  }

  function mlDictSelectionAt(x, y) {
    try {
      var s = window.getSelection && window.getSelection();
      if (!s || s.isCollapsed || !s.rangeCount) return "";
      var snap = s.anchorNode;
      var el = snap && snap.nodeType === 1 ? snap : (snap && snap.parentElement);
      if (!el || !el.closest || !el.closest("#qa")) return "";
      var rng = s.getRangeAt(0);
      var rects = rng.getClientRects ? rng.getClientRects() : [];
      var inside = false;
      for (var i = 0; i < rects.length; i++) {
        var r = rects[i];
        if (x >= r.left - 8 && x <= r.right + 8 && y >= r.top - 8 && y <= r.bottom + 8) {
          inside = true;
          break;
        }
      }
      if (!inside) return "";
      var t = String(s.toString() || "").trim();
      if (t && t.length <= 48) return t;
    } catch (err) {}
    return "";
  }

  function mlDictCaretAt(x, y) {
    var node = null;
    var offset = 0;
    try {
      if (document.caretRangeFromPoint) {
        var r = document.caretRangeFromPoint(x, y);
        if (r) { node = r.startContainer; offset = r.startOffset; }
      } else if (document.caretPositionFromPoint) {
        var p = document.caretPositionFromPoint(x, y);
        if (p) { node = p.offsetNode; offset = p.offset; }
      }
    } catch (err) { return null; }
    if (!node) return null;
    if (node.nodeType !== 3 && node.nodeType === 1) {
      try {
        if (node.firstChild && node.firstChild.nodeType === 3) {
          node = node.firstChild;
          offset = 0;
        }
      } catch (err) {}
    }
    if (!node || node.nodeType !== 3) return null;
    var par = node.parentElement;
    if (!par || !par.closest || !par.closest("#qa")) return null;
    try {
      if (par.closest("button, a, input, textarea, select, label, audio, video, .replay-button, #ml-dict-popup")) return null;
    } catch (err) {}
    var full = node.nodeValue || "";
    if (!full) return null;
    var off = Math.max(0, Math.min(full.length, offset || 0));
    var start = Math.max(0, off - 18);
    var end = Math.min(full.length, off + 18);
    var snippet = full.slice(start, end);
    if (!snippet) return null;
    if (!/[A-Za-z0-9\u00C0-\u024F\u3040-\u30ff\u3400-\u9fff]/.test(snippet)) return null;
    return { text: snippet, pos: off - start };
  }

  function mlDictHandleTap(x, y) {
    var info = mlDictCaretAt(x, y);
    if (!info) return false;
    var sel = mlDictSelectionAt(x, y);
    var rid = "d" + (++_mlDictSeq) + "_" + Date.now();
    window.__mlDictLastRid = rid;
    window.__mlDictLastTermHtml = null;
    window.__mlDictLastTermQuery = "";
    window.__mlDictLastTermTitle = "";
    window.__mlDictLastTermMeta = "";
    window.__mlDictTapAt = (window.performance && performance.now) ? performance.now() : Date.now();
    window.__mlDictSuppressClick = Date.now();
    try {
      if (window.pycmd) {
        pycmd("ml_dict_lookup:" + JSON.stringify({ rid: rid, text: info.text, pos: info.pos, sel: sel }));
      }
    } catch (err) {}
    return true;
  }

  function watchDictQa() {
    try {
      if (window.__ML_DICT_ENABLED === false) return;
      var qa = document.getElementById("qa");
      if (!qa || qa === window.__mlDictQaEl) return;
      window.__mlDictQaEl = qa;
      if (window.__mlDictQaObs) {
        try { window.__mlDictQaObs.disconnect(); } catch (err) {}
      }
      window.__mlDictQaObs = new MutationObserver(function (muts) {
        for (var i = 0; i < muts.length; i++) {
          var m = muts[i];
          if (m.type === "childList" && m.target === qa) {
            mlDictHide();
            break;
          }
        }
      });
      window.__mlDictQaObs.observe(qa, { childList: true });
    } catch (err) {}
  }

  function setupDictLookup() {
    try {
      if (window.__ML_IS_TOPBAR === true) return;
      if (window.__ML_DICT_ENABLED === false) return;
      watchDictQa();
      if (window.__mlDictInit) return;
      window.__mlDictInit = true;

      window.__mlDictReceive = function (data) {
        try {
          if (!data || !data.html || data.kind === "none" || !data.kind) return;
          if (window.__mlDictLastRid && data.rid && data.rid !== window.__mlDictLastRid) return;
          var pop = mlDictEnsurePopup();
          if (!pop) return;
          var body = pop.querySelector(".ml-dict-body");
          var nameEl = pop.querySelector(".ml-dict-dict-name");
          var metaEl = pop.querySelector(".ml-dict-head-meta");
          if (!body) return;
          var elapsed = 0;
          try {
            var nowT = (window.performance && performance.now) ? performance.now() : Date.now();
            elapsed = Math.max(0, Math.round(nowT - (window.__mlDictTapAt || nowT)));
          } catch (err) { elapsed = 0; }
          var dictTitle = data.title || "Kamus";
          var count = data.count || 1;
          var metaText = "";
          if (data.kind === "terms") {
            metaText = count + " ENTRI · " + elapsed + "MS";
            window.__mlDictLastTermHtml = data.html;
            window.__mlDictLastTermQuery = data.query || "";
            window.__mlDictLastTermTitle = dictTitle;
            window.__mlDictLastTermMeta = metaText;
            body.innerHTML = data.html;
            if (nameEl) nameEl.textContent = dictTitle;
            if (metaEl) metaEl.textContent = metaText;
          } else if (data.kind === "kanji") {
            metaText = count + " KANJI · " + elapsed + "MS";
            var prev = window.__mlDictLastTermHtml;
            body.innerHTML = (prev ? '<button type="button" class="ml-dict-back">← Kembali</button>' : "") + data.html;
            if (nameEl) nameEl.textContent = dictTitle;
            if (metaEl) metaEl.textContent = metaText;
          } else {
            return;
          }
          body.scrollTop = 0;
          pop.classList.add("ml-open");
        } catch (err) {}
      };

      var tapStart = null;

      document.addEventListener("pointerdown", function (e) {
        try {
          if (e.isPrimary === false) return;
          if (e.pointerType === "mouse" && e.button !== 0) return;
          window.__mlDictSuppressClick = 0;
          var pop = document.getElementById("ml-dict-popup");
          if (pop && pop.classList.contains("ml-open")) {
            if (pop.contains(e.target)) { tapStart = null; return; }
            mlDictHide();
          }
          if (!e.target || !e.target.closest || !e.target.closest("#qa")) {
            tapStart = null;
            return;
          }
          if (e.target.closest("button, a, input, textarea, select, label, audio, video, .replay-button, #ml-dict-popup")) {
            tapStart = null;
            return;
          }
          tapStart = {
            x: e.clientX,
            y: e.clientY,
            t: Date.now(),
            id: e.pointerId,
            target: e.target
          };
        } catch (err) { tapStart = null; }
      }, true);

      document.addEventListener("pointerup", function (e) {
        try {
          if (!tapStart) return;
          var st = tapStart;
          if (e.pointerId !== undefined && st.id !== undefined && e.pointerId !== st.id) return;
          tapStart = null;
          if (Math.abs(e.clientX - st.x) > 12 || Math.abs(e.clientY - st.y) > 12) return;
          if (Date.now() - st.t > 650) return;
          if (!st.target || !st.target.closest || !st.target.closest("#qa")) return;
          var handled = mlDictHandleTap(e.clientX, e.clientY);
          if (handled) {
            try { e.preventDefault(); e.stopPropagation(); } catch (err) {}
          }
        } catch (err) {}
      }, true);

      document.addEventListener("pointercancel", function () { tapStart = null; }, true);

      document.addEventListener("click", function (e) {
        try {
          if (!window.__mlDictSuppressClick) return;
          if (Date.now() - window.__mlDictSuppressClick > 500) {
            window.__mlDictSuppressClick = 0;
            return;
          }
          if (e.target && e.target.closest && e.target.closest("#ml-dict-popup")) return;
          e.preventDefault();
          e.stopPropagation();
          window.__mlDictSuppressClick = 0;
        } catch (err) {}
      }, true);
    } catch (err) {}
  }

  function setupOverviewNav() {
    try {
      if (window.__ML_IS_TOPBAR === true) return;
      if (document.getElementById("qa")) return;
      if (document.querySelector("tr.deck")) return;
      if (!document.getElementById("study")) return;
      if (document.getElementById("ml-overview-nav")) return;
      var center = document.querySelector("body > center");
      if (!center) return;
      var nav = createIOSPillBar("ml-overview-nav", [["Stats", "stats"]]);
      center.insertBefore(nav, center.firstChild);
    } catch (err) {}
  }

  function syncReviewTopbarStuck() {
    try {
      var wrap = document.getElementById("ml-review-topbar-wrap");
      if (!wrap) return;
      var y = window.scrollY || window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;
      wrap.classList.toggle("ml-stuck", y > 2);
    } catch (err) {}
  }

  function setupReviewTopbar() {
    try {
      if (window.__ML_IS_TOPBAR === true) return;
      var qa = document.getElementById("qa");
      if (!qa) return;
      if (document.getElementById("ml-review-topbar")) return;
      var wrap = document.createElement("div");
      wrap.id = "ml-review-topbar-wrap";
      var bar = createIOSPillBar(
        "ml-review-topbar",
        [],
        [["Decks", "decks"], ["Edit", "edit"], ["Browse", "browse"], ["Sync", "sync"]]
      );
      wrap.appendChild(bar);
      if (qa.parentNode) qa.parentNode.insertBefore(wrap, qa);
      else document.body.insertBefore(wrap, document.body.firstChild);
      if (!window.__mlRevTopScroll) {
        window.__mlRevTopScroll = function () { syncReviewTopbarStuck(); };
        try { window.addEventListener("scroll", window.__mlRevTopScroll, { passive: true }); } catch (err) {}
        try { document.addEventListener("scroll", window.__mlRevTopScroll, { passive: true, capture: true }); } catch (err) {}
      }
      syncReviewTopbarStuck();
      setTimeout(syncReviewTopbarStuck, 60);
      setTimeout(syncReviewTopbarStuck, 250);
    } catch (err) {}
  }

  function setupFloatingBar() {
    try {
      if (window.__ML_IS_TOPBAR === true) return;
      if (document.getElementById("qa")) return;
      if (document.getElementById("ml-floating-bar")) return;
      if (document.getElementById("ml-select-bar")) return;
      var isDeck = !!(document.querySelector("tr.deck") || document.getElementById("ml-deck-list"));
      var isOverview = !!document.getElementById("study");
      // Overview dibiarkan bersih tanpa floating bar Add/Export & Wallpaper.
      if (isOverview) {
        var oldBar = document.getElementById("ml-floating-bar");
        if (oldBar && oldBar.parentNode) oldBar.parentNode.removeChild(oldBar);
        return;
      }
      if (!isDeck) return;
      var bar = document.createElement("div");
      bar.id = "ml-floating-bar";
      var addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "ml-float-pill ml-float-add";
      var plus = document.createElement("span");
      plus.className = "ml-float-plus";
      plus.textContent = "＋";
      addBtn.appendChild(plus);
      addBtn.appendChild(document.createTextNode("Add/Export"));
      addBtn.addEventListener("click", function (e) {
        stop(e);
        try { if (window.pycmd) pycmd("ml_addsheet"); } catch (err) {}
      });
      var wpBtn = document.createElement("button");
      wpBtn.type = "button";
      wpBtn.className = "ml-float-pill ml-float-wallpaper";
      wpBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:20px;height:20px;display:block;flex:0 0 auto;"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8.5" cy="9.5" r="1.5" fill="currentColor" stroke="none"/><path d="M21 15l-5-5L5 20"/></svg><span>Wallpaper</span>';
      wpBtn.addEventListener("click", function (e) {
        stop(e);
        try { if (window.pycmd) pycmd("ml_wallpaper_settings"); } catch (err) {}
      });
      bar.appendChild(addBtn);
      bar.appendChild(wpBtn);
      document.body.appendChild(bar);
    } catch (err) {}
  }

  function setupBottomBar() {
    try {
      if (window.__ML_IS_TOPBAR === true) return;
      if (document.querySelector("tr.deck") || document.querySelector(".toolbar") || document.getElementById("qa") || document.getElementById("study")) return;
      var header = document.getElementById("header");
      var outer = document.getElementById("outer");
      if (!outer || !header) return;
      if (document.getElementById("ml-bottom-pills")) return;
      var td = header.querySelector("td") || header;
      var orig = td.querySelectorAll("button");
      if (!orig.length) return;
      for (var i = 0; i < orig.length; i++) orig[i].classList.add("ml-orig-btn");
      var wrap = document.createElement("div");
      wrap.id = "ml-bottom-pills";
      var addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "ml-bottom-pill";
      addBtn.innerHTML = '<span class="ml-pill-icon">＋</span>Add/Export';
      addBtn.addEventListener("click", function (e) {
        stop(e);
        try { if (window.pycmd) pycmd("ml_addsheet"); } catch (err) {}
      });
      var wpBtn = document.createElement("button");
      wpBtn.type = "button";
      wpBtn.className = "ml-bottom-pill ml-wallpaper-pill";
      wpBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:20px;height:20px;display:block;flex:0 0 auto;"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8.5" cy="9.5" r="1.5" fill="currentColor" stroke="none"/><path d="M21 15l-5-5L5 20"/></svg><span>Wallpaper</span>';
      wpBtn.addEventListener("click", function (e) {
        stop(e);
        try { if (window.pycmd) pycmd("ml_wallpaper_settings"); } catch (err) {}
      });
      wrap.appendChild(addBtn);
      wrap.appendChild(wpBtn);
      td.appendChild(wrap);
      try {
        if (window.__ML_PY_VERSION && window.pycmd) {
          setTimeout(function () { try { pycmd("ml_bottom_fit"); } catch (err) {} }, 80);
          setTimeout(function () { try { pycmd("ml_bottom_fit"); } catch (err) {} }, 350);
        }
      } catch (err) {}
    } catch (err) {}
  }

  function setupClassicACToggle() {
    try {
      if (window.__ML_IS_TOPBAR !== true) return;
      var header = document.querySelector(".header");
      if (!header || !header.querySelector(".toolbar") || document.getElementById("ml-ac-bar")) return;
      var bar = document.createElement("div");
      bar.id = "ml-ac-bar";
      bar.className = "ml-ac-bar";
      bar.innerHTML =
        '<button type="button" id="ml-mode-btn" class="ml-mode-btn" aria-label="Ganti mode tampilan">⇄ iOS Style</button>' +
        '<span class="ml-ac-item"><span class="ml-ac-text">AnkiConnect</span>' +
        '<label class="ml-switch"><input type="checkbox" id="ml-ac-checkbox">' +
        '<span class="ml-slider"></span></label></span>';
      header.insertBefore(bar, header.firstChild);
      var mbtn = bar.querySelector("#ml-mode-btn");
      if (mbtn) {
        mbtn.addEventListener("click", function (e) {
          stop(e);
          try { if (window.pycmd) pycmd("ml_toggle_style"); } catch (err) {}
        });
      }
      var cb = bar.querySelector("#ml-ac-checkbox");
      if (cb) {
        cb.checked = !!window.__ML_AC_ENABLED;
        cb.addEventListener("change", function () {
          try {
            if (window.pycmd) pycmd("ml_ac:" + (cb.checked ? "1" : "0"));
          } catch (err) {}
        });
      }
    } catch (err) {}
  }

  // Toggle AnkiConnect di bar paling atas
  function setupACToggle() {
    try {
      if (window.__ML_IS_TOPBAR !== true) return;
      setupMenuBar();
      setupIOSToolbarNav();
      var header = document.querySelector(".header");
      if (!header || !header.querySelector(".toolbar") || document.getElementById("ml-ac-bar")) return;
      var bar = document.createElement("div");
      bar.id = "ml-ac-bar";
      bar.className = "ml-ac-bar";
      bar.innerHTML =
        (window.__ML_BG_SUPPORTED === true
          ? '<span class="ml-ac-item"><span class="ml-ac-text">Background</span>' +
            '<label class="ml-switch"><input type="checkbox" id="ml-bg-checkbox">' +
            '<span class="ml-slider"></span></label></span>'
          : "") +
        '<span class="ml-ac-item"><button type="button" id="ml-theme-btn" class="ml-theme-btn">Tema: ' +
        ((window.__ML_THEME_MODE === "dark") ? "Gelap" : (window.__ML_THEME_MODE === "light") ? "Terang" : "Sistem") +
        '</button></span>' +
        '<span class="ml-ac-item"><span class="ml-ac-text">Wallpaper</span>' +
        '<label class="ml-switch"><input type="checkbox" id="ml-wp-checkbox">' +
        '<span class="ml-slider"></span></label></span>' +
        '<span class="ml-ac-item"><span class="ml-ac-text">AnkiConnect</span>' +
        '<label class="ml-switch"><input type="checkbox" id="ml-ac-checkbox">' +
        '<span class="ml-slider"></span></label></span>';
      header.insertBefore(bar, header.firstChild);
      var tbtn = bar.querySelector("#ml-theme-btn");
      if (tbtn) {
        tbtn.addEventListener("click", function (e) {
          try {
            e.preventDefault();
            e.stopPropagation();
            if (window.pycmd) pycmd("ml_theme_menu");
          } catch (err) {}
        });
      }
      var cb = bar.querySelector("#ml-ac-checkbox");
      cb.checked = !!window.__ML_AC_ENABLED;
      cb.addEventListener("change", function () {
        try {
          if (window.pycmd) pycmd("ml_ac:" + (cb.checked ? "1" : "0"));
        } catch (err) {}
      });
      var bg = bar.querySelector("#ml-bg-checkbox");
      if (bg) {
        bg.checked = !!window.__ML_BG_ENABLED;
        bg.addEventListener("change", function () {
          try {
            if (window.pycmd) pycmd("ml_bg:" + (bg.checked ? "1" : "0"));
          } catch (err) {}
        });
      }
      var wp = bar.querySelector("#ml-wp-checkbox");
      if (wp) {
        wp.checked = window.__ML_WP_ENABLED !== false;
        wp.addEventListener("change", function () {
          try {
            if (window.pycmd) pycmd("ml_wp:" + (wp.checked ? "1" : "0"));
          } catch (err) {}
        });
      }
    } catch (err) {}
  }

  function disableDeckDrag() {
    try {
      if (window.jQuery) {
        var rows = document.querySelectorAll("tr.deck");
        for (var i = 0; i < rows.length; i++) {
          if (!rows[i].__mlDragOff) {
            try {
              window.jQuery(rows[i]).draggable("destroy");
              window.jQuery(rows[i]).droppable("destroy");
            } catch (err) {}
            rows[i].__mlDragOff = true;
          }
        }
        var tops = document.querySelectorAll("tr.top-level-drag-row");
        for (var j = 0; j < tops.length; j++) {
          if (!tops[j].__mlDragOff) {
            try { window.jQuery(tops[j]).droppable("destroy"); } catch (err) {}
            tops[j].__mlDragOff = true;
          }
        }
      }
    } catch (err) {}
    try {
      if (!window.__mlDragStyleInit) {
        window.__mlDragStyleInit = true;
        document.documentElement.style.overflowX = "clip";
        document.body.style.overflowX = "clip";
        try {
          document.documentElement.style.removeProperty("scroll-behavior");
          document.body.style.removeProperty("scroll-behavior");
          document.documentElement.style.removeProperty("-webkit-overflow-scrolling");
          document.body.style.removeProperty("-webkit-overflow-scrolling");
        } catch (err) {}
      }
    } catch (err) {}
  }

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

  window.__mlOpenAddSheet = function () {
    try {
      openSimpleSheet("", [
        { label: "Tambah Kartu", fn: function () { try { if (window.pycmd) pycmd("ml_add_card"); } catch (err) {} } },
        { label: "Create Deck", fn: function () { try { if (window.pycmd) pycmd("create"); } catch (err) {} } },
        { label: "Filtered Deck", fn: function () { try { if (window.pycmd) pycmd("ml_filtered_new"); } catch (err) {} } },
        { label: "Import File", fn: function () { try { if (window.pycmd) pycmd("import"); } catch (err) {} } },
        { label: "Export", fn: function () { try { if (window.pycmd) pycmd("ml_export"); } catch (err) {} } },
        { label: "Get Decks", fn: function () { try { if (window.pycmd) pycmd("shared"); } catch (err) {} } }
      ]);
    } catch (err) {}
  };

  function checkPyVersion() {
    try {
      if (window.__ML_IS_TOPBAR === true) return;
      if (document.getElementById("qa") || document.getElementById("study") || document.getElementById("outer")) return;
      if (!document.getElementById("ml-deck-list")) return;
      if (String(window.__ML_PY_VERSION || "") === ML_JS_VERSION) return;
      if (document.getElementById("ml-restart-notice")) return;
      var ov = document.createElement("div");
      ov.id = "ml-restart-notice";
      ov.style.cssText = "position:fixed;inset:0;z-index:100000;background:rgba(0,0,0,.62);display:flex;align-items:center;justify-content:center;padding:24px;box-sizing:border-box;font-family:-apple-system,BlinkMacSystemFont,'SF Pro Text','Helvetica Neue',sans-serif;";
      var card = document.createElement("div");
      card.style.cssText = "width:100%;max-width:340px;background:var(--ios-card,#1c1c1e);color:var(--ios-text,#ffffff);border-radius:18px;padding:20px 18px 16px;box-shadow:0 18px 50px rgba(0,0,0,.5);border:1px solid var(--ios-sep,rgba(84,84,88,.55));text-align:center;";
      var title = document.createElement("div");
      title.textContent = "Restart Kioku diperlukan";
      title.style.cssText = "font-size:17px;font-weight:700;margin-bottom:8px;";
      var body = document.createElement("div");
      body.textContent = "Versi baru sudah terpasang, tapi Kioku masih menjalankan kode lama. Buka app switcher (swipe up dari bawah lalu tahan), swipe kartu Kioku ke atas sampai hilang, lalu buka Kioku lagi. Menekan Home saja tidak cukup.";
      body.style.cssText = "font-size:14px;line-height:1.45;opacity:.86;";
      var btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "Mengerti";
      btn.style.cssText = "display:block;width:100%;margin-top:16px;padding:12px;border:none;border-radius:12px;background:var(--ios-blue,#0a84ff);color:#ffffff;font-size:16px;font-weight:700;";
      btn.addEventListener("click", function (e) { stop(e); try { ov.remove(); } catch (err) {} });
      card.appendChild(title);
      card.appendChild(body);
      card.appendChild(btn);
      ov.appendChild(card);
      document.body.appendChild(ov);
    } catch (err) {}
  }

  function syncDeckTopPad() {
    try {
      if (window.__ML_IS_TOPBAR === true) return;
      if (!document.querySelector("tr.deck")) return;
      var cs = getComputedStyle(document.documentElement);
      var v = parseInt(cs.getPropertyValue("--ml-top-h") || "0", 10);
      if (v > 0) {
        var cur = parseInt(cs.getPropertyValue("--ml-deck-top") || "0", 10);
        if (cur !== v) document.documentElement.style.setProperty("--ml-deck-top", v + "px");
      }
    } catch (err) {}
  }

  function runAll() {
    try {
      if (window.pycmd && !window.__mlPageReadySent) {
        window.__mlPageReadySent = true;
        pycmd("ml_page_ready");
      }
    } catch (err) {}
    try {
      if (window.pycmd && window.__ML_IS_TOPBAR !== true && !window.__mlPaintedScheduled) {
        window.__mlPaintedScheduled = true;
        var sendPainted = function () {
          if (window.__mlPaintedSent) return;
          window.__mlPaintedSent = true;
          try { pycmd("ml_page_painted"); } catch (err) {}
        };
        var schedulePainted = function () {
          try {
            requestAnimationFrame(function () {
              requestAnimationFrame(function () {
                setTimeout(sendPainted, 80);
              });
            });
          } catch (err) { setTimeout(sendPainted, 120); }
        };
        if (document.readyState === "complete") schedulePainted();
        else window.addEventListener("load", schedulePainted, { once: true });
        setTimeout(sendPainted, 900);
      }
    } catch (err) {}
    markDepths();
    if (ML_UI_STYLE === "classic") groupClassicRows();
    applyDeckOrder();
    syncDeckTopPad();
    try {
      if (!window.__mlDeckTopObs && document.documentElement) {
        window.__mlDeckTopObs = new MutationObserver(function () { syncDeckTopPad(); });
        window.__mlDeckTopObs.observe(document.documentElement, { attributes: true, attributeFilter: ["style"] });
      }
    } catch (err) {}
    if (ML_UI_STYLE === "classic") {
      syncClassicDeckIcons();
    } else {
      groupDecks();
    }
    enhanceLeaderboard();
    checkPyVersion();
    disableDeckDrag();
    fixShowAnswerCounts();
    filterAnswerButtons();
    bindBottomAnswerObserver();
    setupACToggle();
    setupBottomBar();
    setupFloatingBar();
    setupOverviewNav();
    setupReviewTopbar();
    setupDictLookup();
    watchDictQa();
    installSwipeBack();
    lockBars();
    syncSelectionUI();
    try {
      if (!window.__mlLbTimer && (document.querySelector("tr.deck") || document.getElementById("ml-deck-list") || document.querySelector("center"))) {
        window.__mlLbTimer = setInterval(function () {
          if (document.getElementById("shige-lb-container")) enhanceLeaderboard();
        }, 1500);
      }
    } catch (err) {}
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
    window.addEventListener("resize", function () {
      try {
        var metas = document.querySelectorAll(".ml-deck-meta");
        for (var i = 0; i < metas.length; i++) fitDeckMeta(metas[i]);
      } catch (err) {}
    });
  } catch (err) {}

  try {
    function refitAllDeckMetas() {
      try {
        var metas = document.querySelectorAll(".ml-deck-meta");
        for (var i = 0; i < metas.length; i++) fitDeckMeta(metas[i]);
      } catch (err) {}
    }
    if (!window.__mlDeckMetaResizeObs && window.ResizeObserver) {
      window.__mlDeckMetaResizeObs = new ResizeObserver(function () { refitAllDeckMetas(); });
    }
    if (window.__mlDeckMetaResizeObs) {
      var listEl = document.getElementById("ml-deck-list");
      if (listEl && listEl !== window.__mlDeckMetaObsEl) {
        if (window.__mlDeckMetaObsEl) { try { window.__mlDeckMetaResizeObs.unobserve(window.__mlDeckMetaObsEl); } catch (err) {} }
        window.__mlDeckMetaObsEl = listEl;
        window.__mlDeckMetaResizeObs.observe(listEl);
      }
      var metasNow = document.querySelectorAll(".ml-deck-meta");
      if (metasNow.length && window.__mlDeckMetaObsEl !== metasNow[0]) {
        // observe container cukup; sebagian meta bisa berada di luar list
        try { window.__mlDeckMetaResizeObs.observe(metasNow[0].parentElement || metasNow[0]); } catch (err) {}
      }
    }
    setTimeout(refitAllDeckMetas, 60);
    setTimeout(refitAllDeckMetas, 350);
  } catch (err) {}

  try {
    var obs = new MutationObserver(function (muts) {
      var relevant = false;
      function nodeRelevant(n) {
        try {
          if (!n || n.nodeType !== 1) return false;
          if (n.id === "ml-sheet-overlay" || n.id === "ml-select-bar" || n.id === "ml-deck-list") return true;
          if (n.matches && n.matches("tr.deck")) return true;
          if (n.querySelector && n.querySelector("tr.deck, #ml-sheet-overlay, #ml-select-bar, #ml-deck-list")) return true;
        } catch (err) {}
        return false;
      }
      for (var mi = 0; mi < muts.length; mi++) {
        var m = muts[mi];
        if (m.type !== "childList") continue;
        var t = m.target;
        try {
          // Hanya perubahan yang menyangkut daftar deck / sheet / select bar.
          // Animasi add-on lain di dalam <center> tidak boleh memicu
          // re-layout daftar deck (penyebab daftar goyang saat scroll).
          if (t && t.nodeType === 1) {
            if (t.id === "ml-sheet-overlay" || t.id === "ml-select-bar" || t.id === "ml-deck-list" || t.id === "ml-wp-cross") {
              if (t.id !== "ml-wp-cross") { relevant = true; break; }
            }
            if (t.closest && t.closest("tr.deck, #ml-deck-list, #ml-sheet-overlay, #ml-select-bar")) { relevant = true; break; }
          }
          var added = m.addedNodes || [];
          for (var ai = 0; ai < added.length; ai++) {
            if (nodeRelevant(added[ai])) { relevant = true; break; }
          }
          if (relevant) break;
          var removed = m.removedNodes || [];
          for (var ri = 0; ri < removed.length; ri++) {
            if (nodeRelevant(removed[ri])) { relevant = true; break; }
          }
          if (relevant) break;
        } catch (err) {}
      }
      if (!relevant) return;
      clearTimeout(window.__mlDepthTimer);
      window.__mlDepthTimer = setTimeout(function () {
        markDepths();
        if (ML_UI_STYLE === "classic") groupClassicRows();
        applyDeckOrder();
        if (ML_UI_STYLE === "classic") {
          syncClassicDeckIcons();
        } else {
          groupDecks();
        }
        enhanceLeaderboard();
        disableDeckDrag();
        fixShowAnswerCounts();
        filterAnswerButtons();
        setupFloatingBar();
        setupOverviewNav();
        setupReviewTopbar();
        setupDictLookup();
        watchDictQa();
        syncSelectionUI();
      }, 60);
    });
    if (document.body) obs.observe(document.body, { childList: true, subtree: true });
    else document.addEventListener("DOMContentLoaded", function () {
      obs.observe(document.body, { childList: true, subtree: true });
    });
  } catch (err) {}
})();
