/*
  A small tick you can feel when you tap things.

  Android has a vibration API, so there it's simple, and saving a set feels stronger than changing tabs.
  iPhones don't. They only tick when a finger flips a switch, and always by the same amount, so there a
  see-through cover sits over each thing you can tap. Your tap flips a hidden switch, then goes on to the
  thing itself. Apple only allows it for real taps, so swiping, the rest timer and records can't tick there.

  Anywhere else this does nothing, and everything works the same without it.
*/
(() => {
  "use strict";

  const STRONG = ".wk__log, .wk-finish, .again__meal, .again__all, .live__shutter, [data-photo-keep] button";
  const TICKS = [
    ".tabbar__item, .topbar__photo, .topbar__gear, .streak-chip, .back-link, .icon-button",
    ".button, .goal-card__target, .tabs__tab, .studio-kinds__link, .days__day, .plan-row, .plan-strip",
    ".drop__head, .drop__option, .drops__toggle, .drops__more, .feat__row, .fold > summary, .dots__button, .dots__item",
    ".wk__back, .wk__count, .wk__next, .wk__swap, .wk__finish, .wk-menu__open, .wk-menu__row, .wk-list__row, .wk-extras__open, .wk-adding__open, .wk-ask__tab",
    ".rest__stop, .rest__close, .rest__set, .rest-sheet__end, .rest-sheet__own .dial__button, .rest-sheet__close, .rest-start, .stepper__button, .hero__other, .hero__next, .hero__streak",
    ".ex-row__log, .ex-row__link, .ex-section__more, .finder__wipe, .finder__clear, .add-sheet__day, .pick-card",
    ".food-actions__scan, .food-now__add, .food-hit__link, .food-week__move, .usual__add, .meal__add, .idea__add",
    ".food-line, .home-links a, .food-day, .plate__target, .link-row, .food-card__action, .person-row__name, .me-links a, .me-links button, .face-off, .switch__item, .tab, .plan-head__change, .pr-row__name",
    ".again__meal, .again__all, .wk-acts__one, .wk-bar__one, .wk-kinds__one, .wk-part__head, .wk-part__more, .wk-picks__one, .wk-two__one, .wk-row__end, .wk-segs a, .wk-undo button, .swap__one, .wk-note__open, .wk-note__save, .start__name a, .new-thing .button",
    ".plan-gift, .plan-pairs__idea, .wk-pair__pick, .plan-more a",
    ".react, .stories__link, .me__score, .me__code, .rec__link, .rec-all, .say__send, .toast__close",
    ".look, .pill, .segmented label, .studio-size__reset, .source--pic, .live__style, .live__button, .live__shutter, .photo-check, .warmup-check",
  ].join(", ");
  // The dials and Log set have their own cover (below). Files, sharing and copying need the tap itself, so
  // they're left alone, and so is a page that's only sliding in.
  const LEAVE = ".tap, [data-tick], [data-photo-share], [data-photo-save], [data-photo-copy], [data-share-go], [data-install] *, [data-app-ask-install], .invite *, .demo *, .swipe-page *, a[target], a[download]";

  const dials = document.querySelectorAll("button[data-tick]");
  if (navigator.vibrate) {
    document.addEventListener("click", (event) => {
      const tapped = event.isTrusted && event.target instanceof Element && event.target.closest(`${TICKS}, [data-tick]`);
      if (tapped && !tapped.disabled) navigator.vibrate(tapped.matches(STRONG) ? 28 : 10);
    }, { capture: true, passive: true });
    return;
  }
  if (!("switch" in HTMLInputElement.prototype) || !navigator.maxTouchPoints) return;

  const makeSwitch = (name) => {
    const flip = document.createElement("input");
    flip.type = "checkbox";
    flip.className = name;
    flip.tabIndex = -1;
    flip.autocomplete = "off";
    flip.setAttribute("switch", "");
    flip.setAttribute("aria-hidden", "true"); // screen readers use the button underneath
    return flip;
  };

  // ---------- The dials and Log set: the switch itself is on top ----------

  dials.forEach((button) => {
    const box = document.createElement("span");
    const flip = makeSwitch("tick__switch");
    box.className = "tick";
    button.before(box);
    box.append(button, flip);
    // The dials watch for a finger held down.
    ["pointerdown", "pointerup", "pointerleave", "pointercancel"].forEach((name) => {
      flip.addEventListener(name, () => button.dispatchEvent(new PointerEvent(name)));
    });
    flip.addEventListener("change", (event) => {
      event.stopPropagation();
      if (button.dataset.held) delete button.dataset.held;
      else button.click();
    });
  });

  // ---------- Everything else: a label for one hidden switch ----------

  // A label lets you scroll and swipe from on top of it, which a switch might not.
  const flip = makeSwitch("tap-switch");
  flip.id = "tap-switch";
  document.body.append(flip);
  let tapped = null;

  function pass() {
    const on = tapped;
    tapped = null;
    if (on && on.isConnected) on.click();
  }
  flip.addEventListener("click", (event) => event.stopPropagation());
  flip.addEventListener("change", (event) => {
    event.stopPropagation();
    pass();
  });

  function cover(host) {
    if (host.matches(LEAVE) || host.querySelector(":scope > .tap, input[type=file]")) return;
    const label = document.createElement("label");
    label.className = "tap";
    label.htmlFor = flip.id;
    label.setAttribute("aria-hidden", "true");
    label.addEventListener("click", (event) => {
      event.stopPropagation(); // the thing itself gets a click of its own
      tapped = host;
      // An open sheet switches off everything behind it, so the switch goes in there too.
      const place = host.closest("dialog[open]") || document.body;
      if (flip.parentNode !== place) place.append(flip);
      window.setTimeout(pass, 0); // in case the switch didn't flip
    });
    host.classList.add("has-tap");
    host.append(label);
  }

  const coverAll = () => document.querySelectorAll(TICKS).forEach(cover);
  coverAll();

  // Filters, search results and tabs come and go.
  let frame = 0;
  const watch = new MutationObserver(() => {
    if (!frame) {
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        coverAll();
      });
    }
  });
  const start = () => watch.observe(document.body, { childList: true, subtree: true });
  start();
  window.addEventListener("pagehide", () => watch.disconnect());
  window.addEventListener("pageshow", (event) => event.persisted && start());
})();
