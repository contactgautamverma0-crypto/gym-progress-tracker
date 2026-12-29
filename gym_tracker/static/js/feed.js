/*
  Reactions and the three-dot menus on stories and posts. Without this, both still work: a reaction
  sends the form and opens the post.
*/
(() => {
  "use strict";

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
