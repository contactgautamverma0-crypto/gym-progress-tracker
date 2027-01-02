/*
  The server may be in another time zone, where it's still yesterday, so it's told how far
  ahead of UTC this device is. If that's news to it and this page has the wrong date, load
  the page again. That happens once, as the cookie is only news the first time.
*/
(() => {
  "use strict";
  const now = new Date();
  const wanted = `utc_offset=${-now.getTimezoneOffset()}`;
  const has = () => document.cookie.split("; ").includes(wanted);
  if (has()) return;
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${wanted}; Path=/; Max-Age=31536000; SameSite=Lax${secure}`;
  const two = (number) => String(number).padStart(2, "0");
  const today = `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
  if (has() && document.documentElement.dataset.today !== today) window.location.reload();
})();

/*
  Page-to-page transitions are a nice extra in browsers that support them.
  If one is skipped (for example, you click away mid-animation) the browser
  rejects a promise nobody is waiting on, which shows up as a console error.
  This marks those promises as handled. It loads in <head> so it is ready
  before the first frame.
*/
(() => {
  "use strict";
  const quiet = (event) => {
    const transition = event.viewTransition;
    if (!transition) return;
    for (const promise of [transition.ready, transition.finished, transition.updateCallbackDone]) {
      if (promise && typeof promise.catch === "function") promise.catch(() => {});
    }
  };
  // swipe.js says which way the next page should come in, just before it opens. The new page draws both, so
  // it has to be told, and only this once.
  const WAY = "spot-me-bro-slide";
  const root = document.documentElement;
  window.pageSlide = (way) => {
    try {
      sessionStorage.setItem(WAY, `${way} ${Date.now()}`);
    } catch (error) {
      // Then it fades in as any other page does.
    }
  };
  const slide = () => {
    let way = "";
    try {
      const [name, at] = (sessionStorage.getItem(WAY) || "").split(" ");
      sessionStorage.removeItem(WAY);
      if (Date.now() - Number(at) < 12000) way = name;
    } catch (error) {
      return;
    }
    if (way) root.dataset.slide = way;
    if (way === "still") root.classList.add("has-arrived"); // it was already on screen, sliding in
  };
  const settle = () => delete root.dataset.slide;

  window.addEventListener("pageswap", quiet);
  if ("onpagereveal" in window) {
    window.addEventListener("pagereveal", (event) => {
      quiet(event);
      slide();
      if (event.viewTransition) event.viewTransition.finished.then(settle, settle);
      else window.setTimeout(settle, 500);
    });
  } else {
    root.classList.add("slides-itself"); // no transitions between pages here, so only the new page moves
    slide();
    window.setTimeout(settle, 900);
    window.addEventListener("pageshow", (event) => event.persisted && sessionStorage.removeItem(WAY));
  }
})();

