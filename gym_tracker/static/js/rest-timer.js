/*
  The rest timer. It starts by itself once a set is logged, or with a button, and carries on while you
  look at other pages. Pick a time and it counts down to it, then rings, vibrates, stops your music or does
  nothing. With no limit it counts up. "Start set" stops it, and the time you rested is saved with the next
  set you log. It goes by the clock, so it's still right after your phone has been locked.

  Phones put web pages to sleep once they're locked or you open another app, so nothing can ring then. That's
  why the screen is kept on during a countdown.
*/
(() => {
  "use strict";

  const bar = document.querySelector("[data-rest]");
  const sheet = document.querySelector("[data-rest-sheet]");
  if (!bar || !sheet) return;
  const slot = document.querySelector("[data-rest-slot]"); // in a workout it's a line between the sets
  if (slot) {
    slot.append(bar);
    bar.classList.add("rest--line");
  }
  const KEY = "spot-me-bro-rest";
  const GOAL = "spot-me-bro-rest-goal"; // seconds, or 0 for no limit
  const END = "spot-me-bro-rest-end";
  const LONGEST = 30 * 60; // seconds; after that you've stopped resting and gone home
  const [LEAST, MOST] = [15, 20 * 60];
  const time = bar.querySelector("[data-rest-time]");
  const note = bar.querySelector("[data-rest-note]");
  const arc = bar.querySelector("[data-rest-arc]");
  const set = bar.querySelector("[data-rest-set]");
  const goalWords = bar.querySelector("[data-rest-goal]");
  const stop = bar.querySelector("[data-rest-stop]");
  const form = sheet.querySelector("form");
  const own = sheet.querySelector("[data-rest-own]");
  const go = sheet.querySelector("[data-rest-go]");
  const small = document.querySelector("[data-live-rest]"); // on the workout's small bar, on other pages
  const starts = [...document.querySelectorAll("[data-rest-start]")];

  const read = (key) => {
    try {
      return JSON.parse(localStorage.getItem(key));
    } catch (error) {
      return null;
    }
  };
  const write = (key, value) => {
    try {
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify(value));
    } catch (error) {
      // Private browsing: it works until you leave the page.
    }
  };

  let state = null; // { from, rested, told, waiting }: when it began, and how long you rested once stopped
  let ticking = 0;
  let target = Number(read(GOAL)) || 0;

  // ---------- What can happen at the end ----------

  const session = navigator.audioSession; // only Safari has it, and it's what can stop another app's music
  const can = { ring: Boolean(window.AudioContext || window.webkitAudioContext), vibrate: Boolean(navigator.vibrate), music: Boolean(session), none: true };
  sheet.querySelectorAll("[name=end]").forEach((input) => {
    input.closest("label").hidden = !can[input.value];
  });
  let end = read(END);
  if (!can[end]) end = can.ring ? "ring" : "none";

  const goneBy = () => Math.max(0, Math.floor((Date.now() - state.from) / 1000));
  const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  const counting = () => Boolean(state) && !state.waiting && !state.rested && target > 0 && goneBy() < target;

  // Browsers only allow sound after a tap, so it's got ready then. One is kept as pages turn into each other.
  function ready() {
    if (!can.ring || end === "none" || end === "vibrate") return;
    try {
      if (session) session.type = "ambient"; // plays along with your music, until it's time
      window.restSound = window.restSound || new (window.AudioContext || window.webkitAudioContext)();
      if (window.restSound.state !== "running") window.restSound.resume().catch(() => {});
    } catch (error) {
      // Then it's silent.
    }
  }
  // iPhones don't count a finger going down as a tap, only one coming up.
  ["touchend", "click", "keydown"].forEach((name) => {
    document.addEventListener(name, () => (state || sheet.open) && ready(), { passive: true, capture: true });
  });

  function sing(volume, notes) {
    const sound = window.restSound;
    notes.forEach(([after, pitch, long]) => {
      const each = sound.createOscillator();
      const loud = sound.createGain();
      const at = sound.currentTime + 0.05 + after;
      each.frequency.value = pitch;
      loud.gain.setValueAtTime(volume, at);
      loud.gain.exponentialRampToValueAtTime(volume / 200, at + long);
      each.connect(loud).connect(sound.destination);
      each.start(at);
      each.stop(at + long);
    });
  }

  async function tell() {
    if (end === "vibrate") navigator.vibrate([300, 120, 300, 120, 300]);
    if ((end !== "ring" && end !== "music") || !window.restSound) return;
    try {
      // "playback" can't share, so whatever else is playing stops. "transient" plays over the top.
      if (session) session.type = end === "music" ? "playback" : "transient";
      if (window.restSound.state !== "running") await window.restSound.resume();
      if (end === "music") sing(0.02, [[0, 660, 0.8]]); // it has to play something for the music to stop
      else sing(0.5, [[0, 880, 0.25], [0.3, 880, 0.25], [0.6, 1175, 0.6], [1.6, 880, 0.25], [1.9, 880, 0.25], [2.2, 1175, 0.6]]);
      window.setTimeout(() => {
        if (session && end === "ring") session.type = "ambient";
      }, 3500);
    } catch (error) {
      // The bar still says it's over.
    }
  }

  // ---------- Keeping the screen on ----------

  let lock = null;
  let asking = false;
  async function stayOn() {
    const wanted = counting() && !document.hidden;
    if (!wanted && lock) {
      lock.release().catch(() => {});
      lock = null;
    }
    if (!wanted || lock || asking || !navigator.wakeLock) return;
    asking = true;
    try {
      lock = await navigator.wakeLock.request("screen");
      lock.addEventListener("release", () => { lock = null; });
      if (!counting()) stayOn();
    } catch (error) {
      // On low battery it may say no.
    }
    window.setTimeout(() => { asking = false; }, 5000); // don't keep asking
  }

  // ---------- Showing it ----------

  function show() {
    if (state && !state.rested && goneBy() > LONGEST) {
      state = null;
      write(KEY, null);
    }
    const on = Boolean(state) && !state.waiting;
    bar.hidden = !on;
    document.body.classList.toggle("has-rest", on);
    starts.forEach((button) => {
      button.hidden = on;
    });
    window.clearInterval(ticking);
    stayOn();
    if (small && !on) small.textContent = "";
    if (!on) return;
    const seconds = state.rested || goneBy();
    const over = !state.rested && target > 0 && seconds >= target;
    time.textContent = state.rested || !target ? clock(seconds) : over ? `+${clock(seconds - target)}` : clock(target - seconds);
    note.textContent = state.rested ? "Saves with your next set" : over ? "Time to lift" : target ? "Left" : "Resting";
    goalWords.textContent = target ? clock(target) : "No limit";
    bar.classList.toggle("is-over", over);
    // Empties by the time you asked for. With no limit it goes round once a minute.
    const gone = over || state.rested ? 0 : target ? seconds / target : (seconds % 60) / 60;
    arc.style.strokeDashoffset = String(gone * 100);
    bar.style.setProperty("--left", String(target && !state.rested && !over ? 1 - gone : 0));
    if (small) small.textContent = state.rested || over ? "" : `, ${target ? "rest" : "resting"} ${time.textContent}`;
    stop.textContent = state.rested ? "Rest again" : "Start set";
    set.hidden = Boolean(state.rested);
    if (over && !state.told) {
      state.told = true;
      write(KEY, state);
      if (seconds < target + 5) tell(); // not when you come back much later
    }
    if (!state.rested) ticking = window.setInterval(show, 250);
  }

  function begin(from = Date.now()) {
    state = { from };
    write(KEY, state);
    show();
  }

  // ---------- Choosing ----------

  let picked = 0; // seconds, while the sheet is open
  function mark() {
    form.querySelectorAll("[name=time]").forEach((input) => { input.checked = Number(input.value) === picked; });
    own.textContent = picked ? clock(picked) : "No limit";
    form.querySelector("[data-rest-ends]").hidden = !picked;
    const running = state && !state.rested && !state.waiting;
    go.textContent = running ? "Save" : picked ? `Start ${clock(picked)}` : "Start";
  }
  function choose() {
    picked = read(GOAL) === null ? 120 : target; // two minutes to begin with
    form.querySelectorAll("[name=end]").forEach((input) => { input.checked = input.value === end; });
    mark();
    sheet.returnValue = "";
    sheet.showModal();
  }
  form.addEventListener("change", (event) => {
    if (event.target.name === "time") picked = Number(event.target.value);
    mark();
  });
  form.querySelectorAll("[data-rest-step]").forEach((button) => button.addEventListener("click", () => {
    const by = Number(button.dataset.restStep);
    picked = picked ? Math.min(MOST, Math.max(LEAST, picked + by)) : 120;
    mark();
  }));
  sheet.addEventListener("close", () => {
    if (sheet.returnValue !== "go") return;
    target = picked;
    end = (form.querySelector("[name=end]:checked") || { value: "none" }).value;
    write(GOAL, target);
    write(END, end);
    ready();
    if (state && !state.rested && !state.waiting) {
      state.told = target > 0 && goneBy() >= target;
      write(KEY, state);
      show();
    } else {
      begin();
    }
  });
  // Tapping beside it closes it.
  sheet.addEventListener("click", (event) => event.target === sheet && sheet.close(""));

  set.addEventListener("click", choose);
  starts.forEach((button) => button.addEventListener("click", choose));
  stop.addEventListener("click", () => {
    if (state.rested) return begin();
    state = { from: state.from, rested: Math.max(1, goneBy()) };
    write(KEY, state);
    return show();
  });
  bar.querySelector("[data-rest-close]").addEventListener("click", () => {
    state = null;
    write(KEY, null);
    show();
  });

  // ---------- With your sets ----------

  // Logging a set sends the rest before it, and the next rest begins if it was saved.
  document.querySelectorAll("[data-rest-form]").forEach((each) => {
    each.addEventListener("submit", (event) => {
      if (event.submitter && event.submitter.hasAttribute("formaction")) return; // skipping, so nothing to rest from
      const rested = state && state.rested;
      each.querySelector("[name=rest]").value = rested || "";
      write(KEY, { from: Date.now(), waiting: true, before: state });
      ready(); // this was a tap, so the sound for the rest that's about to start can be got ready
    });
  });

  function load(wrong) {
    if (document.querySelector("[data-rest-over]")) write(KEY, null); // the workout's done, so there's no next set
    state = read(KEY);
    if (state && state.waiting) {
      // Nothing was saved if the form came back with a mistake in it, so what was there before carries on.
      const failed = wrong === true || document.querySelector("#main .field__error, #main .form-alert");
      state = failed ? state.before : { from: state.from };
      write(KEY, state);
    }
    show();
  }
  // A set logged without leaving the page.
  window.restBegan = load;
  window.addEventListener("pagehide", () => {
    if (lock) lock.release().catch(() => {});
    lock = null;
  });
  window.addEventListener("pageshow", (event) => event.persisted && load());
  document.addEventListener("visibilitychange", () => !document.hidden && show());
  load();
})();
