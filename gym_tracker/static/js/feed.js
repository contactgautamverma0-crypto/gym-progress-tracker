/*
  Reactions and the three-dot menus on stories and posts. Without this, both still work: a reaction
  sends the form and opens the post.
*/
(() => {
  "use strict";

  // A few of the same picture fly up out of the one you tapped.
  function burst(button) {
    const picture = button.querySelector("svg, img, [aria-hidden]");
    if (!picture || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const box = picture.getBoundingClientRect();
    for (let number = 0; number < 7; number += 1) {
      const bit = document.createElement("span");
      bit.className = "burst";
      bit.setAttribute("aria-hidden", "true");
      bit.style.left = `${box.left}px`;
      bit.style.top = `${box.top}px`;
      bit.style.fontSize = `${box.height * 0.8}px`;
      bit.style.setProperty("--x", `${Math.round((Math.random() - 0.5) * 130)}px`);
      bit.style.setProperty("--y", `${Math.round(-70 - Math.random() * 110)}px`);
      bit.style.animationDelay = `${number * 35}ms`;
      bit.append(picture.cloneNode(true));
      bit.addEventListener("animationend", () => bit.remove());
      document.body.append(bit);
    }
  }

  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("[data-react]");
    const button = event.submitter;
    if (!form || !button) return;
    event.preventDefault();
    if (form.dataset.busy) return;
    form.dataset.busy = "1";
    const body = new FormData(form);
    body.set("kind", button.value);
    try {
      const response = await fetch(form.action, { method: "POST", body, headers: { Accept: "application/json" }, credentials: "same-origin" });
      if (!response.ok) throw new Error("not saved");
      const { mine, counts } = await response.json();
      form.querySelectorAll("button").forEach((each) => {
        each.setAttribute("aria-pressed", String(each.value === mine));
        each.querySelector("[data-count]").textContent = counts[each.value] || "";
      });
      if (mine) {
        button.classList.remove("is-popping");
        void button.offsetWidth; // starts the animation again
        button.classList.add("is-popping");
        burst(button);
      }
    } catch (error) {
      window.location.reload();
    }
    delete form.dataset.busy;
  });

  // One menu at a time, closed by a tap elsewhere or Escape.
  const menus = () => document.querySelectorAll("[data-dots][open]");
  document.addEventListener("click", (event) => {
    menus().forEach((menu) => {
      if (!menu.contains(event.target)) menu.open = false;
    });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    menus().forEach((menu) => {
      menu.open = false;
      menu.querySelector("summary").focus();
    });
  });
})();
