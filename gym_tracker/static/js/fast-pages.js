/*
  Makes changing pages feel quick, together with the service worker (templates/sw.js):

  - The tab bar's pages load in the background, so they open straight away.
  - Any other page starts loading as your finger touches its link.
  - The tab you tap lights up at once. If there's still a wait, the outline of the next page
    covers this one until it arrives, so a tap never looks like it did nothing.
  - A button that saves something shows it's working.
  - The installed app opens on Home as you left it, then brings it up to date.
  - Going back to a page you had open before you saved something shows it as it is now.
*/
(() => {
  "use strict";

  const LINE_AFTER = 140; // milliseconds: anything quicker needs no line
  const OUTLINE_AFTER = 80; // or outline
  const GIVE_UP = 15000; // a page that never comes shouldn't leave you stuck on its outline
  const TABS_AFTER = 500;
  let line = null;
  let timer = 0;
  let outline = null;
  let outlineTimer = 0;
  let lastTold = "";

  // Pages that change something, download a file or belong to another part of the site.
  const skip = /^\/(login|logout|welcome|signup|export|static|runtime|food-model|tour)|\.csv$/;

  function pageOf(event) {
    if (!(event.target instanceof Element)) return null;
    const link = event.target.closest("a[href]");
    if (!link || link.target || link.hasAttribute("download") || link.matches("[data-pick], [data-finder-clear], [data-finder-more]")) return null;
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
    // In a workout the signal is for your sets.
    if (document.body.classList.contains("page--workout")) return;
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
    window.clearTimeout(outlineTimer);
    if (line) line.classList.remove("is-on");
    if (outline) outline.remove();
    outline = null;
    document.querySelectorAll(".is-going").forEach((tab) => tab.classList.remove("is-going"));
    document.querySelectorAll(".is-working").forEach((button) => button.classList.remove("is-working"));
  }

  // The outline of each kind of page, as the class names of its blocks.
  const SHAPES = [
    [/^\/$/, "title tall wide pair pair wide"],
    [/^\/library$/, "title field tile tile tile tile tile tile tile tile row row row row"],
    [/^\/food$/, "title tall row row row row"],
    [/^\/people\//, "round title pair pair wide row row row"],
    [/^\/(food\/)?photo$/, "field photo tile tile tile tile button"],
    [/^\/cardio$/, "title line tile tile tile tile tile tile tile tile"],
    [/^\/(log|about-you|cardio|plan\/\d|workouts\/)/, "title field field field pair pair button"],
    [/^\/(today|plan|sharing|account)/, "title wide wide wide wide"],
    [/./, "title line tall row row row"],
  ];

  function blocksFor(path) {
    const blocks = document.createElement("div");
    blocks.className = "outline__blocks";
    SHAPES.find(([kind]) => kind.test(path))[1].split(" ").forEach((name) => {
      const block = document.createElement("span");
      block.className = `outline__block outline__block--${name}`;
      blocks.append(block);
    });
    return blocks;
  }
  window.pageBlocks = blocksFor; // swipe.js shows them if the next page isn't here yet

  // It lies over the page instead of replacing it, so coming back finds everything where it was.
  function showOutline(address) {
    const path = address.split("?")[0];
    if (outline) outline.remove();
    outline = document.createElement("div");
    outline.className = "outline";
    outline.setAttribute("role", "status");
    const words = document.createElement("span");
    words.className = "sr-only";
    words.textContent = "Loading";
    const blocks = blocksFor(path);
    // On slow signal a barbell goes up and down until the page is here.
    const wait = document.createElement("div");
    wait.className = "outline__lift";
    wait.setAttribute("aria-hidden", "true");
    for (let part = 0; part < 5; part += 1) wait.append(document.createElement("i"));
    outline.append(words, blocks, wait);
    document.body.append(outline);
    outlineTimer = window.setTimeout(stop, GIVE_UP);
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
    window.clearTimeout(outlineTimer);
    outlineTimer = window.setTimeout(showOutline, OUTLINE_AFTER, page.address);
  });
  // Logging a set: the next page takes this one's place without the browser opening it, so it's quicker, and the
  // rest timer keeps the sound your tap allowed.
  async function saveInPlace(form, submitter) {
    const body = new FormData(form);
    if (submitter && submitter.name) body.append(submitter.name, submitter.value);
    const address = (submitter && submitter.hasAttribute("formaction") ? submitter : form)[submitter && submitter.hasAttribute("formaction") ? "formAction" : "action"];
    let response;
    try {
      response = await fetch(address, { method: "POST", body, credentials: "same-origin" });
    } catch (error) {
      // No signal. The page stays, so nothing on it is lost.
      delete form.dataset.sent;
      stop();
      if (window.sayToast) window.sayToast("error", "No signal. Try that again in a moment.");
      return;
    }
    const url = new URL(response.url);
    const next = url.pathname + url.search;
    const words = await response.text();
    if (await window.pageBecome(words, { address: response.redirected ? next : "", fresh: true })) return;
    window.location.assign(response.redirected ? next : window.location.href);
  }

  document.addEventListener("submit", (event) => {
    if (event.defaultPrevented || event.target.method === "dialog") return;
    if (window.workoutSend && window.workoutSend(event.target, event.submitter)) { // workout.js has done it already
      event.preventDefault();
      return;
    }
    if (event.target.matches("[data-stay]") && window.pageBecome) {
      event.preventDefault();
      if (event.target.dataset.sent) return; // tapped twice
      event.target.dataset.sent = "1";
      noteSave();
      start();
      if (event.submitter) event.submitter.classList.add("is-working");
      saveInPlace(event.target, event.submitter);
      return;
    }
    start();
    const button = event.submitter;
    if (button && button.matches(".button")) button.classList.add("is-working");
    if (event.target.method === "post") noteSave();
  });
  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", stop);
  // Without a touch listener, iPhones don't show the pressed look of buttons and links.
  document.addEventListener("touchstart", () => {}, { passive: true });

  // ---------- Going back ----------

  // Browsers keep the pages behind you in memory and bring them back exactly as they were.
  const SAVED = "spot-me-bro-saved";
  let old = false;

  function lastSave() {
    try {
      return window.sessionStorage.getItem(SAVED);
    } catch (error) {
      return null; // storage can be turned off
    }
  }

  function noteSave() {
    try {
      window.sessionStorage.setItem(SAVED, String(Date.now()));
    } catch (error) {
      // Then going back works as it does on any other site.
    }
  }

  const savedBefore = lastSave();
  window.addEventListener("pageshow", (event) => {
    if (event.persisted && (old || lastSave() !== savedBefore)) window.location.reload();
  });

  // ---------- Opening the app ----------

  if (window.location.search === "?source=app") {
    const home = window.location.pathname;
    window.history.replaceState(window.history.state, "", home);
    const workers = navigator.serviceWorker;
    if (workers && workers.controller) {
      let fingers = 0;
      let moved = 0; // when you last scrolled or touched the page
      let doing = false; // you've pressed something, so the page is yours now
      const move = () => {
        moved = Date.now();
      };
      ["touchstart", "touchend", "touchcancel"].forEach((name) => {
        window.addEventListener(name, (event) => {
          fingers = event.touches.length;
          move();
        }, { passive: true });
      });
      window.addEventListener("scroll", move, { passive: true });
      window.addEventListener("keydown", () => {
        doing = true;
      });
      document.addEventListener("click", (event) => {
        if (event.target instanceof Element && event.target.closest("a, button, summary, input, label")) doing = true;
      }, true);

      // The new Home is on the phone by now, and a reload keeps your place on the page.
      const show = () => {
        old = true;
        if (doing) return;
        if (fingers || Date.now() - moved < 300) window.setTimeout(show, 150);
        else window.location.reload();
      };
      workers.addEventListener("message", (event) => {
        if (event.data && event.data.type === "changed" && event.data.page === home) show();
      });
      workers.startMessages();
      workers.controller.postMessage({ type: "started", page: home });
    }
  }

  // Today's workout is kept on the phone before it's started, in case the gym has no signal.
  const ahead = document.querySelector("[data-ahead]");
  if (ahead) {
    window.setTimeout(() => {
      const worker = navigator.serviceWorker && navigator.serviceWorker.controller;
      if (worker && !document.hidden) worker.postMessage({ type: "workout", pages: JSON.parse(ahead.dataset.ahead) });
    }, 3000);
  }

  const later = () => window.setTimeout(loadTabs, TABS_AFTER);
  if (document.readyState === "complete") later();
  else window.addEventListener("load", later, { once: true });
  if (navigator.serviceWorker) navigator.serviceWorker.addEventListener("controllerchange", later, { once: true });
})();
