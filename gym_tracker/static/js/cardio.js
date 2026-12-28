/*
  The cardio form: + and - buttons, and what follows from the numbers as you fill them in,
  like the distance from a treadmill's speed. gym_tracker/cardio.py works out the same after saving.
*/
(() => {
  "use strict";
  const form = document.querySelector("[data-cardio-form]");
  if (!form) return;
  const result = form.querySelector("[data-cardio-result]");

  const read = (name) => {
    const input = form.elements[name];
    const number = input ? Number.parseFloat(input.value) : NaN;
    return number > 0 && number <= Number(input.max) ? number : 0;
  };

  const paced = (minutes, parts) => {
    const seconds = Math.round((minutes * 60) / parts);
    return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  };

  const WORK_OUT = {
    distance(minutes) {
      const km = (read("speed") * minutes) / 60;
      return km ? `That's about ${Math.round(km * 10) / 10} km.` : "";
    },
    pace(minutes) {
      return read("km") ? `That's ${paced(minutes, read("km"))} per km.` : "";
    },
    speed(minutes) {
      return read("km") ? `That's ${Math.round((read("km") / minutes) * 600) / 10} km/h on average.` : "";
    },
    split(minutes) {
      return read("metres") ? `That's ${paced(minutes, read("metres") / 500)} per 500 m.` : "";
    },
  };

  function update() {
    const minutes = read("minutes");
    const work = WORK_OUT[form.dataset.worksOut];
    if (result && work) result.textContent = minutes ? work(minutes) : "";
  }

  // The next multiple up or down, so 22 minutes goes to 25 and then 30.
  function next(input, up) {
    const by = Number(input.dataset.by);
    const now = Number.parseFloat(input.value);
    const least = Number(input.min);
    const most = Number(input.max);
    if (Number.isNaN(now)) return up ? Number(input.dataset.start) : null;
    const steps = now / by;
    const to = (up ? Math.floor(steps + 1e-9) + 1 : Math.ceil(steps - 1e-9) - 1) * by;
    const kept = Math.min(most, Math.max(least, to));
    return kept === now ? null : Math.round(kept * 100) / 100;
  }

  form.querySelectorAll("[data-stepper]").forEach((stepper) => {
    const input = stepper.querySelector("input");
    stepper.addEventListener("click", (event) => {
      const button = event.target.closest("[data-step]");
      if (!button) return;
      const value = next(input, button.dataset.step === "up");
      if (value === null) return;
      input.value = String(value);
      update();
    });
  });

  form.addEventListener("input", update);
  update();
})();