/*
  A workout that's going keeps you in it. The workout screen has no tabs, and until it's finished or you choose to
  leave, Home goes back to it and other pages show a small bar with your exercise on it instead of the tabs. If you
  leave for now, the tabs come back with the bar above them. It's only kept on this device.
*/
(() => {
  "use strict";

  const KEY = "spot-me-bro-live";
  const FOR = 4 * 60 * 60 * 1000; // after that you've gone home without finishing
  const root = document.documentElement;
  const read = () => {
    try {
      const live = JSON.parse(localStorage.getItem(KEY));
      const mine = live && live.user === root.dataset.user && live.day === root.dataset.today;
      return mine && Date.now() - live.at < FOR && live.address.startsWith("/today") ? live : null;
    } catch (error) {
      return null; // storage can be turned off, and then nothing's locked
    }
  };
  const write = (live) => {
    try {
      localStorage.setItem(KEY, JSON.stringify(live));
    } catch (error) {
      // Then the tabs come back on other pages.
    }
  };
  // The bar has the exercise you're on, like a song that's playing.
  const dress = (now) => {
    const bar = now && document.querySelector("[data-live-back]");
    if (!bar || !now.name) return;
    bar.querySelector("[data-live-name]").textContent = now.name;
    bar.querySelector("[data-live-words]").textContent = now.words || "";
    if (!now.picture || !now.picture.startsWith("/static/")) return;
    const picture = new Image();
    picture.src = now.picture;
    picture.alt = "";
    bar.querySelector("[data-live-pic]").replaceChildren(picture);
  };
  const live = {
    // `screen` is the workout, with what to put on the bar. Says if it's only just been opened.
    start({ live: address, liveName: name, liveWords: words, livePicture: picture }) {
      const was = read();
      write({ address, name, words, picture, at: Date.now(), user: root.dataset.user, day: root.dataset.today });
      return !was || Boolean(was.away);
    },
    leave() {
      const now = read();
      if (now) write({ ...now, away: true });
    },
    end() {
      try {
        localStorage.removeItem(KEY);
      } catch (error) {
        // Nothing was kept.
      }
      root.classList.remove("in-workout", "has-live");
    },
    // True if this page is being left for the workout.
    check() {
      const now = read();
      root.classList.toggle("has-live", Boolean(now));
      root.classList.toggle("in-workout", Boolean(now) && !now.away);
      dress(now);
      if (!now || now.away || window.location.pathname !== "/") return false;
      window.location.replace(now.address);
      return true;
    },
  };
  window.liveWorkout = live;
  live.check();
  document.addEventListener("DOMContentLoaded", () => dress(read()), { once: true });
  window.addEventListener("pageshow", (event) => event.persisted && live.check());
  document.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    if (event.target.closest("[data-leave-now]")) live.leave();
    const back = event.target.closest("[data-live-back]");
    const now = back && read();
    if (now) back.href = now.address;
  }, true);
})();

