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
