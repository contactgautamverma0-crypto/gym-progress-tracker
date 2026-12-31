/*
  Swiping between the tab bar's pages, in their order, with photos just before Home:
  photos, Home, Exercises, Workout, Food, Profile. The page follows your finger and the next one's
  picture comes in from the side. page-transitions.js then slides the new page over this one, whether you
  swiped or tapped its tab.

  Without this script the tabs, the plus and the cross are plain links.
*/
(() => {
  "use strict";

  const main = document.getElementById("main");
  const plus = document.querySelector(".topbar__photo:not(.topbar__close)");
  const cross = document.querySelector(".topbar__close"); // only on the photo page
  const tabs = [...document.querySelectorAll(".tabbar__item[href]")];
  if (!main || !(tabs.length || cross)) return;
  const phone = window.matchMedia("(max-width: 760px)");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  const EDGE = 22; // pixels at each side left for the phone's own swipe back
  const here = cross ? -1 : tabs.findIndex((tab) => new URL(tab.href).pathname === window.location.pathname);
  const iconOf = (link) => link.querySelector("svg, img, .avatar");

  // What's on each side: -1 is before this page and 1 is after it.
  const beside = {};
  if (cross) beside[1] = { link: cross, icon: iconOf(tabs[0] || cross), leave: backHome };
  else if (here >= 0) {
    if (tabs[here + 1]) beside[1] = { link: tabs[here + 1], icon: iconOf(tabs[here + 1]) };
    if (here > 0) beside[-1] = { link: tabs[here - 1], icon: iconOf(tabs[here - 1]) };
    else if (plus) beside[-1] = { link: plus, icon: null };
  }

  let peek = null; // the round picture of where you're going
  let going = false;

  const tell = (side) => {
    if (window.pageSlide) window.pageSlide(side > 0 ? "next" : "back");
  };

  // Back to the page you came from, exactly as you left it, if that was one with a plus on it.
  function backHome() {
    const from = document.referrer ? new URL(document.referrer) : null;
    const known = from && from.origin === window.location.origin && /^\/($|people\/|progress)/.test(from.pathname);
    if (known && window.history.length > 1) window.history.back();
    else window.location.assign(cross.href);
  }

  function place(side, share, glide) {
    const ease = "cubic-bezier(0.2, 0.8, 0.2, 1)";
    main.style.transition = glide ? `transform 0.3s ${ease}, opacity 0.3s` : "none";
    main.style.transform = `perspective(1000px) translate3d(${-side * share * 92}%, 0, 0) rotateY(${side * share * 14}deg) scale(${1 - share * 0.1})`;
    main.style.transformOrigin = side > 0 ? "0% 40vh" : "100% 40vh";
    main.style.opacity = String(1 - share * 0.65);
    if (!peek) {
      peek = document.createElement("div");
      peek.className = `peek peek--${side > 0 ? "next" : "back"}`;
      peek.setAttribute("aria-hidden", "true");
      const { icon } = beside[side];
      if (icon) peek.append(icon.cloneNode(true));
      else peek.innerHTML = plus.innerHTML.replace("i-square-plus", "i-camera");
      document.body.append(peek);
      void peek.offsetWidth;
    }
    const near = Math.min(share / 0.35, 1);
    peek.style.transition = glide ? `transform 0.3s ${ease}, opacity 0.3s` : "background-color 0.15s, color 0.15s";
    peek.style.transform = `translate3d(${-side * (near * 84 + Math.max(share - 0.35, 0) * window.innerWidth * 0.42)}px, -50%, 0) scale(${0.5 + near * 0.5})`;
    peek.style.opacity = String(near);
    peek.classList.toggle("is-ready", share >= 0.3);
  }

  function reset() {
    going = false;
    if (peek) peek.remove();
    peek = null;
    main.removeAttribute("style");
  }

  function go(side) {
    if (going) return;
    going = true;
    const { link, leave } = beside[side];
    tell(side);
    if (peek) {
      place(side, 1, true);
      peek.classList.add("is-ready", "is-going");
    }
    if (link.matches(".tabbar__item")) link.classList.add("is-going");
    if (leave) leave();
    else window.location.assign(link.href);
    window.setTimeout(reset, 8000); // if the next page never came
  }

  // ---------- Tapping ----------

  const plain = (event) => !(event.metaKey || event.ctrlKey || event.shiftKey || event.button);
  if (cross) {
    cross.addEventListener("click", (event) => {
      if (!plain(event)) return;
      event.preventDefault();
      go(1);
    });
  }
  if (plus) plus.addEventListener("click", (event) => plain(event) && tell(-1));
  tabs.forEach((tab, at) => tab.addEventListener("click", (event) => {
    if (plain(event) && here >= 0 && at !== here) tell(at - here);
  }));

  // ---------- Swiping ----------

  window.addEventListener("pageshow", reset); // coming back finds the page where it should be
  if (!beside[1] && !beside[-1]) return;
  let start = null;
  let side = 0; // which neighbour is coming in, once this is clearly a swipe

  // Things you already drag, type in or scroll sideways keep doing that.
  function taken(target) {
    if (!(target instanceof Element) || document.querySelector("dialog[open], .has-drop")) return true;
    if (target.closest("canvas, input, textarea, select, [contenteditable], .is-live, [data-grip]")) return true;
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
    window.setTimeout(() => {
      if (!going && !start) reset();
    }, 320);
  }

  main.classList.add("can-swipe");
  main.addEventListener("touchstart", (event) => {
    const [finger] = event.touches;
    const edge = finger.clientX < EDGE || finger.clientX > window.innerWidth - EDGE;
    if (peek && !going) reset();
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
      side = -Math.sign(x);
      if (!beside[side]) {
        start = null; // nothing that way
        return;
      }
    }
    start.moved = Math.max(-x * side, 0);
    if (!calm.matches) place(side, Math.min(start.moved / window.innerWidth, 1), false);
  }, { passive: true });
  main.addEventListener("touchend", (event) => {
    if (!start || !side) {
      start = null;
      return;
    }
    const { moved = 0, time } = start;
    const quick = moved > 50 && moved / (event.timeStamp - time) > 0.5;
    if (moved > window.innerWidth * 0.3 || quick) {
      start = null;
      go(side);
    } else {
      drop();
    }
  });
  main.addEventListener("touchcancel", drop);
})();
