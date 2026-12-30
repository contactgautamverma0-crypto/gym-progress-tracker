// The questions about you: goals that can't go together, foods your diet leaves out, and where it hurts.
(() => {
  "use strict";

  // Losing, gaining and staying at a weight pull in different directions, so ticking one unticks the others.
  const goals = document.querySelector("[data-goals]");
  const weight = ["lose", "gain", "maintain"];
  goals?.addEventListener("change", ({ target }) => {
    if (!target.checked || !weight.includes(target.value)) return;
    goals.querySelectorAll("input").forEach((box) => {
      if (box !== target && weight.includes(box.value)) box.checked = false;
    });
  });

  const diet = document.querySelector("[data-diet-form]");
  if (diet) {
    const show = () => {
      const never = (diet.querySelector('[name="diet"]:checked')?.dataset.never || "").split(" ");
      diet.querySelectorAll('[name="likes"], [name="avoids"]').forEach((box) => {
        box.closest("label").hidden = never.includes(box.value);
      });
    };
    diet.addEventListener("change", show);
    show();
  }

  const injury = document.querySelector("[data-injury-form]");
  if (injury) {
    const spots = injury.querySelector("[data-spots]");
    const show = () => { spots.hidden = !injury.querySelector("#hurts-yes").checked; };
    injury.addEventListener("change", show);
    show();
  }

  const warm = document.querySelector("[data-warmup-pick]");
  if (warm) {
    warm.querySelector("[type=submit]").hidden = true;
    let changed = false;
    warm.addEventListener("change", () => { changed = true; });
    warm.querySelector("[data-drop]").addEventListener("toggle", ({ target }) => {
      if (changed && !target.open) warm.submit();
    });
  }
})();
