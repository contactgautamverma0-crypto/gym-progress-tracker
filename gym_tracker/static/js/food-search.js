/*
  Foods show up with their pictures as you type. The everyday ones and the dishes are kept on the phone, so they're
  there straight away, forgive typos and need no signal. A moment after you stop typing, anything else the full
  list has is added underneath. Without this script, pressing search opens the results.
*/
(() => {
  "use strict";

  const input = document.getElementById("food-q");
  const box = document.querySelector("[data-food-results]");
  if (!input || !box || !window.ExerciseSearch) return;
  const { prepare, score } = window.ExerciseSearch;
  const form = input.form;
  const main = document.getElementById("main");
  const title = box.querySelector("h2");
  const list = box.querySelector("ul");
  const note = box.querySelector("[data-food-note]");
  const MOST = 25;
  const PAUSE = 400; // milliseconds after the last letter before asking the server
  const SLIP = 40; // fewer points than this is a typo, so the plainest name is the best guess
  const none = new Set();
  const usual = { title: title.textContent, rows: [...list.children], hidden: box.hidden };

  let foods = null;
  let loading = null;
  function load() {
    loading = loading || fetch(box.dataset.foodResults, { credentials: "same-origin" })
      .then((answer) => (answer.ok ? answer.json() : Promise.reject(new Error(String(answer.status)))))
      .then((rows) => {
        foods = rows.map(([name, other, portion, kcal, picture, id, dish]) => ({ name, portion, kcal, picture, id, dish, item: prepare(`${name}|${other}`, "") }));
      })
      .catch(() => { loading = null; }); // the server's results still come
    return loading;
  }
  input.addEventListener("focus", load);
  window.setTimeout(load, 1500);

  const chevron = () => {
    const made = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    made.setAttribute("class", "icon food-hit__chevron");
    made.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", box.dataset.chevron);
    made.append(use);
    return made;
  };
  const made = (tag, name, words = "") => {
    const each = document.createElement(tag);
    each.className = name;
    each.textContent = words;
    return each;
  };
  const sent = new URLSearchParams([...new FormData(form)].filter(([name]) => name !== "q")).toString();

  // The same as food_hit() in _macros.html.
  function row(food) {
    const item = made("li", "food-hit");
    const link = made("a", "food-hit__link");
    link.href = `/food/add/${food.id}?${food.dish ? `dish=${encodeURIComponent(food.dish)}&` : ""}${sent}`;
    const frame = made("span", `food-pic${food.picture.includes("/foods/i/") ? " food-pic--icon" : ""}`);
    const picture = document.createElement("img");
    Object.assign(picture, { alt: "", width: 240, height: 240, decoding: "async", src: food.picture });
    picture.addEventListener("error", () => picture.remove()); // no signal, and it hasn't been seen before
    frame.append(picture);
    const words = made("span", "food-hit__text");
    words.append(made("span", "food-hit__name", food.name), made("span", "food-hit__portion", food.portion));
    const kcal = made("span", "food-hit__kcal");
    if (food.kcal !== null) kcal.append(made("strong", "", food.kcal.toLocaleString("en-AU")), " kcal");
    link.append(frame, words, kcal, chevron());
    item.append(link);
    return item;
  }

  const nameOf = (item) => item.querySelector(".food-hit__name").textContent.toLowerCase();
  let asking = null;
  let pause = 0;

  async function more(typed) {
    asking = new AbortController();
    const url = new URL(form.action);
    url.searchParams.set("q", typed);
    url.searchParams.set("rows", "1");
    new URLSearchParams(sent).forEach((value, name) => url.searchParams.set(name, value));
    try {
      const answer = await fetch(url, { credentials: "same-origin", redirect: "error", signal: asking.signal });
      if (!answer.ok) throw new Error(String(answer.status));
      const rest = document.createElement("template");
      rest.innerHTML = await answer.text();
      if (input.value.trim() !== typed) return;
      const shown = new Set([...list.children].map(nameOf));
      list.append(...[...rest.content.querySelectorAll(".food-hit")].filter((each) => !shown.has(nameOf(each))));
      say(list.children.length ? "" : `No foods match "${typed}". Try fewer or simpler words.`);
    } catch (error) {
      if (error.name !== "AbortError" && input.value.trim() === typed) say(list.children.length ? "" : "Nothing kept on this phone matches, and the full list needs signal.");
    }
  }

  function say(words) {
    note.textContent = words;
    note.hidden = !words;
  }

  function look() {
    const typed = input.value.trim();
    window.clearTimeout(pause);
    if (asking) asking.abort();
    asking = null;
    main.classList.toggle("is-finding", Boolean(typed));
    if (!typed) {
      title.textContent = usual.title;
      list.replaceChildren(...usual.rows);
      box.hidden = usual.hidden;
      say("");
      return;
    }
    box.hidden = false;
    title.textContent = "Foods";
    const found = (foods || [])
      .map((food, index) => ({ food, index, points: score(food.item, typed, none) + (food.name.toLowerCase() === `${typed.toLowerCase()}s` ? 30 : 0) }))
      .filter((each) => each.points)
      .sort((a, b) => b.points - a.points || (b.points < SLIP && a.food.name.length - b.food.name.length) || a.index - b.index)
      .slice(0, MOST);
    list.replaceChildren(...found.map((each) => row(each.food)));
    say(found.length ? "" : "Looking");
    if (!foods) load().then(() => foods && input.value.trim() === typed && look());
    if (typed.length > 2) pause = window.setTimeout(more, PAUSE, typed);
    else if (!found.length && foods) say("Keep typing");
  }
  input.addEventListener("input", () => {
    look();
    window.scrollTo(0, 0);
  });

  // They're showing already, so search just puts the keyboard away.
  form.addEventListener("submit", (event) => {
    if (!input.value.trim()) return;
    event.preventDefault();
    event.stopPropagation();
    input.blur();
  });

  // Coming back from a food finds what you'd typed.
  list.addEventListener("click", (event) => {
    if (!(event.target instanceof Element && event.target.closest("a")) || !input.value.trim()) return;
    const back = new URL(form.action);
    back.searchParams.set("q", input.value.trim());
    new URLSearchParams(sent).forEach((value, name) => back.searchParams.set(name, value));
    window.history.replaceState(window.history.state, "", back.pathname + back.search);
  }, true);
})();
