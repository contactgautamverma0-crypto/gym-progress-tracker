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

  // The plates on one side, biggest first.
  function loaded(weight) {
    let left = (weight - BAR) / 2;
    const used = [];
    PLATES.forEach((plate) => {
      while (left >= plate - 0.001) {
        used.push(plate);
        left -= plate;
      }
    });
    return used;
  }

  // Must match bar_caption() in formatting.py.
  function loading(weight) {
    if (!(weight > 0)) return "";
    if (weight < BAR) return `Lighter than the ${BAR} kg bar.`;
    const used = loaded(weight);
    const words = used.length ? `Each side: ${used.join(" + ")} kg` : `Just the ${BAR} kg bar`;
    const total = BAR + 2 * used.reduce((sum, plate) => sum + plate, 0);
    return Math.abs(total - weight) > 0.001 ? `${words} (nearest load ${tidy(total)} kg).` : `${words}.`;
  }

  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // The digits that change roll over, on top of the real number box.
  function roll(input, before, after, way) {
    const old = input.parentElement.querySelector(".roll");
    if (old) old.remove();
    if (calm || !before || document.activeElement === input) return;
    const cover = document.createElement("span");
    cover.className = `dial__input roll${way > 0 ? "" : " roll--down"}`;
    cover.setAttribute("aria-hidden", "true");
    const was = before.padStart(after.length, " ").slice(-after.length);
    [...after].forEach((digit, at) => {
      const place = document.createElement("span");
      place.textContent = digit;
      if (was[at] !== digit) {
        place.className = "roll__digit";
        place.dataset.was = was[at].trim();
      }
      cover.append(place);
    });
    input.classList.add("is-rolling");
    input.after(cover);
    window.setTimeout(() => {
      if (!cover.isConnected) return;
      cover.remove();
      input.classList.remove("is-rolling");
    }, 300);
  }

  document.querySelectorAll("[data-dial]").forEach((dial) => {
    const input = dial.querySelector("input");
    const by = Number(dial.dataset.by);
    const move = (way) => {
      const before = input.value;
      const now = Number(input.value);
      const least = Number(input.min);
      const next = input.value === "" ? Number(dial.dataset.start) : now + way * by;
      input.value = tidy(Math.min(Number(input.max), Math.max(least, next)));
      input.dispatchEvent(new Event("input", { bubbles: true }));
      if (input.value !== before) roll(input, before, input.value, way);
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

  // One side of the bar. Plates slide on from the end, and off again.
  function drawBar(caption) {
    const SIZES = { 25: [60, 11], 20: [60, 10], 15: [52, 9], 10: [44, 8], 5: [34, 7], 2.5: [28, 6], 1.25: [23, 5], 0.5: [19, 4] };
    const make = (name, box) => {
      const part = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      part.setAttribute("class", name);
      ["x", "y", "width", "height", "rx"].forEach((key, at) => part.setAttribute(key, box[at]));
      return part;
    };
    const picture = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    picture.setAttribute("viewBox", "0 0 260 64");
    picture.setAttribute("class", "wk__bar");
    picture.setAttribute("aria-hidden", "true");
    picture.append(make("wk__steel", [0, 29.5, 60, 5, 1]), make("wk__collar", [58, 24, 7, 16, 2]), make("wk__steel", [65, 27, 191, 10, 3]));
    caption.before(picture);
    let on = [];
    let drawn = false;
    return (weight) => {
      const want = weight > BAR ? loaded(weight) : [];
      let same = 0;
      while (same < on.length && same < want.length && on[same].plate === want[same]) same += 1;
      on.splice(same).forEach(({ part }) => {
        part.classList.add("is-off");
        window.setTimeout(() => part.remove(), 300);
      });
      let x = 67 + on.reduce((sum, { plate }) => sum + SIZES[plate][1] + 1.5, 0);
      want.slice(same).forEach((plate, at) => {
        const [height, width] = SIZES[plate];
        const part = make(`wk__plate wk__plate--${String(plate).replace(".", "-")}`, [x, 32 - height / 2, width, height, 2]);
        if (!drawn) part.classList.add("is-still");
        part.style.animationDelay = `${at * 80}ms`;
        picture.append(part);
        on.push({ plate, part });
        x += width + 1.5;
      });
      drawn = true;
    };
  }

  const plates = document.querySelector("[data-plates]");
  if (plates) {
    const weight = document.getElementById("weight");
    const bar = drawBar(plates);
    bar(Number(weight.value));
    weight.addEventListener("input", () => {
      plates.textContent = loading(Number(weight.value));
      bar(Number(weight.value));
    });
  }

  // The button turns into a tick once a set's been saved, which the next page finds out.
  const LOGGED = "spot-me-bro-logged";
  const form = document.querySelector("[data-workout]");
  const store = (value) => {
    try {
      const was = sessionStorage.getItem(LOGGED);
      if (value) sessionStorage.setItem(LOGGED, value);
      else sessionStorage.removeItem(LOGGED);
      return was;
    } catch (error) {
      return null;
    }
  };
  if (form) {
    const wrong = form.querySelector(".form-alert, .field__error");
    if (Date.now() - Number(store("") || 0) < 20000 && !wrong) form.querySelector(".wk__log").classList.add("is-logged");
    form.addEventListener("submit", (event) => {
      if (!(event.submitter && event.submitter.hasAttribute("formaction"))) store(String(Date.now()));
    });
  }

  // Sets count up at the end.
  const sum = document.querySelector("[data-count-up]");
  if (sum && !calm) {
    const all = Number(sum.textContent);
    const begin = performance.now();
    const next = (now) => {
      const part = Math.min(1, Math.max(0, (now - begin - 350) / 900));
      sum.textContent = Math.round(all * part);
      if (part < 1) window.requestAnimationFrame(next);
    };
    if (all > 1) next(begin);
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
