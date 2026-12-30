/*
  Dragging a workout to another day. The names of the days stay where they are and the workouts move
  between them. Arrow keys on a handle do the same. Each move is saved straight away.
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
  function relabel() {
    rows().forEach((row, at) => {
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

  function startDrag(event, row, grip) {
    if (event.button) return;
    event.preventDefault();
    grip.setPointerCapture(event.pointerId);
    const hold = event.clientY - row.getBoundingClientRect().top; // where on the row it was picked up
    let finger = event.clientY;
    let running = true;
    row.classList.add("is-moving");

    const place = () => {
      row.style.transform = "";
      row.style.transform = `translateY(${finger - hold - row.getBoundingClientRect().top}px)`;
    };

    function step() {
      if (!running) return;
      // Near the top or bottom of the screen, the page scrolls along.
      const edge = 110;
      const past = finger < edge ? finger - edge : Math.max(0, finger - (window.innerHeight - edge - 40));
      if (past) window.scrollBy({ top: past / 9, behavior: "instant" });
      place();
      const box = row.getBoundingClientRect();
      const before = row.previousElementSibling;
      const after = row.nextElementSibling;
      const middle = (each) => each.getBoundingClientRect().top + each.offsetHeight / 2;
      if (before && box.top < middle(before)) before.before(row);
      else if (after && box.bottom > middle(after)) after.after(row);
      else return void requestAnimationFrame(step);
      relabel();
      place();
      requestAnimationFrame(step);
    }

    const move = (next) => {
      finger = next.clientY;
    };
    const drop = () => {
      running = false;
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", drop);
      document.removeEventListener("pointercancel", drop);
      row.style.transform = "";
      row.classList.remove("is-moving");
      save(row);
    };
    // On the page rather than the handle: moving the row in the list lets go of the handle's pointer.
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", drop);
    document.addEventListener("pointercancel", drop);
    requestAnimationFrame(step);
  }

  rows().forEach((row) => {
    const grip = row.querySelector("[data-grip]");
    grip.hidden = false;
    row.classList.add("has-grip");
    grip.addEventListener("pointerdown", (event) => startDrag(event, row, grip));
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
