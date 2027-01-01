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

  // ---------- Racing last time ----------

  // A bar for the set on the dials, and a mark where last time's best got to. Both count weight and reps
  // together, the same way as estimated_1rm() in analytics.py.
  const beat = document.querySelector("[data-beat]");
  let winning = false;
  if (beat) {
    const weight = document.getElementById("weight");
    const reps = document.getElementById("reps");
    const was = { weight: Number(beat.dataset.weight), reps: Number(beat.dataset.reps) };
    const words = beat.querySelector(".beat__words");
    const most = (kilos, count) => (count === 1 ? kilos : kilos * (1 + count / 30));
    const goal = most(was.weight, was.reps);
    const reach = (now) => {
      const left = was.weight - now.weight;
      const few = Math.ceil((goal / now.weight - 1) * 30 - 1e-6) - now.reps;
      if (left <= 0 && few <= 5) return `${few} more ${few === 1 ? "rep" : "reps"} to match last time`;
      if (left > 0 && left <= 10 && now.reps >= was.reps) return `${tidy(left)} kg more to match last time`;
      return "";
    };
    let first = true;
    const show = () => {
      const now = { weight: Number(weight.value), reps: Math.round(Number(reps.value)) };
      const ready = now.weight > 0 && now.reps > 0;
      const mine = ready ? most(now.weight, now.reps) : 0;
      const before = winning;
      winning = mine > goal + 0.01;
      const share = ready ? Math.min(1, Math.max(0.04, 0.72 + (mine / goal - 1) * 2)) : 0;
      beat.style.setProperty("--at", share.toFixed(3));
      beat.classList.toggle("is-winning", winning);
      if (winning) words.textContent = "That beats last time";
      else words.textContent = !ready ? "" : Math.abs(mine - goal) <= 0.01 ? "Level with last time" : reach(now);
      if (winning && !before && !first) {
        burst(beat);
        if (navigator.vibrate) navigator.vibrate([12, 40, 22]);
      }
      first = false;
    };
    beat.hidden = false;
    show();
    [weight, reps].forEach((input) => input.addEventListener("input", show));
  }

  // Sparks from the mark on the bar.
  function burst(from) {
    if (calm) return;
    const box = document.createElement("span");
    box.className = "sparks";
    box.setAttribute("aria-hidden", "true");
    for (let at = 0; at < 12; at += 1) {
      const spark = document.createElement("i");
      spark.style.setProperty("--turn", `${at * 30}deg`);
      spark.style.setProperty("--far", `${26 + (at % 3) * 12}px`);
      box.append(spark);
    }
    from.querySelector(".beat__track").append(box);
    window.setTimeout(() => box.remove(), 800);
  }

  // ---------- In a workout ----------

  const screen = document.querySelector(".wk");
  if (screen && window.liveWorkout) {
    if (screen.dataset.live) window.liveWorkout.start(screen.dataset.live);
    if ("liveOver" in screen.dataset) window.liveWorkout.end();
    const leave = document.querySelector("[data-leave]");
    const cross = document.querySelector("[data-leave-open]");
    if (leave && cross && leave.showModal) {
      cross.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation(); // or the outline of Home would show
        leave.showModal();
      });
      leave.addEventListener("click", (event) => event.target === leave && leave.close());
    }
  }

  // Swapping opens over the workout. Its own page works too.
  document.querySelectorAll("[data-sheet]").forEach((link) => {
    link.addEventListener("click", async (event) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || !HTMLDialogElement.prototype.showModal) return;
      event.preventDefault();
      event.stopPropagation();
      if (link.dataset.opening) return;
      link.dataset.opening = "1";
      try {
        const answer = await fetch(link.href, { credentials: "same-origin", redirect: "error" });
        const page = new DOMParser().parseFromString(await answer.text(), "text/html");
        const words = page.querySelector("[data-sheet-words]");
        if (!answer.ok || !words) throw new Error("no sheet");
        const sheet = document.createElement("dialog");
        sheet.className = "slide swap-sheet";
        sheet.append(document.adoptNode(words));
        sheet.querySelector("h1").id = "sheet-title";
        sheet.setAttribute("aria-labelledby", "sheet-title");
        document.body.append(sheet);
        sheet.addEventListener("close", () => sheet.remove());
        sheet.addEventListener("click", (click) => {
          const close = click.target instanceof Element && click.target.closest("[data-sheet-close]");
          if (click.target !== sheet && !close) return;
          click.preventDefault();
          click.stopPropagation();
          sheet.close();
        });
        sheet.querySelector("form").dataset.stay = "";
        sheet.showModal();
      } catch (error) {
        window.location.assign(link.href);
      }
      delete link.dataset.opening;
    });
  });

  // As many sets as you like.
  const want = document.querySelector("[data-want]");
  if (want) {
    const owner = want.closest("form");
    const steps = [...want.querySelectorAll("[data-want-step]")];
    const list = want.querySelector("[data-want-sets]");
    const words = want.querySelector("[data-want-words]");
    const done = Number(want.dataset.done);
    const [least, most] = [Number(want.dataset.fewest), Number(want.dataset.most)];
    let count = Number(want.dataset.want);
    let asked = 0;
    steps.forEach((button) => button.addEventListener("click", async (event) => {
      event.preventDefault();
      const next = Math.min(most, Math.max(least, count + Number(button.dataset.wantStep)));
      if (next === count) return;
      count = next;
      while (list.children.length > count) list.lastElementChild.remove();
      while (list.children.length < count) {
        const set = document.createElement("li");
        set.className = "wk-sets__set is-new";
        list.append(set);
      }
      [...list.children].forEach((set, at) => {
        set.classList.remove("is-fresh");
        set.classList.toggle("is-done", at < done);
        set.classList.toggle("is-next", at === done);
      });
      words.textContent = `Set ${done + 1} of ${count}`;
      steps.forEach((each) => { each.disabled = each.dataset.wantStep === "1" ? count >= most : count <= least; });
      const body = new FormData(owner);
      body.set("want", count);
      asked += 1;
      const mine = asked;
      try {
        const answer = await fetch(button.formAction, { method: "POST", body, credentials: "same-origin", headers: { "X-In-Place": "1" } });
        if (!answer.ok || answer.redirected) throw new Error("not saved");
      } catch (error) {
        if (mine === asked) words.textContent = "Not saved. Check your signal.";
      }
    }));
  }

  // ---------- Notes ----------

  document.querySelectorAll("[data-note]").forEach((note) => {
    const open = note.querySelector("[data-note-open]");
    const line = note.querySelector("[data-note-line]");
    const edit = note.querySelector("[data-note-edit]");
    const input = note.querySelector("[data-note-text]");
    const words = note.querySelector("[data-note-words]");
    const save = note.querySelector("[data-note-save]");
    if (!open) return;
    const turn = (editing) => {
      edit.hidden = !editing;
      line.hidden = editing || !words.textContent;
      open.setAttribute("aria-expanded", String(editing));
    };
    [open, line].forEach((button) => button.addEventListener("click", () => {
      turn(button === line || edit.hidden);
      if (!edit.hidden) input.focus();
    }));
    const send = async () => {
      if (save.disabled) return;
      save.disabled = true;
      const body = new FormData();
      const owner = note.closest("form");
      body.append("csrf_token", owner.querySelector("[name=csrf_token]").value);
      body.append("exercise", input.dataset.exercise);
      body.append("note", input.value);
      try {
        const answer = await fetch(owner.dataset.noteUrl, { method: "POST", body, credentials: "same-origin", headers: { "X-In-Place": "1" } });
        if (!answer.ok || answer.redirected) throw new Error("not saved");
        const saved = (await answer.json()).note;
        input.value = saved;
        words.textContent = saved;
        note.classList.remove("is-wrong");
        note.classList.add("is-saved");
        turn(false);
        window.setTimeout(() => note.classList.remove("is-saved"), 900);
      } catch (error) {
        note.classList.add("is-wrong"); // it stays open with what they typed
        save.textContent = "Try again";
      }
      save.disabled = false;
    };
    save.addEventListener("click", send);
    input.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault(); // or it would log a set
      send();
    });
  });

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
    if (Date.now() - Number(store("") || 0) < 20000 && !wrong) {
      form.querySelector(".wk__log").classList.add("is-logged");
      if (beat && window.spotWon) {
        beat.querySelector(".beat__words").textContent = "You beat last time!";
        burst(beat);
      }
      ["weight", "reps"].forEach((id) => {
        const input = document.getElementById(id);
        if (input && input.value) roll(input, "0".repeat(input.value.length), input.value, 1);
      });
    }
    window.spotWon = false;
    form.addEventListener("submit", (event) => {
      if (!(event.submitter && event.submitter.hasAttribute("formaction"))) {
        store(String(Date.now()));
        window.spotWon = winning; // the next page takes this one's place, so it can tell
      }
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
