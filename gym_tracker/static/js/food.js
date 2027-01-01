/*
  The Food page moving: a meal you add again flies up to the plate, then the ring fills and the numbers count
  up from where they were. Without this script it all still works, just without the movement.
*/
(() => {
  "use strict";

  const plate = document.querySelector("[data-plate]");
  if (!plate) return;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ring = plate.querySelector(".food-ring");
  const SEEN = "spot-me-bro-plate";

  // ---------- Filling up from what it was last time you looked ----------

  const number = (words) => Number(words.replace(/[^0-9.]/g, "")) || 0;
  const counts = [...plate.querySelectorAll(".food-ring__value, .plate__left strong, .food-macro__value strong")].filter((each) => /^[0-9,.]+$/.test(each.textContent.trim()));
  const bars = [...plate.querySelectorAll(".food-macro__bar span")];
  const now = {
    day: plate.dataset.plate,
    done: Number(ring.style.getPropertyValue("--done")) || 0,
    over: plate.classList.contains("is-over"),
    counts: counts.map((each) => number(each.textContent)),
    bars: bars.map((each) => parseFloat(each.style.width) || 0),
  };
  let before = null;
  try {
    before = JSON.parse(sessionStorage.getItem(SEEN));
    sessionStorage.setItem(SEEN, JSON.stringify(now));
  } catch (error) {
    before = null; // storage can be turned off
  }
  const same = before && before.day === now.day && before.counts.length === now.counts.length && before.over === now.over;
  if (!calm && same && before.counts[0] !== now.counts[0]) {
    const begin = performance.now();
    const wait = 250;
    const LONG = 900;
    const words = counts.map((each) => each.textContent);
    const show = (part) => {
      const at = (from, to) => from + (to - from) * part;
      ring.style.setProperty("--done", at(before.done, now.done).toFixed(4));
      counts.forEach((each, index) => {
        each.textContent = part === 1 ? words[index] : Math.round(at(before.counts[index], now.counts[index])).toLocaleString("en-AU");
      });
      bars.forEach((each, index) => {
        each.style.width = `${at(before.bars[index] || 0, now.bars[index])}%`;
      });
    };
    const step = (time) => {
      const part = Math.min(1, Math.max(0, (time - begin - wait) / LONG));
      show(1 - (1 - part) ** 3);
      if (part < 1 && ring.isConnected) window.requestAnimationFrame(step);
    };
    show(0);
    window.requestAnimationFrame(step);
    if (now.counts[0] > before.counts[0]) ring.classList.add("is-fed");
  }

  // ---------- Flying up to the plate ----------

  const again = document.querySelector("[data-again]");
  if (again && !calm && typeof again.animate === "function") {
    again.addEventListener("submit", (event) => {
      const button = event.submitter;
      if (!button || again.dataset.sent) return;
      const meals = button.value === "all" ? [...again.querySelectorAll(".again__meal")] : [button];
      const end = ring.getBoundingClientRect();
      meals.forEach((meal, index) => {
        meal.classList.add("is-added");
        const picture = meal.querySelector("img");
        const from = picture.getBoundingClientRect();
        const copy = picture.cloneNode();
        copy.className = "again__fly";
        copy.alt = "";
        copy.loading = "eager";
        Object.assign(copy.style, { left: `${from.left}px`, top: `${from.top}px`, width: `${from.width}px`, height: `${from.height}px` });
        document.documentElement.append(copy); // outside the page, which is about to be replaced
        const x = end.left + end.width / 2 - from.left - from.width / 2;
        const y = end.top + end.height / 2 - from.top - from.height / 2;
        copy.animate(
          [
            { transform: "none", opacity: 1 },
            { transform: `translate(${x * 0.35}px, ${y * 0.7 - 30}px) scale(1.15)`, opacity: 1, offset: 0.55 },
            { transform: `translate(${x}px, ${y}px) scale(0.2)`, opacity: 0.2 },
          ],
          { duration: 560, delay: index * 70, easing: "cubic-bezier(0.3, 0.6, 0.3, 1)", fill: "both" },
        ).finished.catch(() => {}).then(() => copy.remove());
      });
    });
  }
})();
