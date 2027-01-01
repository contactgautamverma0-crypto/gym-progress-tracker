/*
  What's inside: opening a row plays a short clip of the app doing it, and closes the last one. A clip only
  loads once its row is opened. Without this script, or if the phone won't play it by itself (Low Power Mode
  stops that), the clip has its own play button.
*/
(() => {
  "use strict";

  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  const rows = [...document.querySelectorAll("[data-feature]")];

  rows.forEach((row) => {
    const clip = row.querySelector("video");
    const change = () => {
      if (!row.open) {
        clip.pause();
        return;
      }
      rows.forEach((other) => {
        if (other !== row) other.open = false;
      });
      clip.poster = clip.dataset.poster;
      clip.controls = calm.matches;
      if (calm.matches) return;
      clip.currentTime = 0;
      clip.play().catch((error) => {
        if (error.name !== "AbortError") clip.controls = true; // closed again before it began
      });
      row.scrollIntoView({ block: "nearest", behavior: "smooth" });
    };
    row.addEventListener("toggle", change);
    if (row.open) change(); // a link straight to this one
    // A tap on the clip stops it, and another starts it again.
    clip.addEventListener("click", () => {
      if (clip.controls) return;
      if (clip.paused) clip.play().catch(() => {});
      else clip.pause();
    });
  });
})();
