/*
  The workout screen: the big weight and reps dials, and the plates to load. Also the length of your
  cycle, and the sheet that slides up to add an exercise to a workout. Without this script the numbers
  can still be typed in, and "Add to workout" opens its own page.
*/
(() => {
  "use strict";

  const PLATES = [25, 20, 15, 10, 5, 2.5, 1.25, 0.5];
  const BAR = 20;
  const tidy = (number) => String(Math.round(number * 1000) / 1000);

  // Must match bar_caption() in formatting.py.
  function loading(weight) {
    if (!(weight > 0)) return "";
    if (weight < BAR) return `Lighter than the ${BAR} kg bar.`;
    let left = (weight - BAR) / 2;
    const used = [];
    PLATES.forEach((plate) => {
      while (left >= plate - 0.001) {
        used.push(plate);
        left -= plate;
      }
    });
    const words = used.length ? `Each side: ${used.join(" + ")} kg` : `Just the ${BAR} kg bar`;
    const loaded = BAR + 2 * used.reduce((sum, plate) => sum + plate, 0);
    return Math.abs(loaded - weight) > 0.001 ? `${words} (nearest load ${tidy(loaded)} kg).` : `${words}.`;
  }

  document.querySelectorAll("[data-dial]").forEach((dial) => {
    const input = dial.querySelector("input");
    const by = Number(dial.dataset.by);
    const move = (way) => {
      const now = Number(input.value);
      const least = Number(input.min);
      const next = input.value === "" ? Number(dial.dataset.start) : now + way * by;
      input.value = tidy(Math.min(Number(input.max), Math.max(least, next)));
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.classList.remove("is-up", "is-down");
      void input.offsetWidth; // so the little jump plays again
      input.classList.add(way > 0 ? "is-up" : "is-down");
    };
    dial.querySelectorAll("[data-dial-step]").forEach((button) => {
      const way = Number(button.dataset.dialStep);
      let wait = 0;
      let repeat = 0;
      const stop = () => {
        window.clearTimeout(wait);
        window.clearInterval(repeat);
      };
      button.addEventListener("click", (event) => {
        if (event.detail === 0 || !button.dataset.held) move(way);
        delete button.dataset.held;
      });
      // Holding it down keeps going.
      button.addEventListener("pointerdown", () => {
        stop();
        delete button.dataset.held;
        wait = window.setTimeout(() => {
          button.dataset.held = "1";
          repeat = window.setInterval(() => move(way), 90);
        }, 450);
      });
      ["pointerup", "pointerleave", "pointercancel"].forEach((name) => button.addEventListener(name, stop));
      button.addEventListener("contextmenu", (event) => event.preventDefault());
    });
    input.addEventListener("focus", () => input.select());
  });

  const plates = document.querySelector("[data-plates]");
  if (plates) {
    const weight = document.getElementById("weight");
    weight.addEventListener("input", () => {
      plates.textContent = loading(Number(weight.value));
    });
  }

  // "Warm up first" and "How many sets?" show one at a time.
  const asks = [...document.querySelectorAll("[data-ask]")];
  asks.forEach((ask) => ask.addEventListener("change", () => {
    asks.forEach((other) => {
      if (other !== ask) other.checked = false;
    });
  }));

  // How long the cycle is.
  const cycle = document.querySelector("[data-cycle]");
  if (cycle) {
    const length = document.getElementById("length");
    const dots = cycle.querySelector("[data-cycle-dots]");
    const picks = cycle.querySelector("[data-cycle-picks]");
    const words = cycle.querySelector("[data-cycle-words]");
    const lost = cycle.querySelector("[data-cycle-lost]");
    const show = () => {
      const days = Math.min(Number(length.max), Math.max(0, Number(length.value) || 0));
      while (dots.children.length > days) dots.lastElementChild.remove();
      while (dots.children.length < days) dots.append(document.createElement("span"));
      picks.querySelectorAll("button").forEach((button) => button.setAttribute("aria-pressed", String(Number(button.value) === days)));
      words.textContent = days === 7 ? "The same days every week" : "Day 1 falls on a different weekday each time";
      if (lost) lost.hidden = days >= Number(cycle.dataset.used);
    };
    picks.hidden = false;
    picks.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      length.value = button.value;
      show();
    });
    length.addEventListener("input", show);
  }

  // Sheets that slide up from the bottom.
  document.querySelectorAll("[data-sheet]").forEach((link) => {
    const sheet = document.getElementById(link.dataset.sheet);
    if (!sheet || typeof sheet.showModal !== "function") return;
    link.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      sheet.showModal();
    });
    sheet.addEventListener("click", (event) => {
      if (event.target === sheet) sheet.close();
    });
  });
})();
