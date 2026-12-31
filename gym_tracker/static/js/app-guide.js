/*
  "Get the app": a practice phone that shows each tap for adding the app to your home screen. The next
  thing to tap glows, and "Show me" taps it all for you. Without this script the written steps are there.
*/
(() => {
  "use strict";

  const guide = document.querySelector("[data-guide]");
  if (!guide) return;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const tabs = [...guide.querySelectorAll("[data-guide-tab]")];
  const demos = [...guide.querySelectorAll("[data-demo]")];
  const words = guide.querySelector("[data-guide-words]");
  const count = guide.querySelector("[data-guide-count]");
  const show = guide.querySelector("[data-guide-show]");
  const again = guide.querySelector("[data-guide-again]");
  let demo = null;
  let step = 0;
  let timers = [];

  const hits = () => [...demo.querySelectorAll("[data-hit]")];
  const later = (work, wait) => timers.push(window.setTimeout(work, wait));
  const stop = () => {
    timers.forEach((timer) => window.clearTimeout(timer));
    timers = [];
    guide.classList.remove("is-showing");
  };

  function draw() {
    const all = hits();
    const done = step >= all.length;
    demo.querySelectorAll("[data-from]").forEach((layer) => {
      layer.hidden = step < Number(layer.dataset.from) || step > Number(layer.dataset.to || layer.dataset.from);
    });
    all.forEach((hit, at) => {
      hit.classList.toggle("is-next", at === step);
      hit.tabIndex = at === step ? 0 : -1;
    });
    words.textContent = done ? demo.dataset.done : all[step].dataset.say;
    count.textContent = done ? "That's it" : `Step ${step + 1} of ${all.length}`;
    show.hidden = done;
    again.hidden = !done;
    if (done) {
      later(() => {
        const icon = demo.querySelector("[data-landed]").getBoundingClientRect();
        if (window.GymTracker) window.GymTracker.celebrate({ x: icon.left + icon.width / 2, y: icon.top + icon.height / 2 });
        if (navigator.vibrate) navigator.vibrate([30, 60, 90]);
      }, calm ? 0 : 520);
    }
  }

  function pick(name) {
    stop();
    tabs.forEach((tab) => tab.setAttribute("aria-pressed", String(tab.dataset.guideTab === name)));
    demos.forEach((each) => {
      each.hidden = each.dataset.demo !== name;
      if (!each.hidden) demo = each;
    });
    step = 0;
    draw();
  }

  tabs.forEach((tab) => tab.addEventListener("click", () => pick(tab.dataset.guideTab)));
  demos.forEach((each) => each.addEventListener("click", (event) => {
    const hit = event.target.closest("[data-hit]");
    if (hit && hits().indexOf(hit) === step) {
      const focused = document.activeElement === hit;
      if (event.isTrusted) stop();
      step += 1;
      draw();
      const next = hits()[step];
      if (focused && next) next.focus({ preventScroll: true });
    } else if (step < hits().length) {
      const next = hits()[step];
      next.classList.remove("is-missed");
      void next.offsetWidth; // so it plays again
      next.classList.add("is-missed");
    }
  }));

  // Taps through it like a video.
  show.addEventListener("click", () => {
    stop();
    guide.classList.add("is-showing");
    const left = hits().slice(step);
    left.forEach((hit, at) => {
      later(() => hit.classList.add("is-tapped"), 900 + at * 1700);
      later(() => {
        hit.classList.remove("is-tapped");
        hit.click();
        if (at === left.length - 1) guide.classList.remove("is-showing");
      }, 1300 + at * 1700);
    });
  });
  again.addEventListener("click", () => {
    step = 0;
    stop();
    draw();
    words.focus({ preventScroll: true });
  });

  const ua = navigator.userAgent;
  const ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  guide.hidden = false;
  guide.parentElement.querySelector("[data-guide-steps]").open = false;
  pick(ios ? "ios" : /Android/.test(ua) ? "android" : "desktop");
})();
