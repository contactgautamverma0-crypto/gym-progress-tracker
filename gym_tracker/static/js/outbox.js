/*
  What you've done in a workout, kept on the phone until the site has it.

  Logging a set shows straight away and is sent from here in the background, so a slow signal never holds you up
  and no signal loses nothing. Everything has a key of its own, which the server remembers, so sending something
  again after a lost answer doesn't log it twice. Pages say which keys they already include, and workout.js puts
  the rest on top, so a page kept from earlier is still right.

  It runs before page-transitions.js, which lets go of everything the other scripts listen to between pages.
*/
(() => {
  "use strict";

  const KEY = "spot-me-bro-outbox";
  const root = document.documentElement;
  const FIRST_WAIT = 4000; // milliseconds before trying again, and twice as long each time after that
  const LONGEST_WAIT = 60000;

  let memory = []; // for when storage is turned off
  const all = () => {
    try {
      memory = JSON.parse(localStorage.getItem(KEY)) || [];
    } catch (error) {
      // It's still in memory until the app closes.
    }
    return memory;
  };
  const write = (list) => {
    memory = list;
    try {
      localStorage.setItem(KEY, JSON.stringify(list));
    } catch (error) {
      // The same.
    }
  };
  const mine = (each) => each.user === root.dataset.user;
  const waiting = () => all().filter((each) => mine(each) && !each.sent);

  let sending = null;
  let wait = FIRST_WAIT;
  let timer = 0;
  let stuck = false; // the last try didn't get through
  let signedOut = false;

  const key = () => {
    const bytes = crypto.getRandomValues(new Uint8Array(12));
    return [...bytes].map((each) => each.toString(16).padStart(2, "0")).join("");
  };

  // ---------- Saying how it's going ----------

  function tell(words = "") {
    const left = waiting().filter((each) => each.what === "set").length;
    const old = document.querySelector(".net");
    const say = words || (stuck && waiting().length ? `${signedOut ? "" : "No signal. "}${left ? `${left} ${left === 1 ? "set" : "sets"} safe` : "Your changes are safe"} on this phone.${signedOut ? " Sign in to save." : ""}` : "");
    if (!say) {
      if (old) old.remove();
      return;
    }
    if (!document.body) return;
    const line = old || document.createElement("p");
    line.className = "net";
    line.setAttribute("role", "status");
    if (line.textContent !== say) line.textContent = say;
    if (!old) (document.querySelector(".wk-bar") || document.body).prepend(line);
  }

  // ---------- Sending ----------

  let token = "";
  async function send(each) {
    const body = new FormData();
    each.fields.forEach(([name, value]) => body.append(name, value));
    body.append("key", each.key);
    const field = document.querySelector("[name=csrf_token]");
    body.append("csrf_token", token || (field ? field.value : ""));
    const giveUp = new AbortController();
    const late = window.setTimeout(() => giveUp.abort(), 20000);
    try {
      return await fetch(each.url, { method: "POST", body, credentials: "same-origin", headers: { "X-Queued": "1" }, signal: giveUp.signal });
    } finally {
      window.clearTimeout(late);
    }
  }

  async function run() {
    let tokens = 0;
    const later = new Set(); // one that can't be sent never holds up the others
    const first = () => waiting().find((each) => !later.has(each.key));
    signedOut = false;
    for (let next = first(); next; next = first()) {
      const answer = await send(next).catch(() => null);
      if (!answer || answer.status >= 500 || answer.status === 429) return false; // later, then
      const said = answer.redirected ? null : await answer.json().catch(() => null);
      if (answer.status === 409 && said && said.token && tokens < 2) {
        token = said.token; // the one on the page was from before you last signed in
        tokens += 1;
        continue;
      }
      if (answer.redirected && new URL(answer.url).pathname === "/login") {
        signedOut = true;
        return false;
      }
      const sent = next.key;
      const refused = [400, 404, 422].includes(answer.status); // trying again wouldn't change its mind
      if (!refused && !(said && said.saved)) { // like a Wi-Fi sign-in page answering instead
        later.add(sent);
        continue;
      }
      write(all().map((each) => (each.key === sent ? { ...each, sent: true, wrong: refused } : each)));
      if (!said) continue;
      window.dispatchEvent(new CustomEvent("outbox", { detail: { entry: next, said } }));
      if (said.errors && window.sayToast) window.sayToast("error", `That wasn't saved. ${Object.values(said.errors).join(" ")}`);
      (said.messages || []).forEach(([kind, words]) => kind !== "success" && window.sayToast && window.sayToast(kind, words));
    }
    return !later.size;
  }

  function kick() {
    window.clearTimeout(timer);
    if (sending) return sending;
    if (!root.dataset.user || !waiting().length) {
      tell();
      return Promise.resolve(true);
    }
    sending = run().catch(() => false).then((done) => {
      sending = null;
      const was = stuck;
      stuck = !done;
      if (done) {
        wait = FIRST_WAIT;
        tell(was ? "Back online. Everything's saved." : "");
        if (was) timer = window.setTimeout(tell, 2500);
        if (waiting().length) return kick();
      } else {
        tell();
        timer = window.setTimeout(kick, wait);
        wait = Math.min(LONGEST_WAIT, wait * 2);
      }
      return done;
    });
    return sending;
  }

  window.outbox = {
    // `what` happened, to show it again on a page that doesn't have it yet, and the `fields` the server wants.
    add(entry) {
      const day = root.dataset.today;
      const kept = all().filter((each) => !each.sent || each.day === day);
      const made = { key: key(), user: root.dataset.user, day, sent: false, ...entry };
      write([...kept, made]);
      kick();
      return made;
    },
    // This day's, oldest first, whether or not they've been sent. Ones the server turned down don't count.
    of: (day) => all().filter((each) => mine(each) && each.day === day && !each.wrong),
    waiting,
    kick,
    // Says true once everything's been sent, or false if it can't be in time.
    flush: (most = 6000) => Promise.race([kick(), new Promise((done) => { window.setTimeout(done, most, false); })])
      .then(() => !waiting().length),
  };

  ["online", "pageshow"].forEach((name) => window.addEventListener(name, kick));
  document.addEventListener("visibilitychange", () => !document.hidden && kick());
  document.addEventListener("DOMContentLoaded", kick, { once: true });
})();
