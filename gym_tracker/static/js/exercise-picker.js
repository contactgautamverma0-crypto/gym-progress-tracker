/*
  The drop-down for choosing an exercise: your own lifts first, then the whole library by body part.
  It narrows down as you type, with the same search as the exercise finder, and anything else you
  type is still fine. Without this script the box keeps the browser's plain suggestions.
*/
(() => {
  "use strict";

  const source = document.getElementById("picker-data");
  const boxes = [...document.querySelectorAll("[data-picker]")];
  if (!source || !window.ExerciseSearch) return;
  const { key, prepare, score } = window.ExerciseSearch;
  const data = JSON.parse(source.textContent);
  const skip = new Set(data.skip);

  const mine = data.yours.map((name) => ({ name, item: prepare(name, ""), group: "own", picture: "" }));
  let library = [];
  let loading = null;

  // The same file the finder uses, so it's usually in the browser already.
  function load() {
    loading = loading || fetch(data.library, { credentials: "same-origin" })
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
      .then((rows) => {
        const taken = new Set(data.yours.map(key));
        const parser = document.createElement("template");
        library = rows.filter((facts) => data.cardio || facts.group !== "cardio").map((facts) => {
          parser.innerHTML = facts.row;
          const image = parser.content.querySelector("img");
          const meta = parser.content.querySelector(".ex-row__meta");
          const [name] = facts.names.split("|");
          const entry = { name, item: prepare(facts.names, facts.tags), group: facts.group, picture: image ? image.getAttribute("src") : "", detail: meta ? meta.textContent : "" };
          if (facts.group === "cardio") entry.url = parser.content.querySelector("a").getAttribute("href"); // logged on its own page
          // Your lifts get the picture too, and are listed once.
          const own = mine.filter((lift) => facts.names.split("|").some((each) => key(each) === key(lift.name)));
          own.forEach((lift) => {
            lift.picture = entry.picture;
            lift.detail = entry.detail;
            lift.item = prepare([lift.name, ...facts.names.split("|")].join("|"), facts.tags);
          });
          return own.length || taken.has(key(name)) ? null : entry;
        }).filter(Boolean);
      })
      .catch(() => {
        loading = null; // your own lifts still work; opening it again tries once more
      });
    return loading;
  }

  const best = (entries, query) => entries
    .map((entry, index) => ({ entry, index, points: score(entry.item, query, skip) }))
    .filter((each) => each.points)
    .sort((a, b) => b.points - a.points || a.index - b.index)
    .map((each) => each.entry);

  // For the swap sheet, which comes and goes: yours first, then the rest.
  window.findExercises = async (query) => {
    await load();
    return [...best(mine, query).slice(0, 6), ...best(library, query).filter((entry) => !entry.url).slice(0, 20)];
  };

  boxes.forEach((box, number) => {
    const input = box.querySelector("input");
    const button = box.querySelector("[data-picker-open]");
    const list = document.createElement("div");
    list.className = "picker__list";
    list.id = `picker-list-${number}`;
    list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", "Exercises");
    list.hidden = true;
    box.append(list);
    input.removeAttribute("list");
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", list.id);
    button.hidden = false;
    let active = -1;
    let options = [];

    function option(entry) {
      const row = document.createElement("div");
      row.className = "picker__option";
      row.id = `${list.id}-${options.length}`;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", String(key(entry.name) === key(input.value)));
      row.dataset.name = entry.name;
      if (entry.url) row.dataset.url = entry.url;
      if (entry.picture) {
        const image = document.createElement("img");
        image.className = "picker__pic";
        image.alt = "";
        image.width = 44;
        image.height = 44;
        image.loading = "lazy";
        image.decoding = "async";
        image.src = entry.picture;
        row.append(image);
      } else {
        const blank = document.createElement("span");
        blank.className = "picker__pic";
        row.append(blank);
      }
      const words = document.createElement("span");
      words.className = "picker__words";
      const name = document.createElement("span");
      name.className = "picker__name";
      name.textContent = entry.name;
      words.append(name);
      if (entry.detail) {
        const detail = document.createElement("span");
        detail.className = "picker__detail";
        detail.textContent = entry.detail;
        words.append(detail);
      }
      row.append(words);
      options.push(row);
      return row;
    }

    function section(title, entries) {
      if (!entries.length) return null;
      const group = document.createElement("div");
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", title);
      const heading = document.createElement("div");
      heading.className = "picker__group";
      heading.setAttribute("aria-hidden", "true");
      heading.textContent = title;
      group.append(heading, ...entries.map(option));
      return group;
    }

    function fill(query) {
      options = [];
      active = -1;
      input.removeAttribute("aria-activedescendant");
      let sections;
      if (key(query)) {
        sections = [section("Your lifts", best(mine, query).slice(0, 8)), section("Exercises", best(library, query).slice(0, 40))];
      } else {
        sections = [section("Your lifts", mine), ...Object.entries(data.groups).map(([id, title]) => section(title, library.filter((entry) => entry.group === id)))];
      }
      sections = sections.filter(Boolean);
      if (!sections.length) {
        const none = document.createElement("p");
        none.className = "picker__none";
        none.textContent = "Not in the list, but you can log it with your own name.";
        sections = [none];
      }
      list.replaceChildren(...sections);
      list.scrollTop = 0;
    }

    function close() {
      if (list.hidden) return;
      list.hidden = true;
      box.classList.remove("is-open");
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    }

    function open(query) {
      fill(query);
      list.hidden = false;
      box.classList.add("is-open");
      input.setAttribute("aria-expanded", "true");
      list.scrollIntoView({ block: "nearest" });
      if (!library.length) {
        load().then(() => {
          if (!list.hidden && library.length) fill(box.dataset.all ? "" : input.value);
        });
      }
    }

    function choose({ name, url }) {
      if (url) {
        window.location.assign(url);
        return;
      }
      input.value = name;
      close();
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      close(); // the typing event opens it
    }

    function point(to) {
      if (!options.length) return;
      if (options[active]) options[active].classList.remove("is-active");
      active = (to + options.length) % options.length;
      const row = options[active];
      row.classList.add("is-active");
      row.scrollIntoView({ block: "nearest" });
      input.setAttribute("aria-activedescendant", row.id);
    }

    const whole = (yes) => {
      if (yes) box.dataset.all = "1";
      else delete box.dataset.all;
    };

    input.addEventListener("click", () => {
      if (!list.hidden) return;
      whole(true); // everything to begin with, until you type
      open("");
    });
    input.addEventListener("input", (event) => {
      if (!event.isTrusted) return; // filled in by the page, not typed
      whole(false);
      open(input.value);
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (list.hidden) {
          whole(true);
          open("");
        }
        point(active < 0 && event.key === "ArrowUp" ? -1 : active + (event.key === "ArrowDown" ? 1 : -1));
      } else if (event.key === "Enter" && !list.hidden && options[active]) {
        event.preventDefault();
        choose(options[active].dataset);
      } else if (event.key === "Escape" && !list.hidden) {
        event.preventDefault();
        close();
      } else if (event.key === "Tab") {
        close();
      }
    });
    // The arrow opens the list without bringing up the keyboard.
    button.addEventListener("click", () => {
      if (!list.hidden) {
        close();
        return;
      }
      whole(true);
      open("");
    });
    list.addEventListener("mousedown", (event) => event.preventDefault()); // keep the typing box focused
    list.addEventListener("click", (event) => {
      const row = event.target.closest("[role=option]");
      if (row) choose(row.dataset);
    });
    document.addEventListener("pointerdown", (event) => {
      if (!box.contains(event.target)) close();
    });
    box.addEventListener("focusin", () => load(), { once: true });
    button.addEventListener("pointerdown", () => load(), { once: true });
  });
})();
