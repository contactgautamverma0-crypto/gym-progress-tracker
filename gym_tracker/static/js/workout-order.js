/*
  Doing today's exercises in another order. Tap Reorder and drag them by their handles, or just hold one and slide.
  It counts for today, and a tap keeps it in the plan. It goes through outbox.js like everything else in a workout,
  so it needs no signal, and a page kept from before it is put in the new order when it opens.
*/
(() => {
  "use strict";

  const list = document.querySelector("[data-order]");
  if (!list || !window.dragList || !window.outbox) return;
  const rows = () => [...list.querySelectorAll("[data-exercise]")];
  const key = (name) => name.trim().toLowerCase();
  const day = list.dataset.orderDay;
  const page = list.closest(".wk");

  // The bar at the top, which swiping goes by too.
  function segments(names) {
    const bar = document.querySelector(".wk-segs");
    if (!bar) return;
    const place = (stop) => names.indexOf(key(stop.dataset.stop));
    const stops = [...bar.querySelectorAll("[data-stop]")].sort((a, b) => place(a) - place(b));
    bar.append(...stops);
    const at = stops.findIndex((stop) => stop.hasAttribute("aria-current"));
    stops.forEach((stop, index) => {
      const side = index === at - 1 ? -1 : index === at + 1 ? 1 : 0;
      if (side) stop.dataset.beside = side;
      else delete stop.dataset.beside;
      stop.setAttribute("aria-label", `${{ "-1": "Exercise before: ", 1: "Next exercise: " }[side] || ""}${stop.dataset.stop}`);
    });
  }

  function settle() {
    const names = rows().map((row) => key(row.dataset.exercise));
    segments(names);
    // Starting goes to whichever's first now.
    const start = page.querySelector(".wk-start__go");
    const first = rows().map((row) => row.querySelector("a")).find((link) => !link.matches(".is-done, .is-skipped"));
    if (start && first) start.href = first.href;
    window.dispatchEvent(new Event("reordered"));
  }

  // Moved since this page was made.
  const have = new Set(list.dataset.orderHave.split(" "));
  const late = window.outbox.of(day).filter((each) => each.what === "order" && !have.has(each.key)).pop();
  if (late) {
    const place = (row) => {
      const at = late.order.indexOf(key(row.dataset.exercise));
      return at < 0 ? late.order.length : at;
    };
    const first = list.firstElementChild;
    const marker = document.createElement("li");
    first.before(marker);
    marker.before(...rows().sort((a, b) => place(a) - place(b)));
    marker.remove();
    settle();
  }

  // ---------- Moving them ----------

  const open = document.querySelector("[data-order-open]");
  if (!open) return;
  const say = document.querySelector("[data-order-say]");
  const keep = say.querySelector("[data-order-keep]");
  const token = document.querySelector("#change");
  open.hidden = false;

  function save(forGood) {
    const names = rows().map((row) => row.dataset.exercise);
    const fields = [...new FormData(token)].filter(([name]) => !["csrf_token", "on", "back"].includes(name));
    window.outbox.add({
      what: "order",
      url: list.dataset.order,
      day,
      order: names.map(key),
      fields: [...fields, ["on", day], ...names.map((name) => ["order", name]), ...(forGood ? [["keep", "1"]] : [])],
    });
  }

  function turn(on) {
    list.classList.toggle("is-ordering", on);
    open.setAttribute("aria-pressed", String(on));
    open.querySelector("[data-order-words]").textContent = on ? "Done" : "Reorder";
    list.querySelectorAll("details[open]").forEach((each) => { each.open = false; });
  }
  open.addEventListener("click", () => turn(!list.classList.contains("is-ordering")));
  // From the menu at the top of a workout.
  page.querySelectorAll("[data-order-go]").forEach((link) => link.addEventListener("click", (event) => {
    event.preventDefault();
    link.closest("details").open = false;
    turn(true);
    window.setTimeout(() => page.querySelector("#workout-list").scrollIntoView({ block: "start" }), 50);
  }));

  // While they're being moved, a tap doesn't open one.
  list.addEventListener("click", (event) => {
    if (!list.classList.contains("is-ordering") || !event.target.closest("[data-exercise] a")) return;
    event.preventDefault();
    event.stopPropagation();
  }, true);

  window.dragList(list, {
    rows,
    canLift: (target) => !target.closest(".wk-change"),
    dropped: () => {
      list.classList.add("is-still"); // they've come in already
      settle();
      save(false);
      say.hidden = false;
      if (keep) keep.hidden = false;
      say.querySelector("span").textContent = say.dataset.usual || say.querySelector("span").textContent;
    },
  });
  say.dataset.usual = say.querySelector("span").textContent;
  if (keep) {
    keep.addEventListener("click", () => {
      save(true);
      say.querySelector("span").textContent = `Saved for ${keep.textContent.replace("Keep it ", "")}.`;
      keep.hidden = true;
    });
  }
})();
