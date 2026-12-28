/*
  Setting up a training day: tapping a muscle shows its exercises, with the usual ones ticked, and
  exercises you add yourself join the list. Without this script every muscle's exercises are shown.
*/
(() => {
  "use strict";

  const form = document.querySelector("[data-plan-form]");
  if (!form) return;
  const parts = [...form.querySelectorAll("[data-plan-part]")];
  const groups = new Map([...form.querySelectorAll("[data-plan-group]")].map((group) => [group.dataset.planGroup, group]));
  const hint = form.querySelector("[data-plan-hint]");
  const extras = form.querySelector("[data-plan-extras]");
  const extra = form.querySelector("[data-plan-extra]");
  const key = (text) => text.trim().split(/\s+/).join(" ").toLowerCase();
  const boxes = (group) => [...group.querySelectorAll("input[type=checkbox]")];

  function show() {
    parts.forEach((part) => {
      const group = groups.get(part.value);
      group.hidden = !part.checked;
      group.disabled = !part.checked; // so hidden exercises aren't sent
    });
    hint.hidden = parts.some((part) => part.checked);
  }

  parts.forEach((part) => {
    part.addEventListener("change", () => {
      const group = groups.get(part.value);
      if (part.checked && !boxes(group).some((box) => box.checked)) {
        boxes(group).slice(0, Number(group.dataset.usual)).forEach((box) => {
          box.checked = true;
        });
      }
      show();
    });
  });

  // An exercise you type or pick is ticked if it's listed, and added if it isn't.
  function add() {
    const name = extra.value.trim();
    if (!name) return;
    extra.value = "";
    const listed = [...form.querySelectorAll('input[name="exercise"]')].find((box) => key(box.value) === key(name) && !box.closest("fieldset[hidden]"));
    if (listed) {
      listed.checked = true;
      listed.closest(".plan-pick").scrollIntoView({ block: "nearest" });
      return;
    }
    const row = document.createElement("label");
    row.className = "plan-pick";
    const box = document.createElement("input");
    box.className = "plan-pick__input";
    box.type = "checkbox";
    box.name = "exercise";
    box.value = name;
    box.checked = true;
    const blank = document.createElement("span");
    blank.className = "plan-pick__pic";
    const words = document.createElement("span");
    words.className = "plan-pick__name";
    words.textContent = name;
    const tick = document.createElement("span");
    tick.className = "plan-pick__tick";
    tick.setAttribute("aria-hidden", "true");
    const other = form.querySelector(".plan-pick__tick");
    if (other) tick.innerHTML = other.innerHTML;
    row.append(box, blank, words, tick);
    extras.append(row);
  }
  extra.addEventListener("change", () => window.setTimeout(add, 0));
  extra.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.defaultPrevented) return;
    event.preventDefault(); // adds it rather than saving the day
    add();
  });

  show();
})();
