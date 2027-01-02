/*
  Filters that open a list. On phones the list slides up from the bottom, on bigger screens it drops down.
  A list you pick one thing from closes when you do; others have a button. Without this script they're
  ordinary lists that open in the page.
*/
(() => {
  "use strict";

  const drops = [...document.querySelectorAll("[data-drop]")];
  drops.forEach((drop) => {
    const head = drop.querySelector("summary");
    const close = () => {
      if (!drop.open) return;
      drop.open = false;
      head.focus({ preventScroll: true });
    };
    drop.classList.add("is-live");
    drop.querySelectorAll("[data-drop-close]").forEach((button) => {
      button.hidden = false;
    });
    // What's ticked is spelled out on the filter itself.
    const boxes = [...drop.querySelectorAll('input[type="checkbox"]')];
    drop.addEventListener("change", () => {
      const names = boxes.filter((box) => box.checked && !box.closest("label").hidden)
        .map((box) => (box.closest("label").querySelector(".drop__name") || box).textContent);
      const value = drop.querySelector("[data-drop-value]");
      if (value) value.textContent = names.join(", ") || drop.dataset.dropEmpty;
    });
    drop.addEventListener("toggle", () => {
      document.body.classList.toggle("has-drop", drops.some((each) => each.open));
      if (!drop.open) return;
      drops.forEach((other) => {
        if (other !== drop) other.open = false;
      });
      const on = drop.querySelector('[aria-current="true"], [aria-pressed="true"]');
      if (on) on.scrollIntoView({ block: "nearest" });
    });
    drop.addEventListener("click", (event) => {
      const outside = event.target.matches("[data-drop-panel]");
      const picked = !("dropMany" in drop.dataset) && event.target.closest(".drop__option");
      if (outside || picked || event.target.closest("[data-drop-close]")) close();
    });
    drop.addEventListener("keydown", (event) => {
      if (event.key === "Escape") close();
    });
  });
  document.addEventListener("click", (event) => {
    drops.forEach((drop) => {
      if (drop.open && !drop.contains(event.target)) drop.open = false;
    });
  });
})();
