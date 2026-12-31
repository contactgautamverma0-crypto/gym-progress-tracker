/*
  Setting up a training day: choosing a muscle gives it a tab with its exercises, the usual ones ticked, and
  exercises you add yourself join the list. Without this script every muscle's exercises are shown.
*/
(() => {
  "use strict";

  const form = document.querySelector("[data-plan-form]");
  if (!form) return;
  const parts = [...form.querySelectorAll("[data-plan-part]")];
  const groups = new Map([...form.querySelectorAll("[data-plan-group]")].map((group) => [group.dataset.planGroup, group]));
  const extras = form.querySelector("[data-plan-extras]");
  const extra = form.querySelector("[data-plan-extra]");
  const key = (text) => text.trim().split(/\s+/).join(" ").toLowerCase();
  const boxes = (group) => [...group.querySelectorAll("input[type=checkbox]")];

  const bar = form.querySelector("[data-plan-bar]");
  const tabs = form.querySelector("[data-plan-tabs]");
  const muscles = bar.querySelector("[data-drop-value]");
  const status = form.querySelector("[data-plan-status]");
  const count = form.querySelector("[data-plan-count]");
  const kit = form.querySelector('[data-drop-name="gear"]');
  const kits = [...kit.querySelectorAll("[data-gear-pick]")];
  const done = kit.querySelector("[data-drop-close]");
  const copy = form.querySelector("[data-plan-copy]");
  const gear = new Set(); // no equipment picked means all of it
  const everything = new Set(); // the muscles showing more than their most common exercises
  const named = (each) => each.closest("label").querySelector(".drop__name").textContent;
  let now = "";

  // One muscle at a time, with its name lit up at the top. The rest are a tap away, and still get saved.
  function show() {
    const chosen = parts.filter((each) => each.checked);
    if (!chosen.some((each) => each.value === now)) now = chosen.length ? chosen[0].value : "";
    parts.forEach((each) => {
      const group = groups.get(each.value);
      group.hidden = each.value !== now;
      group.disabled = !each.checked; // so exercises for other muscles aren't sent
    });
    tabs.hidden = !chosen.length;
    bar.classList.toggle("has-tabs", chosen.length > 0);
    muscles.textContent = chosen.length ? "Edit" : "Choose";
    tabs.replaceChildren(...chosen.map((each) => {
      const tab = document.createElement("button");
      tab.type = "button";
      tab.className = "plan-tab";
      tab.dataset.planTab = each.value;
      tab.setAttribute("aria-pressed", String(each.value === now));
      tab.textContent = named(each);
      return tab;
    }));
    if (copy) copy.hidden = chosen.length > 0;
    filter();
  }

  // Each muscle starts with its most common exercises. The rest come with a tap, or by picking some equipment.
  function filter() {
    const group = groups.get(now);
    status.hidden = !group;
    if (!group) return;
    const rows = [...group.querySelectorAll(".plan-pick")];
    const ticked = rows.filter((row) => row.querySelector("input").checked).length;
    count.textContent = `${ticked} chosen`;
    kit.hidden = now === "cardio";
    const all = group.querySelector("[data-plan-all]");
    if (!all) return;
    let left = 0;
    let shown = 0;
    rows.forEach((row) => {
      const early = everything.has(now) || !("more" in row.dataset) || row.querySelector("input").checked;
      row.hidden = gear.size ? !gear.has(row.dataset.gear) : !early;
      if (!gear.size && !early) left += 1;
      if (!row.hidden) shown += 1;
    });
    all.hidden = !left;
    group.querySelector("[data-plan-none]").hidden = shown > 0;
    kits.forEach((button) => {
      const has = rows.filter((row) => row.dataset.gear === button.dataset.gearPick).length;
      const on = gear.has(button.dataset.gearPick);
      button.hidden = !has && !on;
      button.setAttribute("aria-pressed", String(on));
      button.querySelector("[data-drop-count]").textContent = has;
    });
    kit.querySelector("[data-drop-value]").textContent = kits.filter((button) => gear.has(button.dataset.gearPick))
      .map((button) => button.querySelector(".drop__name").textContent).join(", ") || kit.dataset.dropEmpty;
    const found = gear.size ? shown : rows.length;
    done.textContent = `Show ${found} ${found === 1 ? "exercise" : "exercises"}`;
  }

  parts.forEach((each) => {
    each.addEventListener("change", () => {
      const group = groups.get(each.value);
      if (each.checked && !boxes(group).some((box) => box.checked)) {
        boxes(group).slice(0, Number(group.dataset.usual)).forEach((box) => {
          box.checked = true;
        });
      }
    });
  });
  bar.addEventListener("change", show);
  tabs.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-plan-tab]");
    if (!tab) return;
    now = tab.dataset.planTab;
    show();
    tabs.querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
  });
  kits.forEach((button) => button.addEventListener("click", () => {
    if (!gear.delete(button.dataset.gearPick)) gear.add(button.dataset.gearPick);
    filter();
  }));
  groups.forEach((group, name) => {
    group.addEventListener("change", filter);
    group.querySelector("[data-plan-any]")?.addEventListener("click", () => {
      gear.clear();
      filter();
    });
    group.querySelector("[data-plan-all]")?.addEventListener("click", () => {
      everything.add(name);
      filter();
    });
    group.addEventListener("plan:show", () => { // one was ticked from the search box, so it has to be on screen
      now = name;
      gear.clear();
      show();
    });
  });

  // An exercise you type or pick is ticked if it's listed, and added if it isn't.
  function add() {
    const name = extra.value.trim();
    if (!name) return;
    extra.value = "";
    const listed = [...form.querySelectorAll('input[name="exercise"]')].find((box) => key(box.value) === key(name) && !box.matches(":disabled"));
    if (listed) {
      listed.checked = true;
      listed.closest("[data-plan-group]")?.dispatchEvent(new Event("plan:show"));
      listed.closest(".plan-pick").scrollIntoView({ block: "nearest" });
      return;
    }
    const row = document.createElement("label");
    row.className = "plan-pick";
    const box = document.createElement("input");
    box.className = "plan-pick__input";
    box.type = "checkbox";
    box.name = "exercise";
    box.value = name;
    box.checked = true;
    const blank = document.createElement("span");
    blank.className = "plan-pick__pic";
    const words = document.createElement("span");
    words.className = "plan-pick__name";
    words.textContent = name;
    const tick = document.createElement("span");
    tick.className = "plan-pick__tick";
    tick.setAttribute("aria-hidden", "true");
    const other = form.querySelector(".plan-pick__tick");
    if (other) tick.innerHTML = other.innerHTML;
    row.append(box, blank, words, tick);
    extras.append(row);
  }
  extra.addEventListener("change", () => window.setTimeout(add, 0));
  extra.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.defaultPrevented) return;
    event.preventDefault(); // adds it rather than saving the day
    add();
  });

  // ---------- Supersets ----------

  const pairing = form.querySelector("[data-plan-pairs]");
  const list = pairing.querySelector("[data-plan-pairs-list]");
  const ideas = pairing.querySelector("[data-plan-pairs-ideas]");
  const own = pairing.querySelector("[data-plan-pairs-own]");
  const [first, second] = ["first", "second"].map((which) => own.querySelector(`[data-pair-${which}]`));
  const opposite = JSON.parse(pairing.dataset.opposite);
  const cross = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"></path></svg>';
  let pairs = [...list.querySelectorAll("[data-pair]")].map((row) => [...row.querySelectorAll("input")].map((input) => input.value));

  // What's ticked now, each once, with which of the opposite muscles it's for.
  function ticked() {
    const found = new Map();
    form.querySelectorAll('input[name="exercise"]').forEach((box) => {
      if (box.checked && !box.matches(":disabled") && !found.has(key(box.value))) {
        found.set(key(box.value), { name: box.value, side: box.closest(".plan-pick").dataset.side || "" });
      }
    });
    return found;
  }

  const make = (tag, name, text) => {
    const each = document.createElement(tag);
    if (name) each.className = name;
    if (text) each.textContent = text;
    return each;
  };

  function pair(a, b) {
    pairs.push([a, b]);
    draw();
  }

  function draw() {
    const all = ticked();
    pairs = pairs.filter((each) => each.every((name) => all.has(key(name))));
    const busy = new Set(pairs.flat().map(key));
    const free = [...all.values()].filter(({ name }) => !busy.has(key(name)));
    pairing.hidden = all.size < 2;
    list.replaceChildren(...pairs.map((each, at) => {
      const row = make("li");
      each.forEach((name, half) => {
        const input = make("input");
        input.type = "hidden";
        input.name = half ? "superset_b" : "superset_a";
        input.value = name;
        row.append(input);
      });
      const remove = make("button", "icon-button");
      remove.type = "button";
      remove.innerHTML = cross;
      remove.setAttribute("aria-label", `Do ${each.join(" and ")} separately`);
      remove.addEventListener("click", () => {
        pairs.splice(at, 1);
        draw();
      });
      row.append(make("span", "", each.join(" + ")), remove);
      return row;
    }));
    // Opposite muscles, so one rests while the other works. Same order as supersets.py.
    const good = [];
    ["biceps", "quads", "chest"].forEach((side) => {
      const left = free.filter((each) => each.side === side);
      const right = free.filter((each) => each.side === opposite[side]);
      left.slice(0, right.length).forEach((each, at) => good.push([each.name, right[at].name]));
    });
    ideas.replaceChildren(...good.slice(0, Math.max(0, 2 - pairs.length)).map(([a, b]) => {
      const button = make("button", "plan-pairs__idea");
      button.type = "button";
      button.append(make("span", "", `${a} + ${b}`), make("strong", "", "Add"));
      button.addEventListener("click", () => pair(a, b));
      return button;
    }));
    own.hidden = free.length < 2;
    [[first, "Pick one"], [second, "And another"]].forEach(([select, words]) => {
      const was = select.value;
      select.replaceChildren(new Option(words, ""), ...free.map(({ name }) => new Option(name, name)));
      select.value = free.some(({ name }) => name === was) ? was : "";
    });
  }
  [first, second].forEach((select) => select.addEventListener("change", (event) => {
    event.stopPropagation();
    if (!first.value || !second.value) return;
    if (first.value === second.value) {
      select.value = "";
      return;
    }
    const chosen = [first.value, second.value];
    first.value = "";
    second.value = "";
    pair(...chosen);
  }));
  form.addEventListener("change", () => window.setTimeout(draw, 0)); // after the muscle's own changes
  extra.addEventListener("keydown", () => window.setTimeout(draw, 0));

  show();
  draw();
})();
