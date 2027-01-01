/*
  Moving a workout to another day: hold it anywhere and slide, or drag its handle. The names of the days stay
  where they are and the workouts move between them. Arrow keys on a handle do the same. Each move is saved
  straight away.

  Nothing changes place in the page until you let go. Phones can lose track of a finger if what it's on is moved.
*/
(() => {
  "use strict";

  const list = document.querySelector("[data-week]");
  if (!list) return;
  const status = document.querySelector("[data-week-status]");
  const rows = () => [...list.children];
  const names = rows().map((row) => row.querySelector("[data-day-name]").innerHTML);
  const whens = rows().map((row) => row.querySelector(".plan-row__when")?.textContent || "");
  const today = rows().findIndex((row) => row.querySelector(".is-today"));
  const links = rows().map((row) => row.querySelector("a").href);

  // Put the days' names back in order after the workouts have moved.
  function relabel(order = rows()) {
    order.forEach((row, at) => {
      row.querySelector("[data-day-name]").innerHTML = names[at];
      const link = row.querySelector("a");
      link.href = links[at];
      link.classList.toggle("is-today", at === today);
      let when = row.querySelector(".plan-row__when");
      if (!when && whens[at]) {
        when = document.createElement("span");
        when.className = "plan-row__when";
        row.querySelector(".plan-row__text").after(when);
      }
      if (when) when.textContent = whens[at];
    });
  }

  let saving = Promise.resolve();
  function save(row) {
    const order = rows().map((each) => each.dataset.day);
    if (order.every((was, at) => Number(was) === at)) return;
    rows().forEach((each, at) => {
      each.dataset.day = at; // the next move starts from here
    });
    const body = new URLSearchParams({ csrf_token: list.dataset.token });
    order.forEach((was) => body.append("order", was));
    saving = saving
      .then(() => fetch(list.dataset.week, { method: "POST", body, credentials: "same-origin" }))
      .then((response) => {
        if (response.status !== 204) throw new Error("not saved");
        const day = row.querySelector("[data-day-name]").textContent;
        status.textContent = `${row.querySelector(".plan-row__title").textContent} is now on ${/^\d/.test(day) ? `day ${day}` : day}.`;
      })
      .catch(() => window.location.reload()); // shows the week as it's really saved
  }

  const HOLD = 320; // milliseconds before a finger on a row picks it up, so you can still scroll
  let lifted = null; // what's being moved

  function lift(row, y) {
    const all = rows();
    const from = all.indexOf(row);
    const boxes = all.map((each) => ({ top: each.offsetTop, height: each.offsetHeight }));
    lifted = { row, all, from, to: from, boxes, finger: y, began: y + window.scrollY };
    row.classList.add("is-moving");
    list.classList.add("is-sorting");
    if (navigator.vibrate) navigator.vibrate(15);
    requestAnimationFrame(follow);
  }

  function follow() {
    if (!lifted) return;
    const { row, all, from, boxes, finger } = lifted;
    // Near the top or bottom of the screen, the page scrolls along.
    const edge = 120;
    const past = finger < edge ? finger - edge : Math.max(0, finger - (window.innerHeight - edge - 40));
    if (past) window.scrollBy({ top: past / 9, behavior: "instant" });
    const last = boxes[boxes.length - 1];
    const mine = boxes[from];
    const most = last.top + last.height - mine.top - mine.height;
    const by = Math.max(boxes[0].top - mine.top, Math.min(most, lifted.finger + window.scrollY - lifted.began));
    row.style.transform = `translateY(${by}px)`;
    const middle = (each) => each.top + each.height / 2;
    let to = from;
    while (to < all.length - 1 && mine.top + mine.height + by > middle(boxes[to + 1])) to += 1;
    while (to > 0 && mine.top + by < middle(boxes[to - 1])) to -= 1;
    if (to !== lifted.to) {
      lifted.to = to;
      all.forEach((each, at) => {
        if (at === from) return;
        const shift = at > from && at <= to ? -mine.height : at < from && at >= to ? mine.height : 0;
        each.style.transform = shift ? `translateY(${shift}px)` : "";
      });
      const order = all.filter((each) => each !== row);
      order.splice(to, 0, row);
      relabel(order);
    }
    requestAnimationFrame(follow);
  }

  function drop(keep = true) {
    if (!lifted) return;
    const { row, all, from, to } = lifted;
    lifted = null;
    list.classList.remove("is-sorting");
    row.classList.remove("is-moving");
    all.forEach((each) => { each.style.transform = ""; });
    if (keep && to > from) all[to].after(row);
    else if (keep && to < from) all[to].before(row);
    relabel();
    if (keep) save(row);
  }

  // ---------- A finger ----------

  let waiting = 0;
  let down = null;
  let moved = 0; // when a row was last put down, so letting go of it doesn't open it
  list.addEventListener("touchstart", (event) => {
    window.clearTimeout(waiting);
    if (event.touches.length > 1) {
      drop(false);
      return;
    }
    const row = event.target.closest("[data-day]");
    if (!row) return;
    const { clientX, clientY } = event.touches[0];
    down = { x: clientX, y: clientY };
    if (event.target.closest("[data-grip]")) lift(row, clientY);
    else waiting = window.setTimeout(() => lift(row, down.y), HOLD);
  }, { passive: true });
  list.addEventListener("touchmove", (event) => {
    const { clientX, clientY } = event.touches[0];
    if (lifted) {
      event.preventDefault(); // not a scroll
      event.stopPropagation(); // nor a swipe to the next page
      lifted.finger = clientY;
    } else if (down && Math.hypot(clientX - down.x, clientY - down.y) > 8) {
      window.clearTimeout(waiting);
    }
  }, { passive: false });
  ["touchend", "touchcancel"].forEach((name) => list.addEventListener(name, (event) => {
    window.clearTimeout(waiting);
    if (!lifted) return;
    if (event.cancelable) event.preventDefault();
    moved = Date.now();
    drop();
  }, { passive: false }));
  list.addEventListener("click", (event) => {
    if (Date.now() - moved > 400) return;
    event.preventDefault();
    event.stopPropagation();
  }, true);
  list.addEventListener("contextmenu", (event) => (lifted || waiting) && event.pointerType !== "mouse" && event.preventDefault());

  // ---------- A mouse ----------

  function startMouse(event, row) {
    if (event.button || event.pointerType !== "mouse") return;
    event.preventDefault();
    lift(row, event.clientY);
    const move = (next) => { if (lifted) lifted.finger = next.clientY; };
    const up = () => {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", up);
      drop();
    };
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", up);
  }

  rows().forEach((row) => {
    const grip = row.querySelector("[data-grip]");
    grip.hidden = false;
    row.classList.add("has-grip");
    row.querySelector("a").draggable = false;
    grip.addEventListener("pointerdown", (event) => startMouse(event, row));
    grip.addEventListener("keydown", (event) => {
      const up = event.key === "ArrowUp";
      if (!up && event.key !== "ArrowDown") return;
      event.preventDefault();
      const other = up ? row.previousElementSibling : row.nextElementSibling;
      if (!other) return;
      if (up) other.before(row);
      else other.after(row);
      relabel();
      grip.focus();
      save(row);
    });
  });
})();
