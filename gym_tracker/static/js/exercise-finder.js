/*
  The exercise finder: searches as you type and filters as you tap.

  The page comes with the most common exercises of each body part, and the matches if it was
  opened with a filter on. This gets the rest once, in the background, and the browser keeps
  them. Then it does what the server would, without the wait: one list of matches, best first,
  while a filter is on. The address keeps up, so a filtered page can be bookmarked or shared.
*/
(() => {
  "use strict";

  const root = document.querySelector("[data-finder]");
  const source = document.getElementById("finder-data");
  if (!root || !source || !window.ExerciseSearch) return;

  const data = JSON.parse(source.textContent);
  const skip = new Set(data.skip);
  const form = root.querySelector("[data-finder-form]");
  const search = root.querySelector("[data-finder-search]");
  const wipe = root.querySelector("[data-finder-wipe]");
  const status = root.querySelector("[data-finder-status]");
  const count = root.querySelector("[data-finder-count]");
  const matches = root.querySelector("[data-finder-matches]");
  const browse = root.querySelector("[data-finder-browse]");
  const empty = root.querySelector("[data-finder-empty]");
  const emptyTitle = root.querySelector("[data-finder-empty-title]");
  const emptyText = root.querySelector("[data-finder-empty-text]");
  const own = root.querySelector("[data-finder-own]");
  const done = root.querySelector("[data-drop-close]");
  const kit = ({ facts }) => facts.gear || facts.equipment; // Smith machines are a filter of their own
  const picks = [...root.querySelectorAll("[data-pick]")];
  const params = new URLSearchParams(window.location.search);
  const AT_ONCE = 20; // rows to add straight away: more than fit on a screen

  const allowed = (names, value) => (value && Object.prototype.hasOwnProperty.call(names, value) ? value : "");
  const state = {
    q: search.value,
    group: allowed(data.groups, params.get("group")),
    muscle: allowed(data.muscles, params.get("muscle")),
    equipment: new Set(params.getAll("equipment").filter((key) => allowed(data.equipment, key))),
  };
  // Coming back to the plain page picks up the muscle and equipment you had on last time.
  const KEPT = "spot-me-bro-finder";
  let restored = false;
  if (![...params.keys()].length && !state.q) {
    try {
      const kept = JSON.parse(window.localStorage.getItem(KEPT) || "{}");
      state.muscle = allowed(data.muscles, kept.muscle);
      (kept.equipment || []).filter((key) => allowed(data.equipment, key)).forEach((key) => state.equipment.add(key));
      restored = Boolean(state.muscle || state.equipment.size);
    } catch (error) {
      // Storage can be turned off. Then every visit starts fresh.
    }
  }
  function keep() {
    try {
      window.localStorage.setItem(KEPT, JSON.stringify({ muscle: state.muscle, equipment: [...state.equipment] }));
    } catch (error) {
      // Then it's just not remembered.
    }
  }
  form.querySelectorAll("[data-finder-hidden]").forEach((input) => input.remove());

  // ---------- Every exercise ----------

  let exercises = null; // in the order they're listed, with what each is searched by and its row
  let loading = null;

  function prepare(library) {
    exercises = library.concat(data.yours.own).map((facts) => ({
      facts,
      item: window.ExerciseSearch.prepare(facts.names, facts.tags),
      row: data.yours.marked[facts.id] || facts.row,
    }));
  }

  function load() {
    loading = loading || fetch(data.library, { credentials: "same-origin" })
      .then((response) => {
        if (!response.ok) throw new Error(`The exercises didn't load: ${response.status}`);
        return response.json();
      })
      .then(prepare)
      .catch((error) => {
        loading = null; // so the next tap tries again
        throw error;
      });
    return loading;
  }

  // ---------- Finding ----------

  const filtering = () => Boolean(state.q.trim() || state.group || state.muscle || state.equipment.size);

  // Everything that fits, best first, whatever equipment it's done with.
  function fitting() {
    const typed = state.q.trim();
    const found = [];
    exercises.forEach((entry, index) => {
      const { facts, item } = entry;
      if (state.group && facts.group !== state.group) return;
      if (state.muscle && !(state.muscle in facts.fits)) return;
      const score = typed ? window.ExerciseSearch.score(item, state.q, skip) : 1;
      if (score) found.push({ entry, score, place: facts.fits[state.muscle] || 0, index });
    });
    found.sort((a, b) => b.score - a.score || a.place - b.place || a.index - b.index);
    return found.map(({ entry }) => entry);
  }

  function sentence(found) {
    const kinds = [...state.equipment].map((key) => data.equipment[key].toLowerCase());
    const where = state.muscle ? data.muscles[state.muscle] : data.groups[state.group];
    const words = `${found} ${kinds.length === 1 ? `${kinds[0].replace(/s$/, "")} ` : ""}${found === 1 ? "exercise" : "exercises"}`;
    return where ? `${words} for ${where.toLowerCase()}` : words;
  }

  function address() {
    const query = new URLSearchParams();
    if (state.q.trim()) query.set("q", state.q.trim());
    if (state.group) query.set("group", state.group);
    if (state.muscle) query.set("muscle", state.muscle);
    state.equipment.forEach((key) => query.append("equipment", key));
    const text = query.toString();
    return text ? `?${text}` : window.location.pathname;
  }

  // ---------- Showing ----------

  let unfinished = 0;

  // A long list goes in two parts, so the first screen of it never waits for the rest.
  function list(found) {
    window.clearTimeout(unfinished);
    matches.innerHTML = found.slice(0, AT_ONCE).map((entry) => entry.row).join("");
    if (found.length <= AT_ONCE) return;
    unfinished = window.setTimeout(() => {
      matches.insertAdjacentHTML("beforeend", found.slice(AT_ONCE).map((entry) => entry.row).join(""));
    }, 60);
  }

  function markPicks() {
    picks.forEach((pick) => {
      const { pick: kind, value } = pick.dataset;
      const active = kind === "muscle" ? state.muscle === value : state.equipment.has(value);
      pick.classList.toggle("is-active", active);
      if (active || (!value && kind === "muscle" && !state.muscle && !state.group) || (!value && kind === "equipment" && !state.equipment.size)) pick.setAttribute("aria-current", "true");
      else pick.removeAttribute("aria-current");
    });
    root.classList.toggle("is-searching", Boolean(state.q.trim()));
    const chosen = (name, words) => {
      root.querySelector(`[data-drop-name="${name}"] [data-drop-value]`).textContent = words || "Any";
    };
    chosen("muscle", data.muscles[state.muscle] || data.groups[state.group]);
    chosen("equipment", [...state.equipment].map((key) => data.equipment[key]).join(", "));
    wipe.hidden = !state.q;
  }

  function show() {
    if (!root.isConnected) return; // you've gone to another page
    const on = filtering();
    const all = on ? fitting() : exercises;
    const found = on ? all.filter((entry) => !state.equipment.size || state.equipment.has(kit(entry))) : [];
    const kinds = {};
    all.forEach((entry) => {
      kinds[kit(entry)] = (kinds[kit(entry)] || 0) + 1;
    });
    list(found);
    status.hidden = !on;
    matches.hidden = !on;
    browse.hidden = on;
    empty.hidden = !on || found.length > 0;
    count.textContent = sentence(found.length);
    if (!found.length && on) {
      const typed = state.q.trim();
      emptyTitle.textContent = typed ? `Nothing matches “${typed}”` : sentence(0).replace(/^0/, "No");
      emptyText.textContent = all.length ? "There are some with other equipment." : "Try fewer filters, or do it as your own exercise.";
      own.href = typed ? `${data.logUrl}?lift=${encodeURIComponent(typed)}` : data.logUrl;
      own.querySelector("span").textContent = typed ? `Do “${typed.length > 24 ? `${typed.slice(0, 23)}…` : typed}” anyway` : "Do your own exercise";
    }
    done.textContent = `Show ${found.length || all.length} ${(found.length || all.length) === 1 ? "exercise" : "exercises"}`;
    picks.forEach((pick) => {
      const { pick: kind, value } = pick.dataset;
      if (kind !== "equipment" || !value) return;
      pick.classList.toggle("is-none", !kinds[value] && !state.equipment.has(value));
      pick.querySelector("[data-drop-count]").textContent = kinds[value] || 0;
    });
    if (window.location.search !== address().replace(window.location.pathname, "")) {
      window.history.replaceState(window.history.state, "", address());
    }
  }

  // What you tapped lights up at once. The matches follow as soon as the exercises are here.
  function apply() {
    keep();
    markPicks();
    if (exercises) {
      show();
      return;
    }
    root.classList.add("is-waiting");
    load().then(show, () => window.location.assign(address())).finally(() => root.classList.remove("is-waiting"));
  }

  // ---------- Tapping and typing ----------

  function openSection(more) {
    const section = more.closest("section");
    const rows = section.querySelector(".ex-list");
    const group = more.dataset.finderMore;
    const finish = () => {
      section.classList.add("is-open");
      more.remove();
    };
    if (!group) {
      finish(); // your own lifts, which are all here already
      return;
    }
    load().then(() => {
      const here = new Set([...rows.children].map((row) => row.dataset.guide));
      const rest = exercises.filter(({ facts }) => facts.group === group && !here.has(facts.id));
      rows.insertAdjacentHTML("beforeend", rest.map((entry) => entry.row).join(""));
      finish();
    }, () => window.location.assign(more.href));
  }

  root.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey) return;
    const pick = event.target.closest("[data-pick]");
    const more = event.target.closest("[data-finder-more]");
    if (pick) {
      event.preventDefault();
      const { pick: kind, value } = pick.dataset;
      if (kind === "muscle") {
        state.muscle = state.muscle === value ? "" : value;
        state.group = "";
      } else if (!value) {
        state.equipment.clear();
      } else if (!state.equipment.delete(value)) {
        state.equipment.add(value);
      }
      apply();
    } else if (event.target.closest("[data-finder-clear]")) {
      event.preventDefault();
      state.q = "";
      search.value = "";
      state.group = "";
      state.muscle = "";
      state.equipment.clear();
      apply();
    } else if (more) {
      event.preventDefault();
      openSection(more);
    }
  });

  search.addEventListener("input", () => {
    state.q = search.value;
    apply();
  });
  wipe.addEventListener("click", () => {
    search.value = "";
    state.q = "";
    apply();
    search.focus();
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    search.blur(); // puts the phone's keyboard away so you can see what was found
  });

  root.querySelectorAll("[data-finder-more]").forEach((button) => {
    button.hidden = false;
  });
  root.classList.add("is-ready");
  // Coming back from another page, some browsers put your last search back in the box.
  window.addEventListener("pageshow", () => {
    if (search.value !== state.q) {
      state.q = search.value;
      apply();
    }
  });
  if (restored) {
    apply();
  } else {
    // Get everything while you're still looking, so the first tap has it.
    const soon = window.requestIdleCallback || ((job) => window.setTimeout(job, 300));
    soon(() => load().catch(() => {}));
  }
})();
