/*
  A small tick you can feel on [data-tick] buttons. Android has a vibration API. iPhones don't, but they
  tick when your finger flips a switch, so there a see-through switch covers the button and passes the tap on.
  Anywhere else this does nothing. Apple only allows it for real taps, so nothing else can tick on an iPhone.
*/
(() => {
  "use strict";

  const buttons = document.querySelectorAll("button[data-tick]");
  if (navigator.vibrate) {
    buttons.forEach((button) => button.addEventListener("click", () => navigator.vibrate(12)));
    return;
  }
  if (!("switch" in HTMLInputElement.prototype) || !navigator.maxTouchPoints) return;
  buttons.forEach((button) => {
    const box = document.createElement("span");
    const flip = document.createElement("input");
    box.className = "tick";
    flip.type = "checkbox";
    flip.className = "tick__switch";
    flip.tabIndex = -1;
    flip.autocomplete = "off";
    flip.setAttribute("switch", "");
    flip.setAttribute("aria-hidden", "true"); // screen readers use the button underneath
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
})();
