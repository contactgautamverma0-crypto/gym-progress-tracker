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
        window.liveWorkout.leave();
        const [words] = await Promise.all([window.pageWords(home).catch(() => ""), shrink.finished.catch(() => {})]);
        if (!words || !(await window.pageBecome(words, { address: home }))) window.location.assign(home);
      });
    }
  }

  // Typing in the swap sheet finds any exercise, and a tap swaps to it.
  function finder(root) {
    const input = root.querySelector("[data-swap-find]");
    if (!input || !window.findExercises) return;
    const found = root.querySelector("[data-swap-found]");
    const ideas = root.querySelector("[data-swap-ideas]");
    root.querySelector("[data-swap-plain]").hidden = true;
    input.removeAttribute("name"); // the rows say which
    const row = (value, title, detail, picture) => {
      const button = document.createElement("button");
      button.className = "swap__one";
      button.type = "submit";
      button.name = "to";
      button.value = value;
      const pic = document.createElement(picture ? "img" : "i");
      pic.className = "swap__pic";
      if (picture) Object.assign(pic, { src: picture, alt: "", width: 52, height: 52 });
      const words = document.createElement("span");
      const strong = document.createElement("strong");
      strong.textContent = title;
      const small = document.createElement("small");
      small.textContent = detail || "";
      words.append(strong, small);
      button.append(pic, words);
      return button;
    };
    let turn = 0;
    const look = async () => {
      const typed = input.value.trim();
      turn += 1;
      const mine = turn;
      ideas.hidden = Boolean(typed);
      found.hidden = !typed;
      if (!typed) return;
      const list = await window.findExercises(typed);
      if (mine !== turn) return;
      const exact = list.some((each) => each.name.toLowerCase() === typed.toLowerCase());
      found.replaceChildren(
        ...list.map((each) => row(each.name, each.name, each.detail, each.picture)),
        ...(exact ? [] : [row(typed, `Use "${typed}"`, "Your own exercise, with no picture", "")]),
      );
    };
    input.addEventListener("input", look);
    // Search on the keyboard puts it away, so you can see what it found.
    input.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      input.blur();
    });
  }
  document.querySelectorAll("main [data-sheet-words]").forEach(finder);

  // Swapping opens over the workout. Its own page works too.
  document.querySelectorAll("[data-sheet]").forEach((link) => {
    link.addEventListener("click", async (event) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || !HTMLDialogElement.prototype.showModal) return;
      event.preventDefault();
      event.stopPropagation();
      if (document.querySelector(".swap-sheet")) return;
      // It opens straight away, and its ideas arrive.
      const sheet = document.createElement("dialog");
      sheet.className = "slide swap-sheet";
      const wait = document.createElement("p");
      wait.className = "swap-wait";
      wait.setAttribute("role", "status");
      wait.textContent = "Finding ones for the same muscles";
      sheet.append(wait);
      document.body.append(sheet);
      sheet.addEventListener("close", () => sheet.remove());
      sheet.addEventListener("click", (click) => {
        const close = click.target instanceof Element && click.target.closest("[data-sheet-close]");
        if (click.target !== sheet && !close) return;
        click.preventDefault();
        click.stopPropagation();
        sheet.close();
      });
      sheet.showModal();
      try {
        const answer = await fetch(link.href, { credentials: "same-origin", redirect: "error" });
        const page = new DOMParser().parseFromString(await answer.text(), "text/html");
        const words = page.querySelector("[data-sheet-words]");
        if (!answer.ok || !words) throw new Error("no sheet");
        if (!sheet.isConnected) return; // closed already
        sheet.replaceChildren(document.adoptNode(words));
        sheet.querySelector("h1").id = "sheet-title";
        sheet.setAttribute("aria-labelledby", "sheet-title");
        sheet.querySelector("form").dataset.stay = "";
        finder(sheet);
      } catch (error) {
        sheet.close();
        if (navigator.onLine) window.location.assign(link.href);
        else if (window.sayToast) window.sayToast("error", "No signal, so you can't swap right now.");
      }
    });
  });

  // ---------- The sets ----------

  // Everything here shows straight away. outbox.js sends it in the background, and keeps it if there's no signal.
  const rows = document.querySelector("[data-want]");
  const say = (kind, text) => window.sayToast && window.sayToast(kind, text);
  const same = (one, other) => String(one || "").trim().toLowerCase() === String(other || "").trim().toLowerCase();

  // Opens another exercise, or the end, from the copy on the phone if there is one.
  let leaving = false;
  const coming = new Map(); // pages asked for already
  const fetchWords = (address) => {
    if (!coming.has(address)) coming.set(address, window.pageWords(address).catch(() => ""));
    return coming.get(address);
  };
  async function open(address) {
    if (leaving) return;
    leaving = true;
    const words = await fetchWords(address);
    if (words && await window.pageBecome(words, { address, fresh: true })) return;
    leaving = false;
    coming.delete(address);
    if (words || navigator.onLine) window.location.assign(address);
    else say("error", "No signal, so that can't open yet.");
  }

  if (rows) {
    const owner = rows.closest("form");
    const part = (name) => owner.querySelector(`[${name}]`);
    const log = owner.querySelector(".wk__log");
    const bar = owner.querySelector(".wk-bar");
    const now = part("data-now");
    const slot = part("data-rest-slot");
    const add = owner.querySelector('.wk-two [data-want-step="1"]');
    const words = part("data-want-words");
    const name = owner.querySelector("[name=exercise]").value;
    const both = owner.querySelector("[name=both]") ? owner.querySelector("[name=partner_exercise]").value : "";
    const warmup = part("data-warmup");
    const drops = part("data-drops");
    const partner = part("data-partner");
    const other = partner && partner.querySelector("[name=partner_exercise]");
    const several = owner.querySelector(".wk-extras [name=sets]");
    const most = Number(rows.dataset.most);
    const stops = [...document.querySelectorAll(".wk-segs [data-stop]")];
    let at = stops.findIndex((stop) => stop.hasAttribute("aria-current"));
    const state = { done: Number(rows.dataset.done), want: Number(rows.dataset.want), ended: "ended" in owner.dataset, again: !now.hidden };
    const begun = () => Boolean(rows.querySelector(".wk-row--done"));
    const over = () => state.ended || (state.done > 0 && state.done >= state.want);
    const isOpen = (stop) => stop.hasAttribute("data-open");
    const next = () => [...stops.slice(at + 1), ...stops.slice(0, Math.max(0, at))].find(isOpen);

    const reveal = (target) => {
      const hidden = target.getBoundingClientRect().bottom + 10 - bar.getBoundingClientRect().top;
      if (hidden > 0) window.scrollBy({ top: hidden, behavior: calm ? "auto" : "smooth" });
    };
    // The sets to come show what's on the dials.
    const fill = () => rows.querySelectorAll("[data-later]").forEach((each) => {
      const input = document.getElementById(each.dataset.later);
      if (input) each.textContent = input.value || "0";
    });
    const tell = () => {
      const paired = Boolean(both || (partner && partner.open && other.value.trim()));
      const count = Number(several && several.value) || 1;
      const light = Boolean(warmup && warmup.checked);
      words.textContent = light ? "Warm-up. It won't count towards records." : `Set ${state.done + 1} of ${Math.max(state.want, state.done + 1)}`;
      part("data-log-words").textContent = light ? "Log warm-up" : `Log ${paired ? "both, " : ""}set ${state.done + 1}`;
      owner.querySelectorAll("[data-kind]").forEach((each) => {
        each.setAttribute("aria-pressed", String((each.dataset.kind === "drops" ? drops : partner).open));
      });
      if (partner) partner.querySelector("[data-partner-dials]").hidden = !other.value.trim();
      const told = part("data-extras-words");
      told.textContent = count > 1 ? `${count} sets at once` : "";
      told.hidden = count < 2;
    };

    // Makes the page match `state`.
    function paint() {
      const ended = over();
      now.hidden = ended;
      const sets = `${state.done} ${state.done === 1 ? "set" : "sets"}`;
      const ahead = ended ? 0 : Math.max(0, state.want - state.done - 1);
      let later = [...rows.querySelectorAll(".wk-row--later")];
      later.slice(ahead).forEach((each) => each.remove());
      for (let count = later.length; count < ahead; count += 1) rows.append(part("data-later-row").content.cloneNode(true));
      later = [...rows.querySelectorAll(".wk-row--later")];
      later.forEach((each, count) => { each.querySelector(".wk-row__number").textContent = state.done + 2 + count; });
      part("data-sum").textContent = `${sets} done`;
      part("data-sum").hidden = !ended;
      add.disabled = state.want >= most;
      part("data-skip-button").hidden = begun();
      const to = next();
      const done = part("data-done-button");
      done.hidden = !begun() || (ended && !to);
      done.classList.toggle("wk-two__one--go", ended);
      if (ended && to) part("data-done-words").textContent = `Next: ${to.dataset.stop.toLowerCase()}`;
      else if (part("data-done-words").firstChild.textContent.trim() !== "Done") part("data-done-words").textContent = "Done";
      part("data-finish-button").hidden = !ended || Boolean(to);
      if (at >= 0) {
        stops[at].dataset.sets = state.done;
        if (begun()) stops[at].removeAttribute("data-open");
      }
      stops.forEach((stop, place) => {
        const full = place === at ? ended : "full" in stop.dataset;
        const share = full ? 100 : Math.min(100, Math.round((100 * Number(stop.dataset.sets)) / Math.max(1, place === at ? state.want : Number(stop.dataset.aim))));
        stop.querySelector("i").style.setProperty("--full", `${share}%`);
      });
      const all = stops.reduce((sum, stop) => sum + Number(stop.dataset.sets), 0);
      const leave = document.querySelector("[data-leave-words]");
      if (leave && (all || begun())) leave.textContent = `Your ${all} ${all === 1 ? "set is" : "sets are"} saved.`;
      if (all || begun()) document.querySelectorAll("[data-started]").forEach((each) => { each.hidden = false; });
      if (screen && screen.dataset.live && window.liveWorkout) {
        screen.dataset.liveWords = ended ? `${sets} done` : `Set ${state.done + 1}`;
        window.liveWorkout.start(screen.dataset);
      }
      fill();
      tell();
    }

    // ---------- What's been done since this page was made ----------

    function addRow(set, second, count) {
      for (let time = 0; time < count; time += 1) {
        const row = part("data-done-row").content.cloneNode(true).firstElementChild;
        if (!set.warmup) state.done += 1;
        row.querySelector("b").textContent = set.warmup ? "W" : state.done;
        const cell = (number, unit) => {
          const box = document.createElement("span");
          const strong = document.createElement("strong");
          strong.textContent = number;
          box.append(strong, ` ${unit}`);
          return box;
        };
        if (second) {
          const box = document.createElement("span");
          box.className = "wk-row__both";
          box.textContent = `${tidy(set.weight)} × ${set.reps} + ${tidy(second.weight)} × ${second.reps}`;
          row.querySelector("b").after(box);
        } else {
          const reps = cell(set.reps, "reps");
          if (time === count - 1) {
            (set.drops || []).forEach(([kilos, times]) => {
              const small = document.createElement("small");
              small.textContent = `then ${tidy(kilos)} × ${times}`;
              reps.append(small);
            });
          }
          row.querySelector("b").after(cell(tidy(set.weight), "kg"), reps);
        }
        rows.querySelectorAll(".is-fresh").forEach((each) => each.classList.remove("is-fresh"));
        slot.before(row);
      }
    }

    function happened(entry) {
      const mine = same(entry.exercise, name);
      if (entry.what === "set") {
        const times = entry.times || 1;
        if (mine) addRow(entry.set, both && entry.second ? entry.second : null, times);
        else if (same(entry.other, name)) addRow(entry.second, null, times);
        if (mine || same(entry.other, name)) state.ended = false;
        stops.forEach((stop, place) => {
          if (place === at || !(same(stop.dataset.stop, entry.exercise) || same(stop.dataset.stop, entry.other))) return;
          if (!entry.set.warmup) stop.dataset.sets = Number(stop.dataset.sets) + times;
          stop.removeAttribute("data-open");
        });
      } else if (entry.what === "want") {
        if (mine) Object.assign(state, { want: entry.want, ended: false });
        stops.filter((stop) => same(stop.dataset.stop, entry.exercise)).forEach((stop) => { stop.dataset.aim = entry.want; });
      } else if (entry.what === "skip") {
        if (mine && begun()) state.ended = true;
        stops.filter((stop) => same(stop.dataset.stop, entry.exercise)).forEach((stop) => {
          stop.removeAttribute("data-open");
          if (Number(stop.dataset.sets)) stop.dataset.full = "";
          else stop.classList.add("is-skipped");
        });
      } else if (entry.what === "unskip") {
        stops.filter((stop) => same(stop.dataset.stop, entry.exercise)).forEach((stop) => {
          if (!Number(stop.dataset.sets)) stop.setAttribute("data-open", "");
          stop.classList.remove("is-skipped");
        });
      }
    }

    const day = owner.dataset.day;
    const have = new Set((owner.dataset.have || "").split(" "));
    const missing = window.outbox.of(day).filter((each) => !have.has(each.key));
    missing.forEach(happened);
    if (missing.length) {
      const last = missing.filter((each) => each.what === "set" && same(each.exercise, name)).pop();
      if (last) ["weight", "reps"].forEach((each) => { document.getElementById(each).value = tidy(last.set[each]); });
      if (last && last.second && both) ["weight", "reps"].forEach((each) => { document.getElementById(`partner_${each}`).value = tidy(last.second[each]); });
      paint();
    } else {
      fill();
      tell();
    }

    // Moved in the list underneath (workout-order.js).
    window.addEventListener("reordered", () => {
      stops.sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
      at = stops.findIndex((stop) => stop.hasAttribute("aria-current"));
      paint();
    });

    // ---------- Doing something ----------

    const keep = (what, url, more, fields = [...new FormData(owner)]) => window.outbox.add({
      what,
      url,
      exercise: name,
      day,
      fields: [...fields.filter(([field, value]) => typeof value === "string" && !["csrf_token", "on"].includes(field)), ["on", day]],
      ...more,
    });
    const skipUrl = part("data-skip-button").formAction;

    async function finish() {
      const end = owner.dataset.end;
      if (await window.outbox.flush(8000)) {
        open(end);
        return;
      }
      const sets = window.outbox.waiting().filter((each) => each.what === "set").length;
      const safe = document.querySelector("[data-safe]");
      safe.querySelector("[data-safe-words]").textContent = `There's no signal, so ${sets === 1 ? "1 set is" : `${sets} sets are`} waiting safely on this phone. ${sets === 1 ? "It goes" : "They go"} up by ${sets === 1 ? "itself" : "themselves"} when you open the app with signal.`;
      window.liveWorkout.end();
      const rest = document.querySelector("[data-rest-close]");
      if (rest) rest.click(); // there's no next set
      safe.showModal();
    }
    const onwards = (pause) => {
      const to = next();
      if (to) fetchWords(new URL(to.href).pathname + new URL(to.href).search);
      window.setTimeout(() => {
        if (!over()) return; // they've added another
        if (to) open(new URL(to.href).pathname + new URL(to.href).search);
        else finish();
      }, calm ? 0 : pause);
    };

    let last = 0;
    function logSet() {
      if (Date.now() - last < 600 || leaving) return; // tapped twice
      const number = (input) => (input.value.trim() && input.checkValidity() ? Number(input.value) : NaN);
      const [weight, reps] = ["weight", "reps"].map((each) => number(document.getElementById(each)));
      const typed = partner && partner.open ? other.value.trim() : "";
      const second = both || typed ? ["partner_weight", "partner_reps"].map((each) => number(document.getElementById(each))) : null;
      const pairs = drops && drops.open ? [...drops.querySelectorAll("[data-drop-row]:not([hidden])")].map((each) => [...each.querySelectorAll("input[type=number]")]) : [];
      const dropped = pairs.filter((pair) => pair.some((input) => input.value.trim())).map((pair) => pair.map(number));
      const times = Number(several && several.value) || 1;
      if ([weight, reps, times, ...(second || []), ...dropped.flat()].some((each) => !(each > 0)) || times > most) {
        if (window.restBegan) window.restBegan(true);
        say("error", second && !(weight > 0 && reps > 0 && second.every((each) => each > 0)) ? "Put in the weight and reps for both." : "Check the weight and reps.");
        return;
      }
      last = Date.now();
      const set = { weight, reps, warmup: Boolean(warmup && warmup.checked), drops: dropped };
      const entry = keep("set", owner.action, { set, times, other: both || typed, second: second && { weight: second[0], reps: second[1] } });
      // The button stays under your thumb as the row comes in above it.
      const was = log.getBoundingClientRect().top;
      state.ended = false;
      addRow(set, entry.second, times);
      if (window.restBegan) window.restBegan();
      if (warmup) warmup.checked = false;
      if (drops) {
        drops.open = false;
        drops.querySelectorAll("input[type=number]").forEach((input) => { input.value = ""; });
      }
      if (several) several.value = 1;
      paint();
      if (!over()) window.scrollBy(0, log.getBoundingClientRect().top - was);
      if (beat && winning && !set.warmup) {
        beat.textContent = "You beat last time!";
        burst(beat);
      }
      if (over()) onwards(650);
    }

    function skip() {
      const some = begun();
      const entry = keep("skip", skipUrl);
      happened(entry);
      paint();
      if (!some) window.workoutUndo = { words: `Skipped ${name.toLowerCase()}`, exercise: name, back: window.location.pathname + window.location.search, fields: entry.fields };
      const to = next();
      if (to) open(new URL(to.href).pathname + new URL(to.href).search);
      else finish();
    }

    // fast-pages.js asks before it sends a form, and leaves it if this has dealt with it.
    window.workoutSend = (form, button) => {
      if (form.id === "finish") {
        const open = document.querySelector("dialog[open]");
        if (open) open.close();
        keep("finish", form.action, {}, [...new FormData(form)]);
        finish();
        return true;
      }
      if (form !== owner) return false;
      if (button && button.matches("[data-want-step]")) return true; // below
      if (button && button.hasAttribute("formaction")) skip();
      else logSet();
      return true;
    };

    // As many as you like: add one, or take one off.
    owner.addEventListener("click", (event) => {
      const button = event.target instanceof Element && event.target.closest("[data-want-step]");
      if (!button) return;
      event.preventDefault();
      const wanted = over() ? state.done + 1 : Math.min(most, Math.max(state.done + 1, state.want + Number(button.dataset.wantStep)));
      if (wanted === state.want && !state.ended) return;
      const more = wanted > state.want;
      Object.assign(state, { want: wanted, ended: false });
      paint();
      const newest = [...rows.querySelectorAll(".wk-row--later")].pop();
      if (more && newest) newest.classList.add("is-new");
      const url = add.formAction;
      keep("want", url, { want: wanted }, [...[...new FormData(owner)].filter(([field]) => ["exercise", "day", "both", "partner_exercise"].includes(field)), ["want", String(wanted)]]);
    });

    // Another exercise opens from the phone's copy. A set can only be fixed once the site has it.
    document.querySelector(".wk").addEventListener("click", async (event) => {
      const link = event.target instanceof Element && event.target.closest("a[href]");
      if (!link || event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey) return;
      const url = new URL(link.href);
      const address = url.pathname + url.search;
      if (url.pathname === window.location.pathname && /[?&]lift=/.test(url.search) && !link.matches("[data-pick-pair], [data-beside]")) {
        event.preventDefault();
        event.stopPropagation();
        if (!link.hasAttribute("aria-current")) open(address);
      } else if (url.pathname.startsWith("/workouts/") && window.outbox.waiting().length) {
        event.preventDefault();
        event.stopPropagation();
        if (await window.outbox.flush(6000)) window.location.assign(address);
        else say("error", "No signal. You can fix that set once it's been sent.");
      }
    });

    // They've just skipped the one before, which might have been a slip.
    const undo = window.workoutUndo;
    window.workoutUndo = null;
    if (undo && !same(undo.exercise, name)) {
      const line = document.createElement("p");
      line.className = "wk-undo";
      line.setAttribute("role", "status");
      const what = document.createElement("span");
      what.textContent = undo.words;
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "Undo";
      button.addEventListener("click", () => {
        window.outbox.add({ what: "unskip", url: skipUrl.replace(/skip$/, "unskip"), exercise: undo.exercise, day, fields: undo.fields });
        open(undo.back);
      });
      line.append(what, button);
      const body = owner.querySelector(".wk-body");
      body.querySelectorAll(".wk-undo").forEach((each) => each.remove());
      body.prepend(line);
    }

    // Every exercise in this workout is kept on the phone, so the rest of it works with no signal.
    const worker = navigator.serviceWorker && navigator.serviceWorker.controller;
    if (worker && stops.length) {
      const pages = stops.map((stop) => new URL(stop.href)).map((url) => url.pathname + url.search);
      worker.postMessage({ type: "workout", pages: [...pages.slice(at + 1), ...pages.slice(0, at + 1)] });
    }

    // ---------- Warm-up, drop set and superset ----------

    owner.addEventListener("input", fill);
    if (warmup) {
      // A drop starts about a fifth lighter than what came before it.
      const lighten = (row, before) => {
        const [weight, reps] = row.querySelectorAll("input[type=number]");
        const from = [...before.querySelectorAll("input[type=number]")];
        const by = Number(row.querySelector("[data-dial]").dataset.by);
        const was = Number(from[0].value);
        const lighter = Math.min(was - by, Math.round((was * 0.8) / by) * by);
        if (weight.value || !(lighter > 0)) return;
        weight.value = tidy(lighter);
        reps.value = from[1].value;
      };
      const each = [...drops.querySelectorAll("[data-drop-row]")];
      drops.querySelector("[data-drop-more]").addEventListener("click", () => {
        const first = each.findIndex((one) => one.hidden);
        if (first > 0) lighten(each[first], each[first - 1]);
        window.requestAnimationFrame(() => reveal(log));
      }, true);

      owner.addEventListener("click", (event) => {
        const button = event.target instanceof Element && event.target.closest("[data-kind]");
        if (!button) return;
        const box = button.dataset.kind === "drops" ? drops : partner;
        if (box === drops && !box.open) lighten(each[0], owner.querySelector(".wk-now .wk-dials"));
        box.open = !box.open;
      });
      // What's on the dials goes along when they pick the other exercise.
      owner.querySelectorAll("[data-pick-pair]").forEach((link) => link.addEventListener("click", () => {
        const url = new URL(link.href);
        ["weight", "reps"].forEach((id) => {
          const { value } = document.getElementById(id);
          if (value) url.searchParams.set(id, value);
        });
        link.href = url.href;
      }, true));
      let settled = false;
      [drops, partner].filter(Boolean).forEach((box) => box.addEventListener("toggle", () => {
        // Closed means it isn't a superset after all, so nothing left in there gets logged.
        if (box === partner && !box.open) box.querySelectorAll("input:not([type=checkbox])").forEach((input) => { input.value = ""; });
        tell();
        if (box.open && settled) reveal(owner.querySelector(".wk-now"));
      }));
      ["input", "change"].forEach((type) => owner.addEventListener(type, tell));
      window.setTimeout(() => { settled = true; }, 200);
    }

    // With a few sets done, bring the one you're on into view.
    window.requestAnimationFrame(() => {
      if ((state.done || document.body.classList.contains("has-rest")) && window.scrollY <= 2 && !now.hidden) {
        const hidden = (owner.querySelector(".wk-kinds") || log).getBoundingClientRect().bottom + 10 - bar.getBoundingClientRect().top;
        if (hidden > 0) window.scrollBy(0, hidden); // not a glide, as iPhones ignore taps during one
      }
    });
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
    // One from today, as this page could have been kept since before it.
    const late = window.outbox.of(document.documentElement.dataset.today).filter((each) => each.what === "note" && each.exercise === input.dataset.exercise).pop();
    if (late) {
      input.value = late.note;
      words.textContent = late.note;
      line.hidden = !late.note;
    }
    const turn = (editing) => {
      edit.hidden = !editing;
      line.hidden = editing || !words.textContent;
      open.setAttribute("aria-expanded", String(editing));
    };
    [open, line].forEach((button) => button.addEventListener("click", () => {
      turn(button === line || edit.hidden);
      if (!edit.hidden) input.focus();
    }));
    const send = () => {
      const body = new FormData();
      const owner = note.closest("form");
      body.append("exercise", input.dataset.exercise);
      body.append("note", input.value);
      const saved = input.value.trim().replace(/\s+/g, " ");
      body.set("note", saved);
      window.outbox.add({ what: "note", url: owner.dataset.noteUrl, exercise: input.dataset.exercise, note: saved, fields: [...body].filter(([field]) => field !== "csrf_token") });
      input.value = saved;
      words.textContent = saved;
      note.classList.add("is-saved");
      turn(false);
      window.setTimeout(() => note.classList.remove("is-saved"), 900);
    };
    save.addEventListener("click", send);
    input.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault(); // or it would log a set
      send();
    });
  });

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
