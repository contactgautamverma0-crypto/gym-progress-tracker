/*
  The workout screen: the weight and reps dials, the plates to load, and a row for each set. Also the length of your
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

  const plates = document.querySelector("[data-plates]");
  if (plates) {
    const weight = document.getElementById("weight");
    weight.addEventListener("input", () => {
      plates.textContent = loading(Number(weight.value));
    });
  }

  // ---------- Racing last time ----------

  // The line under the name says how the set on the dials compares with last time's best. Both count weight and
  // reps together, the same way as estimated_1rm() in analytics.py.
  const beat = document.querySelector("[data-beat]");
  let winning = false;
  if (beat) {
    const weight = document.getElementById("weight");
    const reps = document.getElementById("reps");
    const was = { weight: Number(beat.dataset.weight), reps: Number(beat.dataset.reps) };
    const usual = beat.textContent;
    const best = `${tidy(was.weight)} kg × ${was.reps}`;
    const most = (kilos, count) => (count === 1 ? kilos : kilos * (1 + count / 30));
    const goal = most(was.weight, was.reps);
    const reach = (now) => {
      const left = was.weight - now.weight;
      const few = Math.ceil((goal / now.weight - 1) * 30 - 1e-6) - now.reps;
      if (left <= 0 && few > 0 && few <= 5) return `${few} more ${few === 1 ? "rep" : "reps"} to match ${best}`;
      if (left > 0 && left <= 10 && now.reps >= was.reps) return `${tidy(left)} kg more to match ${best}`;
      return usual;
    };
    let first = true;
    const show = () => {
      const now = { weight: Number(weight.value), reps: Math.round(Number(reps.value)) };
      const ready = now.weight > 0 && now.reps > 0;
      const mine = ready ? most(now.weight, now.reps) : 0;
      const before = winning;
      winning = mine > goal + 0.01;
      beat.classList.toggle("is-winning", winning);
      beat.textContent = winning ? `Beats last time, ${best}` : ready && mine < goal - 0.01 ? reach(now) : usual;
      if (winning && !before && !first) {
        burst(beat);
        if (navigator.vibrate) navigator.vibrate([12, 40, 22]);
      }
      first = false;
    };
    show();
    [weight, reps].forEach((input) => input.addEventListener("input", show));
  }

  // Sparks from the start of a line.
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
    from.append(box);
    window.setTimeout(() => box.remove(), 800);
  }

  // ---------- In a workout ----------

  const screen = document.querySelector(".wk");
  if (screen && window.liveWorkout) {
    if (screen.dataset.live && window.liveWorkout.start(screen.dataset) && !calm) screen.classList.add("is-opening");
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
      // Leaving for now: it shrinks down to where its small bar will be.
      leave.querySelector("[data-leave-now]").addEventListener("click", async (event) => {
        if (calm || !screen.dataset.live || event.metaKey || event.ctrlKey) return;
        event.preventDefault();
        event.stopPropagation();
        const home = new URL(event.currentTarget.href).pathname;
        leave.close();
        const shrink = screen.animate(
          [{ transform: "none", opacity: 1 }, { transform: "translateY(74vh) scale(0.92, 0.1)", opacity: 0.2 }],
          { duration: 320, easing: "cubic-bezier(0.4, 0, 0.7, 0.2)", fill: "forwards" },
        );
        screen.style.transformOrigin = "50% 0";
        window.scrollTo(0, 0);
        const [words] = await Promise.all([window.pageWords(home).catch(() => ""), shrink.finished.catch(() => {})]);
        if (!words || !(await window.pageBecome(words, { address: home }))) window.location.assign(home);
      });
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

  // ---------- The sets ----------

  const rows = document.querySelector("[data-want]");
  if (rows) {
    const owner = rows.closest("form");
    const row = owner.querySelector("[data-later-row]");
    const more = owner.querySelector('.wk-two [data-want-step="1"]');
    const words = owner.querySelector("[data-want-words]");
    const done = Number(rows.dataset.done);
    const most = Number(rows.dataset.most);
    let count = Number(rows.dataset.want);
    let asked = 0;

    // The sets to come show what's on the dials.
    const fill = () => rows.querySelectorAll("[data-later]").forEach((each) => {
      const input = document.getElementById(each.dataset.later);
      if (input) each.textContent = input.value || "0";
    });
    owner.addEventListener("input", fill);

    // As many as you like: add one, or take one off.
    owner.addEventListener("click", async (event) => {
      const button = event.target instanceof Element && event.target.closest("[data-want-step]");
      if (!button || !row) return;
      event.preventDefault();
      const next = Math.min(most, Math.max(done + 1, count + Number(button.dataset.wantStep)));
      if (next === count) return;
      const url = button.formAction;
      if (next > count) {
        rows.append(row.content.cloneNode(true));
        rows.lastElementChild.classList.add("is-new");
        fill();
      } else {
        button.closest(".wk-row").remove();
      }
      count = next;
      rows.querySelectorAll(".wk-row--later .wk-row__number").forEach((each, at) => { each.textContent = done + 2 + at; });
      words.textContent = `Set ${done + 1} of ${count}`;
      more.disabled = count >= most;
      const body = new FormData(owner);
      body.set("want", count);
      asked += 1;
      const mine = asked;
      try {
        const answer = await fetch(url, { method: "POST", body, credentials: "same-origin", headers: { "X-In-Place": "1" } });
        if (!answer.ok || answer.redirected) throw new Error("not saved");
      } catch (error) {
        if (mine === asked) words.textContent = "Not saved. Check your signal.";
      }
    });

    // What's been picked under More, as the sheet's closed when you log.
    const extras = owner.querySelector(".wk-extras");
    const told = owner.querySelector("[data-extras-words]");
    const tell = () => {
      const say = [];
      if (extras.querySelector("[name=warmup]:checked")) say.push("Warm-up");
      if (extras.querySelector("[data-drops][open]")) say.push("Drop set");
      const partner = extras.querySelector("[data-partner][open] input[type=text]");
      if (partner && partner.value) say.push(`Superset with ${partner.value.toLowerCase()}`);
      const sets = extras.querySelector("[name=sets]");
      if (sets && Number(sets.value) > 1) say.push(`${sets.value} sets at once`);
      told.textContent = say.join(", ");
      told.hidden = !say.length;
    };
    if (extras) {
      tell();
      ["input", "change"].forEach((name) => extras.addEventListener(name, tell));
      extras.addEventListener("toggle", tell, true);
    }

    // With a few sets done, bring the one you're on into view.
    const log = owner.querySelector(".wk__log");
    const bar = owner.querySelector(".wk-bar");
    window.setTimeout(() => { // once the rest has its line
      if (!(done || document.body.classList.contains("has-rest")) || window.scrollY > 2 || log.closest("details:not([open])")) return;
      const hidden = log.getBoundingClientRect().bottom + 10 - bar.getBoundingClientRect().top;
      if (hidden > 0) window.scrollBy({ top: hidden, behavior: calm ? "auto" : "smooth" });
    }, 80);
  }

  // ---------- Notes ----------

  document.querySelectorAll("[data-note]").forEach((note) => {
    const open = document.querySelector("[data-note-open]");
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
        beat.textContent = "You beat last time!";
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
