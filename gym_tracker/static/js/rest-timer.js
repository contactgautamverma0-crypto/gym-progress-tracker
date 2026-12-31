/*
  The rest timer. It starts by itself once a set is logged, or with a button, and carries on while you
  look at other pages. "Start set" stops it, and the time you rested is saved with the next set you log.
  It goes by the clock, so it's still right after your phone has been locked.
*/
(() => {
  "use strict";

  const bar = document.querySelector("[data-rest]");
  if (!bar) return;
  const KEY = "spot-me-bro-rest";
  const GOAL = "spot-me-bro-rest-goal";
  const LONGEST = 30 * 60; // seconds; after that you've stopped resting and gone home
  const time = bar.querySelector("[data-rest-time]");
  const note = bar.querySelector("[data-rest-note]");
  const arc = bar.querySelector("[data-rest-arc]");
  const goal = bar.querySelector("[data-rest-goal]");
  const stop = bar.querySelector("[data-rest-stop]");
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
  let sound = null;

  const goneBy = () => Math.max(0, Math.floor((Date.now() - state.from) / 1000));
  const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

  // Browsers only allow sound after a tap, so it's got ready then.
  document.addEventListener(
    "pointerdown",
    () => {
      const Sound = window.AudioContext || window.webkitAudioContext;
      if (!Sound || !state || state.rested || !Number(goal.value)) return;
      sound = sound || new Sound();
      if (sound.state === "suspended") sound.resume().catch(() => {});
    },
    { passive: true },
  );

  function tell() {
    if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
    if (!sound || sound.state !== "running") return;
    [0, 0.25].forEach((after) => {
      const note_ = sound.createOscillator();
      const volume = sound.createGain();
      note_.frequency.value = 880;
      volume.gain.setValueAtTime(0.2, sound.currentTime + after);
      volume.gain.exponentialRampToValueAtTime(0.001, sound.currentTime + after + 0.2);
      note_.connect(volume).connect(sound.destination);
      note_.start(sound.currentTime + after);
      note_.stop(sound.currentTime + after + 0.2);
    });
  }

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
    if (!on) return;
    const seconds = state.rested || goneBy();
    const target = Number(goal.value);
    const over = !state.rested && target > 0 && seconds >= target;
    time.textContent = clock(seconds);
    note.textContent = state.rested ? "Saves with your next set" : over ? "Time to lift" : "Resting";
    bar.classList.toggle("is-over", over);
    // Empties by the time you asked for. With no alert it goes round once a minute.
    const gone = over || state.rested ? 0 : target ? seconds / target : (seconds % 60) / 60;
    arc.style.strokeDashoffset = String(gone * 100);
    stop.textContent = state.rested ? "Rest again" : "Start set";
    goal.parentElement.hidden = Boolean(state.rested);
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

  starts.forEach((button) => button.addEventListener("click", () => begin()));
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
  goal.value = String(read(GOAL) || 0);
  goal.addEventListener("change", () => {
    write(GOAL, Number(goal.value));
    if (state) state.told = Number(goal.value) > 0 && goneBy() >= Number(goal.value);
    write(KEY, state);
    show();
  });

  // Logging a set sends the rest before it, and the next rest begins if it was saved.
  document.querySelectorAll("[data-rest-form]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (event.submitter && event.submitter.hasAttribute("formaction")) return; // skipping, so nothing to rest from
      const rested = state && state.rested;
      form.querySelector("[name=rest]").value = rested || "";
      write(KEY, { from: Date.now(), waiting: true, before: state });
    });
  });

  function load() {
    if (document.querySelector("[data-rest-over]")) write(KEY, null); // the workout's done, so there's no next set
    state = read(KEY);
    if (state && state.waiting) {
      // Nothing was saved if the form came back with a mistake in it, so what was there before carries on.
      const failed = document.querySelector("#main .field__error, #main .form-alert");
      state = failed ? state.before : { from: state.from };
      write(KEY, state);
    }
    show();
  }
  window.addEventListener("pageshow", (event) => event.persisted && load());
  document.addEventListener("visibilitychange", () => !document.hidden && show());
  load();
})();
