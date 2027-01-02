/*
  Moving a workout to another day, with drag-list.js. The names of the days stay where they are and the workouts
  move between them. Each move is saved straight away.
*/
(() => {
  "use strict";

  const list = document.querySelector("[data-week]");
  if (!list || !window.dragList) return;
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

  rows().forEach((row) => {
    row.querySelector("[data-grip]").hidden = false;
    row.classList.add("has-grip");
  });
  window.dragList(list, { rows, moving: relabel, dropped: save });
})();
