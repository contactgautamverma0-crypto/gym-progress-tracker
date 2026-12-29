/*
  Watching stories: each shows for a few seconds, then the next. Tap the right side to skip on and the
  left to go back. Holding down, typing, an open menu or the pause button stops the clock.
*/
(() => {
  "use strict";
  const root = document.querySelector("[data-story]");
  if (!root) return;
  const items = [...root.querySelectorAll("[data-story-item]")];
  const bars = [...root.querySelectorAll("[data-story-bar]")];
  const token = root.querySelector('input[name="csrf_token"]') || document.querySelector('input[name="csrf_token"]');
  const pauseButton = root.querySelector("[data-story-pause]");
  const back = root.querySelector("[data-story-back]");
  const on = root.querySelector("[data-story-on]");
  const LASTS = 6000;
  const HOLD = 260; // a longer press than this is holding, not a tap

  let at = Number(root.dataset.start) || 0;
  let gone = 0; // milliseconds of this one shown so far
  let before = 0;
  let held = false;
  let leaving = false;
  // Nothing moves by itself for people who've asked for less motion.
  let paused = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  document.documentElement.classList.add("has-camera");
  [pauseButton, back, on].forEach((button) => {
    button.hidden = false;
  });

  const busy = () =>
    paused || held || document.hidden || document.querySelector("dialog[open]") || items[at].querySelector("details[open]") || (document.activeElement && document.activeElement.matches("input[type=text]"));

  function saw(item) {
    if (item.dataset.told || !token) return;
    item.dataset.told = "1";
    const body = new FormData();
    body.set("csrf_token", token.value);
    fetch(item.dataset.seen, { method: "POST", body, credentials: "same-origin", keepalive: true }).catch(() => {});
  }

  function show(next) {
    at = next;
    gone = 0;
    items.forEach((item, index) => {
      item.hidden = index !== at;
    });
    bars.forEach((bar, index) => {
      bar.style.transform = `scaleX(${index < at ? 1 : 0})`;
    });
    saw(items[at]);
  }

  function leave(where) {
    if (leaving) return;
    leaving = true;
    window.location.replace(where);
  }

  function onward() {
    if (at + 1 < items.length) show(at + 1);
    else leave(root.dataset.after);
  }

  function backward() {
    show(Math.max(0, at - 1));
  }

  function tick(now) {
    const step = before ? Math.min(100, now - before) : 0;
    before = now;
    const picture = items[at].querySelector("img");
    if (!busy() && picture.complete) {
      gone += step;
      bars[at].style.transform = `scaleX(${Math.min(1, gone / LASTS)})`;
      if (gone >= LASTS) onward();
    }
    if (!leaving) window.requestAnimationFrame(tick);
  }

  function markPause() {
    pauseButton.setAttribute("aria-pressed", String(paused));
    pauseButton.classList.toggle("is-paused", paused);
  }
  pauseButton.addEventListener("click", () => {
    paused = !paused;
    markPause();
  });

  [back, on].forEach((side) => {
    let since = 0;
    side.addEventListener("pointerdown", () => {
      held = true;
      since = performance.now();
    });
    ["pointerup", "pointercancel", "pointerleave"].forEach((name) =>
      side.addEventListener(name, () => {
        held = false;
      })
    );
    side.addEventListener("contextmenu", (event) => event.preventDefault());
    side.addEventListener("click", (event) => {
      // A click from the keyboard has no press before it.
      if (event.detail && performance.now() - since > HOLD) return;
      if (side === on) onward();
      else backward();
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.target.matches("input") || document.querySelector("dialog[open]")) return;
    if (event.key === "ArrowRight") onward();
    else if (event.key === "ArrowLeft") backward();
    else if (event.key === "Escape" && !items[at].querySelector("details[open]")) leave(root.querySelector(".story__close").href);
  });

  // A reply goes without leaving the story.
  root.addEventListener("submit", async (event) => {
    const form = event.target.closest("[data-say]");
    if (!form) return;
    event.preventDefault();
    const box = form.elements.body;
    if (!box.value.trim() || form.dataset.busy) return;
    form.dataset.busy = "1";
    try {
      const response = await fetch(form.action, { method: "POST", body: new FormData(form), headers: { Accept: "application/json" }, credentials: "same-origin" });
      if (!response.ok) throw new Error("not sent");
      box.value = "";
      box.placeholder = "Sent";
      box.blur();
    } catch (error) {
      box.placeholder = "That didn't send. Try again.";
    }
    delete form.dataset.busy;
  });

  markPause();
  show(at);
  window.requestAnimationFrame(tick);
})();
