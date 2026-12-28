/*
  Getting to photos and back, like a camera kept beside Home. Tapping the plus slides it in from
  the left, and swiping Home sideways pulls it in under your finger, from whichever side you swipe.
  The cross on the photo page, or a swipe there, slides it away again.

  Without this script the plus and the cross are plain links.
*/
(() => {
  "use strict";

  const plus = document.querySelector(".topbar__photo:not(.topbar__close)");
  const cross = document.querySelector(".topbar__close");
  const phone = window.matchMedia("(max-width: 760px)");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  const main = document.getElementById("main");
  if (!main || !(plus || cross)) return;
  const EDGE = 22; // pixels at each side left for the phone's own swipe back
  const TIME = 240;

  let panel = null; // what slides over the page: the photo page's background and a camera
  let going = false;

  function place(side, share, glide) {
    if (cross) {
      main.style.transition = glide ? `transform ${TIME}ms cubic-bezier(0.2, 0.8, 0.2, 1), opacity ${TIME}ms` : "none";
      main.style.transform = `translate3d(${side * share * 100}%, 0, 0)`;
      main.style.opacity = String(1 - share * 0.6);
      return;
    }
    if (!panel) {
      panel = document.createElement("div");
      panel.className = "photo-panel";
      panel.setAttribute("aria-hidden", "true");
      panel.innerHTML = plus.innerHTML.replace("i-square-plus", "i-camera");
      document.body.append(panel);
    }
    panel.style.transition = glide ? `transform ${TIME}ms cubic-bezier(0.2, 0.8, 0.2, 1)` : "none";
    panel.style.transform = `translate3d(${side * (1 - share) * 100}%, 0, 0)`;
  }

  function reset() {
    going = false;
    if (panel) panel.remove();
    panel = null;
    main.removeAttribute("style");
  }

  function leave() {
    if (!cross) {
      window.location.assign(plus.href);
      return;
    }
    // Back to the page you came from, exactly as you left it, if that was Home or Profile.
    const from = document.referrer ? new URL(document.referrer) : null;
    const known = from && from.origin === window.location.origin && /^\/($|people\/|progress)/.test(from.pathname);
    if (known && window.history.length > 1) window.history.back();
    else window.location.assign(cross.href);
  }

  function go(side) {
    if (going) return;
    going = true;
    if (calm.matches) {
      leave();
      return;
    }
    if (cross || !panel) {
      if (!cross) place(side, 0, false);
      void (panel || main).offsetWidth; // so it starts from the side
    }
    place(side, 1, true);
    window.setTimeout(leave, TIME - 20);
    window.setTimeout(reset, 6000); // if the next page never came
  }

  // ---------- Tapping ----------

  (plus || cross).addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey) return;
    if (plus && !phone.matches) return;
    event.preventDefault();
    go(-1);
  });

  // ---------- Swiping ----------

  if (cross || document.body.classList.contains("page--dashboard")) {
    let start = null;
    let side = 0; // which side it's coming from, once this is clearly a swipe

    // Things you already drag sideways keep doing that.
    function taken(target) {
      if (!(target instanceof Element) || document.querySelector("dialog[open]")) return true;
      if (target.closest("canvas, input, textarea, select, [contenteditable], .is-live") && cross) return true;
      for (let node = target; node && node !== main; node = node.parentElement) {
        if (node.scrollWidth > node.clientWidth + 4 && /auto|scroll/.test(getComputedStyle(node).overflowX)) return true;
      }
      return false;
    }

    function drop() {
      const back = start && side;
      start = null;
      if (!back || going) return;
      place(side, 0, true);
      side = 0;
      window.setTimeout(() => {
        if (!going && !start) reset();
      }, TIME + 20);
    }

    main.classList.add("can-swipe");
    main.addEventListener("touchstart", (event) => {
      const [finger] = event.touches;
      const edge = finger.clientX < EDGE || finger.clientX > window.innerWidth - EDGE;
      side = 0;
      start = !going && phone.matches && event.touches.length === 1 && !edge && !taken(event.target)
        ? { x: finger.clientX, y: finger.clientY, time: event.timeStamp }
        : null;
    }, { passive: true });
    main.addEventListener("touchmove", (event) => {
      if (!start || going) return;
      if (event.touches.length > 1) {
        drop();
        return;
      }
      const x = event.touches[0].clientX - start.x;
      const y = event.touches[0].clientY - start.y;
      if (!side) {
        if (Math.abs(y) > 10 && Math.abs(y) > Math.abs(x)) start = null; // scrolling
        if (!start || Math.abs(x) < 12 || Math.abs(x) < Math.abs(y) * 1.5) return;
        side = cross ? Math.sign(x) : -Math.sign(x);
      }
      start.moved = Math.max((cross ? x : -x) * side, 0);
      if (!calm.matches) place(side, Math.min(start.moved / window.innerWidth, 1), false);
    }, { passive: true });
    main.addEventListener("touchend", (event) => {
      if (!start || !side) {
        start = null;
        return;
      }
      const { moved = 0, time } = start;
      const quick = moved > 40 && moved / (event.timeStamp - time) > 0.45;
      if (moved > window.innerWidth * 0.3 || quick) {
        start = null;
        go(side);
      } else {
        drop();
      }
    });
    main.addEventListener("touchcancel", drop);
  }

  // Coming back here, some browsers bring the page back just as it was left, half slid away.
  window.addEventListener("pageshow", reset);
  window.addEventListener("pagehide", () => window.setTimeout(reset, 0));
})();
