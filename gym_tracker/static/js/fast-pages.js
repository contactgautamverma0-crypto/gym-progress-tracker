/*
  Makes changing pages feel quick, together with the service worker (templates/sw.js):

  - The tab bar's pages load in the background, so they open straight away.
  - Any other page starts loading as your finger touches its link.
  - The tab you tap lights up at once, and a line runs across the top if there's still a
    wait, as the installed app has no browser around it to show one.
  - The installed app opens on Home as you left it, then brings it up to date.
*/
(() => {
  "use strict";

  const LINE_AFTER = 140; // milliseconds: anything quicker needs no line
  const TABS_AFTER = 500;
  let line = null;
  let timer = 0;
  let lastTold = "";

  // Pages that change something, download a file or belong to another part of the site.
  const skip = /^\/(login|logout|welcome|signup|export|static|runtime|food-model)/;

  function pageOf(event) {
    if (!(event.target instanceof Element)) return null;
    const link = event.target.closest("a[href]");
    if (!link || link.target || link.hasAttribute("download") || link.matches("[data-pick], [data-finder-clear]")) return null;
    const url = new URL(link.href, window.location.href);
    if (url.origin !== window.location.origin || skip.test(url.pathname)) return null;
    const here = window.location;
    if (url.pathname === here.pathname && url.search === here.search) return null;
    return { link, address: url.pathname + url.search };
  }

  function preload(pages) {
    const worker = navigator.serviceWorker && navigator.serviceWorker.controller;
    if (worker && pages.length) worker.postMessage({ type: "preload", pages });
  }

  // ---------- Loading ahead ----------

  const early = (event) => {
    const page = pageOf(event);
    if (!page || page.address === lastTold) return;
    lastTold = page.address;
    preload([page.address]);
  };
  document.addEventListener("pointerdown", early, { capture: true, passive: true });
  // With a mouse, resting on a link is a good sign you're about to click it.
  let resting = 0;
  document.addEventListener("pointerover", (event) => {
    window.clearTimeout(resting);
    if (event.pointerType === "mouse") resting = window.setTimeout(() => early(event), 80);
  }, { passive: true });

  function loadTabs() {
    const saver = navigator.connection && navigator.connection.saveData;
    if (saver || document.visibilityState === "hidden") return;
    const here = window.location.pathname + window.location.search;
    const pages = [...document.querySelectorAll(".tabbar a[href], .topnav__link[href], [data-soon]")].map((link) => {
      const url = new URL(link.href, window.location.href);
      return url.pathname + url.search;
    });
    preload([...new Set(pages)].filter((page) => page !== here && !skip.test(page)));
  }

  // ---------- Showing something's happening ----------

  function stop() {
    window.clearTimeout(timer);
    if (line) line.classList.remove("is-on");
    document.querySelectorAll(".is-going").forEach((tab) => tab.classList.remove("is-going"));
  }

  function start() {
    window.clearTimeout(timer);
    timer = window.setTimeout(() => {
      if (!line) {
        line = document.createElement("div");
        line.className = "going";
        line.setAttribute("aria-hidden", "true");
        document.body.append(line);
        void line.offsetWidth;
      }
      line.classList.add("is-on");
    }, LINE_AFTER);
  }

  document.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const page = pageOf(event);
    if (!page) return;
    document.querySelectorAll(".is-going").forEach((tab) => tab.classList.remove("is-going"));
    if (page.link.matches(".tabbar__item")) page.link.classList.add("is-going");
    start();
  });
  document.addEventListener("submit", (event) => {
    if (!event.defaultPrevented) start();
  });
  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", stop);
  // Without a touch listener, iPhones don't show the pressed look of buttons and links.
  document.addEventListener("touchstart", () => {}, { passive: true });

  // ---------- Opening the app ----------

  if (window.location.search === "?source=app") {
    window.history.replaceState(window.history.state, "", window.location.pathname);
    const home = window.location.pathname;
    let touched = false;
    const touch = () => {
      touched = true;
    };
    ["pointerdown", "keydown", "wheel", "touchmove"].forEach((name) => window.addEventListener(name, touch, { once: true, passive: true }));
    const workers = navigator.serviceWorker;
    if (workers && workers.controller) {
      workers.addEventListener("message", (event) => {
        // The new Home is already here, so this is instant. If you've started doing something, leave it.
        if (event.data && event.data.type === "changed" && event.data.page === home && !touched) window.location.replace(home);
      });
      workers.startMessages();
      workers.controller.postMessage({ type: "started", page: home });
    }
  }

  const later = () => window.setTimeout(loadTabs, TABS_AFTER);
  if (document.readyState === "complete") later();
  else window.addEventListener("load", later, { once: true });
  if (navigator.serviceWorker) navigator.serviceWorker.addEventListener("controllerchange", later, { once: true });
})();