/*
  Turns this page into another one without the browser opening it, so nothing blinks, jumps or is built twice.
  swipe.js uses it once the next page has slid in. The new page's scripts run as they do on any other page,
  after everything the last page's scripts were listening to or waiting for has been let go.
*/
(() => {
  "use strict";

  let shown = window.location.pathname;
  let heard = []; // what the page's scripts are listening to outside the page itself
  let turn = 0;

  window.addEventListener("popstate", () => {
    if (window.location.pathname === shown) return; // only the part after the # or ? changed
    const reload = () => window.location.reload();
    const { pathname, search } = window.location;
    window.pageWords(pathname + search)
      .then((words) => window.pageBecome(words, { scroll: (window.history.state || {}).scroll || 0 }))
      .then((done) => done || reload(), reload);
  });

  [window, document, navigator.serviceWorker].filter(Boolean).forEach((target) => {
    const listen = target.addEventListener.bind(target);
    target.addEventListener = (type, job, options) => {
      heard.push([target, type, job, options]);
      listen(type, job, options);
    };
  });

  const KEPT_FOR = 5 * 60 * 1000; // as long as the service worker shows a kept page

  // Workout pages kept earlier today are as good as new: outbox.js knows everything that's happened since.
  async function workoutWords(address) {
    for (const name of (await caches.keys()).filter((each) => each.startsWith("kept-"))) {
      const kept = await (await caches.open(name)).match(address);
      const words = kept ? await kept.text() : "";
      const { today, user } = document.documentElement.dataset;
      if (words.includes(`data-today="${today}" data-user="${user}"`)) return words;
    }
    return "";
  }

  // A page as the service worker has it, or from the server.
  window.pageWords = async (address) => {
    if ("caches" in window) {
      if (/^\/today\?(.*&)?lift=/.test(address) && !/[?&](pair|solo|weight)=/.test(address)) {
        const words = await workoutWords(address);
        if (words) return words;
      }
      const names = (await caches.keys()).filter((name) => name.startsWith("pages-"));
      for (const name of names) {
        const kept = await (await caches.open(name)).match(address);
        if (kept && Date.now() - Number(kept.headers.get("X-Kept-At")) < KEPT_FOR) return kept.text();
      }
    }
    const response = await fetch(address, { credentials: "same-origin", redirect: "error", headers: { "X-Preload": "1" } });
    return response.ok ? response.text() : "";
  };

  // The app's own files. If they differ, the app has been updated and the browser should open the page.
  const files = (page) => [...page.head.querySelectorAll('link[rel="stylesheet"], script[src]')]
    .map((each) => each.getAttribute("href") || each.getAttribute("src")).join();

  function letGo() {
    window.dispatchEvent(new PageTransitionEvent("pagehide", { persisted: false }));
    window.workoutSend = null;
    window.restBegan = null;
    heard.forEach(([target, type, job, options]) => target.removeEventListener(type, job, options));
    heard = [];
    const last = window.setTimeout(() => {}, 0);
    for (let id = 1; id <= last; id += 1) window.clearTimeout(id); // intervals too: they share their numbers
    const frame = window.requestAnimationFrame(() => {});
    for (let id = Math.max(1, frame - 500); id <= frame; id += 1) window.cancelAnimationFrame(id);
  }

  const run = (script) => new Promise((done) => {
    const fresh = document.createElement("script");
    [...script.attributes].forEach(({ name, value }) => fresh.setAttribute(name, value));
    fresh.async = false; // in their order
    fresh.onload = done;
    fresh.onerror = done;
    script.replaceWith(fresh);
  });

  const soon = (jobs, most) => Promise.race([Promise.all(jobs), new Promise((done) => { window.setTimeout(done, most); })]);

  /*
    `address` is for a page you haven't been to yet, which gets its own step in the history. `cover` stays on
    top until the page under it is finished. `fresh` is for a page you just saved something on, which hasn't been
    seen yet, so its entrances play. Says false, and changes nothing, if the browser should open it.
  */
  window.pageBecome = async (words, { address = "", cover = null, scroll = 0, fresh = false } = {}) => {
    const page = new DOMParser().parseFromString(words, "text/html");
    const scripts = [...page.body.querySelectorAll("script[src]")];
    if (!page.getElementById("main") || files(page) !== files(document) || scripts.some((each) => each.type === "module")) return false;
    turn += 1;
    const mine = turn;
    letGo();
    const root = document.documentElement;
    window.pageFrom = window.location.href;
    if (address) {
      window.history.replaceState({ ...window.history.state, scroll: window.scrollY }, "");
      const same = new URL(address, window.location.href).pathname === window.location.pathname;
      window.history[same ? "replaceState" : "pushState"](null, "", address); // logging five sets isn't five steps back
    }
    shown = window.location.pathname;
    document.title = page.title;
    root.dataset.today = page.documentElement.dataset.today;
    root.className = fresh ? "" : "has-arrived";
    document.body.className = page.body.className;
    [...document.body.childNodes].forEach((each) => each !== cover && each.remove());
    const parts = document.createDocumentFragment();
    parts.append(...document.adoptNode(page.body).childNodes);
    document.body.prepend(parts);
    if (window.liveWorkout.check()) return true;
    window.scrollTo(0, scroll);
    await soon(scripts.map(run), 3000);
    if (mine !== turn) return true;
    window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: false }));
    const main = document.getElementById("main");
    main.focus({ preventScroll: true });
    // Its entrances were seen as it slid in.
    if (!fresh) document.getAnimations().forEach((each) => {
      const { target } = each.effect;
      if (main.contains(target) && each.effect.getComputedTiming().endTime !== Infinity) each.finish();
    });
    const near = [...document.images].filter((each) => each.src && each.getBoundingClientRect().top < window.innerHeight && each.offsetWidth);
    await soon(near.map((each) => each.decode().catch(() => {})), 250);
    if (cover) cover.remove();
    return true;
  };
})();
