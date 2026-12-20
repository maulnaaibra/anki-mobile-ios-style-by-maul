(function () {
  "use strict";
  try {
    var script = document.currentScript;
    var params = {};
    try {
      var u = new URL((script && script.src) || location.href, location.href);
      u.searchParams.forEach(function (v, k) { params[k] = v; });
    } catch (e) {}
    var page = params.page || "";
    var mode = params.mode || "system";
    var darkDefault = params.dark === "1";
    var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

    function isDark() {
      if (mode === "dark") return true;
      if (mode === "light") return false;
      return mq ? mq.matches : darkDefault;
    }

    function ensureClass() {
      var h = document.documentElement;
      if (!h) return null;
      if (page === "editor") h.classList.add("ml-editor");
      else if (page === "stats") h.classList.add("ml-stats");
      return h;
    }

    function syncLabels() {
      if (page !== "stats") return;
      try {
        var labels = document.querySelectorAll(".range-box label, .container label, .graphs-container label");
        for (var i = 0; i < labels.length; i++) {
          var inp = labels[i].querySelector("input");
          if (inp) labels[i].classList.toggle("ml-on", !!inp.checked);
        }
      } catch (e) {}
    }

    function apply() {
      var h = ensureClass();
      if (!h) return;
      var d = isDark();
      h.classList.toggle("ml-dark", !!d);
      h.classList.toggle("ml-light", !d);
      try { h.classList.toggle("night-mode", !!d); } catch (e) {}
      try { h.style.colorScheme = d ? "dark" : "light"; } catch (e) {}
      syncLabels();
    }

    window.__mlApplyTheme = apply;
    window.__mlApplyThemeMode = function (m) {
      mode = m || "system";
      apply();
    };

    apply();
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", apply);
    }
    setTimeout(apply, 80);
    setTimeout(apply, 300);
    setTimeout(apply, 900);
    setTimeout(apply, 2000);

    if (mq) {
      try {
        var onMq = function () { if (mode === "system") apply(); };
        if (mq.addEventListener) mq.addEventListener("change", onMq);
        else if (mq.addListener) mq.addListener(onMq);
      } catch (e) {}
    }

    var pending = false;
    function schedule() {
      var h = document.documentElement;
      if (h && (h.classList.contains("ml-dark") || h.classList.contains("ml-light"))) {
        if (h.classList.contains("night-mode") !== isDark()) { /* fallthrough */ }
        else { if (page === "stats") syncLabels(); return; }
      }
      if (pending) return;
      pending = true;
      setTimeout(function () { pending = false; apply(); }, 120);
    }
    try {
      var mo = new MutationObserver(schedule);
      mo.observe(document.documentElement, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ["class"]
      });
    } catch (e) {}
    var tries = 0;
    var iv = setInterval(function () {
      var h = document.documentElement;
      if (h && !h.classList.contains("ml-dark") && !h.classList.contains("ml-light")) apply();
      if (page === "stats") syncLabels();
      if (++tries > 15) clearInterval(iv);
    }, 300);
  } catch (e) {}
})();
