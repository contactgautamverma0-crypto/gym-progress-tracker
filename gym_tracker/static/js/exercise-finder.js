/*
  The exercise finder: searches as you type and filters as you tap.

  Every exercise is one row, listed under its body part. When a filter is on, the
  matching rows move into a single list, best match first, and move back when it's
  cleared. The address keeps up, so a filtered page can be bookmarked or shared.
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
  const picks = [...root.querySelectorAll("[data-pick]")];
  const params = new URLSearchParams(window.location.search);

  const allowed = (names, value) => (value && Object.prototype.hasOwnProperty.call(names, value) ? value : "");
  const state = {
    q: search.value,
    group: allowed(data.groups, params.get("group")),
    muscle: allowed(data.muscles, params.get("muscle")),
    equipment: new Set(params.getAll("equipment").filter((key) => allowed(data.equipment, key))),
  };
  form.querySelectorAll("[data-finder-hidden]").forEach((input) => input.remove());

  // Each row, with what it's searched by. Rows are put back in this order.
  const { order } = data;
  const rows = new Map();
  root.querySelectorAll("[data-guide]").forEach((row) => {
    const facts = data.exercises[row.dataset.guide];
    if (facts) rows.set(row.dataset.guide, { row, facts, item: window.ExerciseSearch.prepare(facts.names, facts.tags) });
  });
  const homes = new Map();
  Object.keys(data.groups).concat("own").forEach((group) => {
    const heading = document.getElementById(`ex-${group}`);
    if (heading) homes.set(group, heading.closest("section").querySelector("[data-finder-section]"));
  });

  const filtering = () => Boolean(state.q.trim() || state.group || state.muscle || state.equipment.size);

  // How well one exercise fits, or 0. `kinds` can be left out to see what other equipment would find.
  function fit({ facts, item }, kinds = state.equipment) {
    if (state.group && facts.group !== state.group) return 0;
    if (state.muscle && !facts.fits.includes(state.muscle)) return 0;
    if (kinds.size && !kinds.has(facts.equipment)) return 0;
    return state.q.trim() ? window.ExerciseSearch.score(item, state.q, skip) : 1;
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

  function apply() {
    const on = filtering();
    const found = [];
    order.forEach((slug, index) => {
      const entry = rows.get(slug);
      if (!entry) return;
      const score = on ? fit(entry) : 0;
      if (score) found.push({ entry, score, index });
    });
    found.sort((a, b) => b.score - a.score || a.index - b.index);
    const chosen = new Set(found.map(({ entry }) => entry.row));

    // Everything that isn't a match goes home, in order, then the matches go in the list. Moving
    // rows makes the page lay itself out again, so leave them be when they're already in place.
    if (matches.childElementCount) {
      order.forEach((slug) => {
        const entry = rows.get(slug);
        if (entry && !chosen.has(entry.row)) homes.get(entry.facts.group).append(entry.row);
      });
    }
    if (found.length || matches.childElementCount) matches.replaceChildren(...found.map(({ entry }) => entry.row));

    root.classList.toggle("is-searching", Boolean(state.q.trim()));
    root.classList.toggle("has-muscle", picks.some((pick) => pick.dataset.pick === "muscle" && pick.dataset.value === state.muscle));
    status.hidden = !on;
    matches.hidden = !on;
    browse.hidden = on;
    empty.hidden = !on || found.length > 0;
    wipe.hidden = !state.q;
    count.textContent = sentence(found.length);
    if (!found.length && on) {
      const typed = state.q.trim();
      emptyTitle.textContent = typed ? `Nothing matches “${typed}”` : sentence(0).replace(/^0/, "No");
      const others = state.equipment.size && [...rows.values()].some((entry) => fit(entry, new Set()));
      emptyText.textContent = others ? "There are some with other equipment." : "Try fewer filters, or log it as your own exercise.";
      own.href = typed ? `${data.logUrl}?exercise=${encodeURIComponent(typed)}` : data.logUrl;
      own.querySelector("span").textContent = typed ? `Log “${typed.length > 24 ? `${typed.slice(0, 23)}…` : typed}” anyway` : "Log your own exercise";
    }

    picks.forEach((pick) => {
      const { pick: kind, value } = pick.dataset;
      const active = kind === "muscle" ? state.muscle === value : state.equipment.has(value);
      pick.classList.toggle("is-active", active);
      if (active) pick.setAttribute("aria-current", "true");
      else pick.removeAttribute("aria-current");
      if (kind === "equipment") {
        const any = [...rows.values()].some((entry) => fit(entry, new Set([value])));
        pick.classList.toggle("is-none", !any && !active);
      }
    });
    if (window.location.search !== address().replace(window.location.pathname, "")) {
      window.history.replaceState(window.history.state, "", address());
    }
  }

  // ---------- Tapping and typing ----------

  root.addEventListener("click", (event) => {
    const pick = event.target.closest("[data-pick]");
    if (pick && !event.metaKey && !event.ctrlKey && !event.shiftKey) {
      event.preventDefault();
      const { pick: kind, value } = pick.dataset;
      if (kind === "muscle") {
        state.muscle = state.muscle === value ? "" : value;
        state.group = "";
      } else if (!state.equipment.delete(value)) {
        state.equipment.add(value);
      }
      apply();
      return;
    }
    if (event.target.closest("[data-finder-clear]")) {
      event.preventDefault();
      state.q = "";
      search.value = "";
      state.group = "";
      state.muscle = "";
      state.equipment.clear();
      apply();
      return;
    }
    const more = event.target.closest("[data-finder-more]");
    if (more) {
      more.closest("section").classList.add("is-open");
      more.remove();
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
  apply();
})();
