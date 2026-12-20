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

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      setTimeout(disableDeckDrag, 0);
      setTimeout(disableDeckDrag, 250);
      setTimeout(disableDeckDrag, 800);
    });
  } else {
    setTimeout(disableDeckDrag, 0);
    setTimeout(disableDeckDrag, 250);
    setTimeout(disableDeckDrag, 800);
  }
})();
