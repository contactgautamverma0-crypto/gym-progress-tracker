/*
  Swiping between the tab bar's pages, in their order, with photos just before Home:
  photos, Home, Exercises, Workout, Food, Profile.

  The next page is really there while you swipe: its words and pictures are read from the copy the service
  worker keeps, and both pages move together under your finger. Once it has slid into place this page becomes
  that one (page-transitions.js), so nothing is opened or built again. Tapping a tab does the same.

  In a workout, which has no tabs, it goes between your exercises instead. They're the links marked data-beside.

  Without this script the tabs, the plus and the cross are plain links.
*/
(() => {
  "use strict";

  const main = document.getElementById("main");
  const plus = document.querySelector(".topbar__photo:not(.topbar__close)");
  const cross = document.querySelector(".topbar__close"); // only on the photo page
  const tabs = [...document.querySelectorAll(".tabbar__item[href]")];
  const stops = [...document.querySelectorAll("[data-beside]")];
  if (!main || !(tabs.length || cross || stops.length)) return;
  if (document.documentElement.classList.contains("in-workout") && !stops.length) return;
  const phone = window.matchMedia("(max-width: 760px)");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  const EDGE = 22; // pixels at each side left for the phone's own swipe back
  const GAP = 14; // between the two pages
  const KEPT_FOR = 5 * 60 * 1000;
  const moving = [main, document.querySelector(".footer")].filter(Boolean);
  const here = cross ? -1 : tabs.findIndex((tab) => new URL(tab.href).pathname === window.location.pathname);

  // Back to the page you came from, if that was one with a plus on it.
  const from = cross && (window.pageFrom || document.referrer) ? new URL(window.pageFrom || document.referrer) : null;
  const known = from && from.origin === window.location.origin && /^\/($|people\/|progress)/.test(from.pathname);
  const beside = {}; // -1 is before this page and 1 is after it
  if (cross) beside[1] = known ? from.href : cross.href;
  else if (here >= 0) {
    if (tabs[here + 1]) beside[1] = tabs[here + 1].href;
    if (here > 0) beside[-1] = tabs[here - 1].href;
    else if (plus) beside[-1] = plus.href;
  }
  stops.forEach((stop) => { beside[stop.dataset.beside] = stop.href; });

  // ---------- The next page ----------

  const pages = new Map(); // by address: { made, at }

  // What the page's own scripts add as it opens, so it doesn't change once it's here.
  function dress(inside) {
    inside.querySelectorAll("[data-finder-more]").forEach((more) => { more.hidden = false; });
    inside.querySelectorAll("[data-finder]").forEach((finder) => finder.classList.add("is-ready"));
    if (!document.body.classList.contains("has-rest")) inside.querySelectorAll("[data-rest-start]").forEach((button) => { button.hidden = false; });
    inside.querySelectorAll("div[data-tabs]").forEach((root) => {
      const panels = [...root.querySelectorAll("[data-tab-panel]")];
      if (panels.length < 2) return;
      const list = document.createElement("div");
      list.className = "tabs";
      panels.forEach((each, at) => {
        const tab = document.createElement("button");
        tab.className = "tabs__tab";
        tab.textContent = each.dataset.tabPanel;
        tab.setAttribute("aria-selected", String(at === 0));
        list.append(tab);
        each.hidden = at > 0;
      });
      root.prepend(list);
    });
  }

  function prepare(href) {
    const url = new URL(href);
    const address = url.pathname + url.search;
    const had = pages.get(address);
    if (had && Date.now() - had.at < KEPT_FOR) return had.made;
    const made = window.pageWords(address).then((words) => {
      const page = new DOMParser().parseFromString(words, "text/html");
      const inside = page.getElementById("main");
      if (!inside) return null;
      inside.querySelectorAll("script, .toast").forEach((each) => each.remove());
      dress(inside);
      const box = document.createElement("div");
      box.className = `${page.body.className} swipe-page__in`;
      const middle = document.createElement("div");
      middle.className = "main";
      middle.append(...document.adoptNode(inside).childNodes);
      box.append(middle);
      return box;
    }).catch(() => {
      pages.delete(address);
      return null;
    });
    pages.set(address, { made, at: Date.now() });
    return made;
  }

  // Once this page has settled, get the ones beside it ready, so the first swipe has nothing to do.
  window.setTimeout(() => {
    if (!phone.matches || calm.matches || (navigator.connection && navigator.connection.saveData)) return;
    Object.values(beside).forEach(prepare);
  }, document.documentElement.classList.contains("has-arrived") ? 250 : 1600);

  let panel = null;
  let going = false;
  let wide = window.innerWidth;

  function open(side, href) {
    if (panel) return;
    wide = window.innerWidth;
    const top = main.getBoundingClientRect().top + window.scrollY;
    panel = document.createElement("div");
    panel.className = "swipe-page";
    panel.inert = true;
    panel.setAttribute("aria-hidden", "true");
    panel.style.paddingTop = `${top}px`;
    move(side, 0, "none");
    document.body.append(panel);
    const mine = panel;
    window.setTimeout(() => {
      if (!mine.firstChild && window.pageBlocks) mine.append(window.pageBlocks(new URL(href).pathname));
    }, 100);
    prepare(href).then((made) => {
      if (made && mine.isConnected) mine.replaceChildren(made);
    });
    moving.forEach((each) => { each.style.willChange = "transform"; });
  }

  function move(side, share, glide) {
    moving.forEach((each) => {
      each.style.transition = glide;
      each.style.transform = `translate3d(${-side * share * (wide + GAP)}px, 0, 0)`;
    });
    panel.style.transition = glide;
    panel.style.transform = `translate3d(${side * (1 - share) * (wide + GAP)}px, 0, 0)`;
  }

  function reset() {
    going = false;
    if (panel) panel.remove();
    panel = null;
    moving.forEach((each) => each.removeAttribute("style"));
  }

  const glideFor = (time) => `transform ${time}ms cubic-bezier(0.32, 0.72, 0, 1)`;
  const tell = (way) => window.pageSlide && window.pageSlide(way);

  function leave(href) {
    if (cross && known && window.history.length > 1) window.history.back();
    else window.location.assign(href);
  }

  // `speed` is how fast your finger was going, in pixels a millisecond.
  function go(side, href, tab, speed = 0) {
    if (going) return;
    going = true;
    tabs.forEach((each) => each.classList.toggle("is-going", each === tab));
    if (calm.matches || !panel) {
      tell(side > 0 ? "next" : "back");
      leave(href);
      return;
    }
    if (speed && navigator.vibrate) navigator.vibrate(8); // Android only: an iPhone won't tick for a swipe
    const time = Math.round(Math.min(360, Math.max(220, 360 - speed * 90)));
    move(side, 1, glideFor(time));
    const cover = panel;
    const url = new URL(href);
    const address = url.pathname + url.search;
    const open = () => {
      tell("still"); // the page that opens is already in place
      leave(href);
      window.setTimeout(reset, 9000); // if the next page never came
    };
    // Asked for again, as something may have been saved since it was got ready.
    const words = window.pageWords(address).catch(() => "");
    window.setTimeout(() => {
      words.then((page) => page && window.pageBecome(page, { address, cover })).then((done) => done || open(), open);
    }, time);
  }

  // ---------- Tapping ----------

  const plain = (event) => !(event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.button);
  function slideOnTap(link, side, href, tab) {
    link.addEventListener("pointerdown", () => {
      if (phone.matches && !calm.matches) prepare(href);
    }, { passive: true });
    link.addEventListener("click", (event) => {
      if (!plain(event) || !phone.matches) return;
      event.preventDefault();
      if (going) return;
      if (!calm.matches) {
        open(side, href);
        void panel.offsetWidth; // so it starts from the side
      }
      go(side, href, tab);
    });
  }
  if (cross) slideOnTap(cross, 1, beside[1], tabs[0]);
  stops.forEach((stop) => slideOnTap(stop, Number(stop.dataset.beside), stop.href));
  if (plus) slideOnTap(plus, -1, plus.href);
  tabs.forEach((tab, at) => {
    if (cross || (here >= 0 && at !== here)) slideOnTap(tab, at > here ? 1 : -1, tab.href, tab);
  });

  // Coming back to this page finds it where it should be.
  window.addEventListener("pagehide", (event) => event.persisted && reset());
  window.addEventListener("pageshow", reset);
  if (!beside[1] && !beside[-1]) return;

  // ---------- Swiping ----------

  let start = null;
  let side = 0; // which neighbour is coming in, once this is clearly a swipe
  let frame = 0;

  // Things you already drag, type in or scroll sideways keep doing that.
  function taken(target) {
    if (!(target instanceof Element) || document.querySelector("dialog[open], .has-drop")) return true;
    const number = target.closest(".dial__input"); // the big numbers fill the middle, so a swipe can start on one
    if (number && number !== document.activeElement) return false;
    if (target.closest("canvas, input, textarea, select, [contenteditable], .is-live, [data-grip]")) return true;
    for (let node = target; node && node !== main; node = node.parentElement) {
      if (node.scrollWidth > node.clientWidth + 4 && /auto|scroll/.test(getComputedStyle(node).overflowX)) return true;
    }
    return false;
  }

  function drop() {
    const back = start && side;
    start = null;
    window.cancelAnimationFrame(frame);
    if (!back || going || !panel) return;
    move(side, 0, glideFor(260));
    window.setTimeout(() => {
      if (!going && !start) reset();
    }, 280);
  }

  main.classList.add("can-swipe");
  main.addEventListener("touchstart", (event) => {
    const [finger] = event.touches;
    const edge = finger.clientX < EDGE || finger.clientX > window.innerWidth - EDGE;
    if (panel && !going) reset();
    side = 0;
    start = !going && phone.matches && event.touches.length === 1 && !edge && !taken(event.target)
      ? { x: finger.clientX, y: finger.clientY, trail: [] }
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
      if (!start || Math.abs(x) < 10 || Math.abs(x) < Math.abs(y) * 1.4) return;
      side = -Math.sign(x);
      if (!beside[side]) {
        start = null; // nothing that way
        return;
      }
      start.x = event.touches[0].clientX; // so it moves off from your finger without a jump
      if (!calm.matches) open(side, beside[side]);
      return;
    }
    start.moved = Math.max(-x * side, 0);
    start.trail.push([event.timeStamp, start.moved]);
    if (start.trail.length > 5) start.trail.shift();
    if (calm.matches) return;
    window.cancelAnimationFrame(frame);
    frame = window.requestAnimationFrame(() => {
      if (start && panel && !going) move(side, Math.min(start.moved / wide, 1), "none");
    });
  }, { passive: true });
  main.addEventListener("touchend", (event) => {
    if (!start || !side) {
      start = null;
      return;
    }
    const { moved = 0, trail } = start;
    const [first] = trail;
    const speed = first ? (moved - first[1]) / Math.max(event.timeStamp - first[0], 1) : 0; // over the last few moves
    if ((moved > wide * 0.35 && speed > -0.15) || (moved > 30 && speed > 0.35)) {
      start = null;
      window.cancelAnimationFrame(frame);
      const at = here + side;
      go(side, beside[side], cross ? tabs[0] : tabs[at], speed);
    } else {
      drop();
    }
  });
  main.addEventListener("touchcancel", drop);
})();
