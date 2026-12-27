// The food scanner's page: take a photo, pick what it is, check the portion, come back for the next food.
//
// food-model.js does the recognising, on the phone. Your photo is never uploaded. The guesses are kept
// in sessionStorage while you add each food, so you come back to them.
//
// It also learns from you: when you add a food, the 512 numbers that describe your photo are kept in
// localStorage with its name, so the same meal is recognised more easily next time. The photo isn't kept.

const MOST = 1280; // photos are shrunk to this many pixels a side when they're opened
const FIRST = 5; // guesses shown to begin with
const KEPT = 12; // guesses kept for each look at the photo
const SURE = 0.5;
const SPOT = 0.45; // how much of the photo's shorter side a tap looks at
const RESULTS = "food-scan-results";
const MOST_LEARNED = 200;

const root = document.querySelector("[data-scanner]");
if (root) start(root);

function start(root) {
  const find = (name) => root.querySelector(`[data-scan-${name}]`);
  const stage = find("stage");
  const photo = find("photo");
  const tap = find("tap");
  const spotMark = find("spot");
  const busy = find("busy");
  const errorBox = find("error");
  const retry = find("retry");
  const results = find("results");
  const list = find("guesses");
  const more = find("more");
  const params = new URLSearchParams(location.search);
  const learnedKey = `food-scan-learned-${root.dataset.who}`;

  let model = null; // the scanner, once it's loaded
  let loading = null;
  let choices = null; // what to log for each food
  let compare = null;
  let picture = null; // the photo, as a canvas
  let again = null; // what "Try again" does
  let expanded = false;
  let working = false;
  // { photo, day, looks: [{ spot: {x, y} or null, food, guesses, numbers }], at, added: [labels] }
  let state = null;

  // ---------- Loading ----------

  function setBusy(message, firstTime = false) {
    busy.hidden = !message;
    find("note").hidden = !firstTime;
    if (message && find("status").textContent !== message) find("status").textContent = message;
  }

  function loadChoices() {
    if (!choices) {
      choices = fetch(root.dataset.choices).then((response) => {
        if (!response.ok) throw new Error(`The food list didn't download (${response.status}).`);
        return response.json();
      });
      choices.catch(() => {
        choices = null;
      });
    }
    return choices;
  }

  async function saved() {
    try {
      return Boolean(await caches.match(root.dataset.vision)) && Boolean(await caches.match(root.dataset.own));
    } catch (error) {
      return false; // no caches here, like in some private windows
    }
  }

  function loadModel() {
    if (!loading) {
      loading = (async () => {
        const kept = await saved();
        const code = await import(root.dataset.scannerCode);
        compare = code.alike;
        const files = {
          ...root.dataset,
          bytes: Number(root.dataset.bytes),
        };
        model = await code.loadFoodModel(files, (share) => {
          if (!working) return;
          if (kept || share >= 1) setBusy("Getting the scanner ready…");
          else setBusy(`Downloading the scanner… ${Math.floor(share * 100)}%`, true);
        });
        return model;
      })();
      loading.catch(() => {
        loading = null;
      });
    }
    return loading;
  }

  // ---------- Learning from what you add ----------

  function pack(numbers) {
    const most = Math.max(...numbers.map(Math.abs));
    return btoa(String.fromCharCode(...numbers.map((value) => Math.round((value / most) * 127) + 128)));
  }

  function unpack(text) {
    const values = Array.from(atob(text), (letter) => letter.charCodeAt(0) - 128);
    const length = Math.hypot(...values);
    return values.map((value) => value / length);
  }

  function readLearned() {
    try {
      const kept = JSON.parse(localStorage.getItem(learnedKey) || "[]");
      return Array.isArray(kept) ? kept : [];
    } catch (error) {
      return [];
    }
  }

  function learn(label, numbers) {
    if (!numbers) return;
    const kept = readLearned().filter((item) => item.numbers !== numbers);
    kept.push({ label, numbers });
    try {
      localStorage.setItem(learnedKey, JSON.stringify(kept.slice(-MOST_LEARNED)));
    } catch (error) {
      // Private windows can refuse storage; it just won't remember
    }
  }

  // How much to lift each food, going by your own photos of it. Worked out from how alike photos of the
  // same dish are, and photos of different ones: 0.68 is as likely either way, 0.95 is nearly certain.
  function lifts() {
    const kept = readLearned().map(({ label, numbers }) => ({ label, numbers: unpack(numbers) }));
    let found = null;
    return (label, numbers) => {
      if (!found) {
        found = new Map();
        for (const item of kept) {
          const lift = Math.min(4, Math.max(0, (compare(item.numbers, numbers) - 0.68) * 15));
          found.set(item.label, Math.max(lift, found.get(item.label) || 0));
        }
      }
      return found.get(label) || 0;
    };
  }

  function showLearned() {
    find("learned").hidden = readLearned().length === 0;
  }

  // ---------- The photo ----------

  function shrink(source) {
    const scale = Math.min(1, MOST / Math.max(source.width, source.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(source.width * scale));
    canvas.height = Math.max(1, Math.round(source.height * scale));
    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(source, 0, 0, canvas.width, canvas.height);
    return canvas;
  }

  async function open(address) {
    const image = new Image();
    image.src = address;
    await image.decode();
    return image;
  }

  async function decode(file) {
    if ("createImageBitmap" in window) {
      try {
        const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
        const canvas = shrink(bitmap);
        bitmap.close();
        return canvas;
      } catch (error) {
        // Some browsers can't open HEIC this way, but can as an image
      }
    }
    const address = URL.createObjectURL(file);
    try {
      return shrink(await open(address));
    } finally {
      URL.revokeObjectURL(address);
    }
  }

  function showPhoto(address, width, height) {
    photo.src = address;
    photo.hidden = false;
    find("placeholder").hidden = true;
    stage.classList.add("has-photo");
    stage.style.setProperty("--ratio", String(width / height));
  }

  function around({ x, y }) {
    const side = Math.min(picture.width, picture.height) * SPOT;
    const inside = (at, most) => Math.min(Math.max(0, at - side / 2), most - side);
    return { x: inside(x * picture.width, picture.width), y: inside(y * picture.height, picture.height), width: side, height: side };
  }

  // ---------- Scanning ----------

  function fail(message, action) {
    errorBox.hidden = !message;
    find("error-text").textContent = message || "";
    again = action || null;
    retry.hidden = !action;
  }

  const nextFrame = () => new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve, 0)));

  // Looks at the whole photo, or the part around a spot.
  async function look(spot) {
    if (working) return;
    working = true;
    fail("");
    setBusy("Looking at your food…");
    try {
      const [scanner] = await Promise.all([model || loadModel(), loadChoices()]);
      setBusy(spot ? "Looking closer…" : "Looking at your food…");
      await nextFrame(); // so the message shows before the phone gets busy
      const seen = await scanner.look(picture, { area: spot && around(spot), bonus: lifts() });
      const found = {
        spot,
        food: seen.food,
        guesses: seen.guesses.slice(0, KEPT).map(({ label, chance }) => ({ label, chance: Number(chance.toFixed(4)) })),
        numbers: pack(seen.vector),
      };
      if (spot) state.looks = [state.looks[0], found];
      else state = { photo: photo.src, day: root.dataset.day, looks: [found], added: [] };
      state.at = state.looks.length - 1;
      expanded = false;
      save();
      await render();
      if (!spot) results.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (error) {
      console.error(error);
      fail("The scanner didn't load. Check your connection, then try again.", () => look(spot));
    } finally {
      working = false;
      setBusy("");
    }
  }

  async function scan(file) {
    if (working) return;
    fail("");
    results.hidden = true;
    find("tip").hidden = true;
    tap.hidden = true;
    find("placeholder").hidden = true;
    setBusy("Opening your photo…");
    try {
      picture = await decode(file);
    } catch (error) {
      setBusy("");
      if (photo.hidden) find("placeholder").hidden = false;
      fail("That photo didn't open. Try a different one, or search for the food instead.");
      return;
    }
    state = null;
    showPhoto(picture.toDataURL("image/jpeg", 0.85), picture.width, picture.height);
    await look(null);
  }

  // ---------- Results ----------

  function save() {
    try {
      sessionStorage.setItem(RESULTS, JSON.stringify(state));
    } catch (error) {
      // Private windows can refuse storage; the guesses just won't come back
    }
    // Going back, or opening the page again, shows these results
    const here = new URL(location.href);
    here.searchParams.delete("added");
    here.searchParams.set("restore", "1");
    history.replaceState(history.state, "", here);
  }

  function linkFor(label, choice, chance) {
    const { day, meal } = root.dataset;
    if (!choice.food) {
      const url = new URL(root.dataset.search, location.href);
      url.searchParams.set("q", choice.name);
      url.searchParams.set("day", day);
      if (meal) url.searchParams.set("meal", meal);
      return url.pathname + url.search;
    }
    const back = new URL(location.pathname, location.href);
    back.searchParams.set("day", day);
    if (meal) back.searchParams.set("meal", meal);
    back.searchParams.set("restore", "1");
    back.searchParams.set("added", label);
    const url = new URL(root.dataset.add.replace("FOOD_ID", choice.food), location.href);
    url.searchParams.set("scan", label);
    url.searchParams.set("confidence", String(Math.max(1, Math.round(chance * 100))));
    url.searchParams.set("day", day);
    if (meal) url.searchParams.set("meal", meal);
    url.searchParams.set("next", back.pathname + back.search);
    return url.pathname + url.search;
  }

  function element(tag, name, text) {
    const item = document.createElement(tag);
    item.className = name;
    if (text !== undefined) item.textContent = text;
    return item;
  }

  function card(choice, { label, chance }, first) {
    const added = state.added.includes(label);
    const item = element("li", `scan-guess${first ? " is-top" : ""}${added ? " is-added" : ""}`);
    const link = element("a", "scan-guess__link");
    link.href = linkFor(label, choice, chance);
    const tile = element("span", `food-pic${choice.icon ? " food-pic--icon" : ""}`);
    const image = new Image(240, 240);
    image.src = choice.picture;
    image.alt = "";
    tile.append(image);
    const text = element("span", "scan-guess__text");
    let detail = "Search for it";
    if (added) detail = "Added. Tap to add more.";
    else if (choice.food) detail = `${choice.serving}${choice.kcal == null ? "" : ` · ${choice.kcal} kcal`}`;
    text.append(element("span", "scan-guess__name", choice.name), element("span", "scan-guess__detail", detail));
    const percent = chance < 0.01 ? "<1%" : `${Math.round(chance * 100)}%`;
    const meter = element("span", "scan-guess__chance", added ? "✓" : percent);
    meter.setAttribute("aria-label", added ? "Added" : `${percent} likely`);
    link.append(tile, text, meter);
    item.append(link);
    return item;
  }

  async function render() {
    const known = await loadChoices();
    const { spot, food, guesses } = state.looks[state.at];
    const best = guesses[0];
    const heading = find("heading");
    const hint = find("hint");
    if (!food) heading.textContent = "I can't see any food here";
    else if (best.chance >= SURE) heading.textContent = `${known[best.label].name}?`;
    else heading.textContent = "Is it one of these?";
    hint.hidden = food;
    hint.textContent = food ? "" : "Try again closer, with more light. If it is food, it might be one of these.";
    const shown = guesses.slice(0, expanded ? KEPT : FIRST);
    list.replaceChildren(...shown.map((guess, at) => card(known[guess.label], guess, at === 0 && food && guess.chance >= SURE)));
    more.hidden = expanded || guesses.length <= FIRST;
    find("finish").hidden = state.added.length === 0;
    find("whole").hidden = !spot;
    spotMark.hidden = !spot;
    if (spot) {
      const area = around(spot);
      spotMark.style.left = `${(area.x / picture.width) * 100}%`;
      spotMark.style.top = `${(area.y / picture.height) * 100}%`;
      spotMark.style.width = `${(area.width / picture.width) * 100}%`;
      spotMark.style.height = `${(area.height / picture.height) * 100}%`;
    }
    tap.hidden = false;
    find("tip").hidden = false;
    results.hidden = false;
    find("take-text").textContent = "Take another photo";
    find("buttons").classList.add("is-after");
    root.querySelector(".scanner__take").classList.replace("button--primary", "button--secondary");
  }

  // ---------- Buttons ----------

  root.querySelectorAll("[data-scan-input]").forEach((input) => {
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      input.value = "";
      if (file) scan(file);
    });
  });

  tap.addEventListener("click", (event) => {
    if (!state || !picture) return;
    const box = photo.getBoundingClientRect();
    // From a keyboard there's no point to look at, so it looks at the middle
    const typed = event.detail === 0 && !event.clientX && !event.clientY;
    const spot = typed
      ? { x: 0.5, y: 0.5 }
      : { x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height };
    look(spot);
  });

  find("whole").addEventListener("click", () => {
    state.at = 0;
    expanded = false;
    save();
    render();
  });

  more.addEventListener("click", () => {
    expanded = true;
    render();
    const next = list.children[FIRST];
    if (next) next.querySelector("a").focus({ preventScroll: true });
  });

  retry.addEventListener("click", () => {
    if (again) again();
  });

  find("forget").addEventListener("click", () => {
    try {
      localStorage.removeItem(learnedKey);
    } catch (error) {
      // Nothing was kept
    }
    showLearned();
  });

  // ---------- Coming back from adding a food ----------

  async function restore() {
    let kept = null;
    try {
      kept = JSON.parse(sessionStorage.getItem(RESULTS) || "null");
    } catch (error) {
      return;
    }
    if (!kept || !kept.photo || !Array.isArray(kept.looks) || !kept.looks.length) return;
    state = kept;
    picture = shrink(await open(state.photo));
    showPhoto(state.photo, picture.width, picture.height);
    const added = params.get("added");
    if (added && !state.added.includes(added)) {
      state.added.push(added);
      learn(added, state.looks[state.at].numbers);
    }
    save();
    showLearned();
    await render();
  }

  showLearned();
  if (params.get("restore") === "1") restore().catch(() => {});
  // Once it's been downloaded, get it ready while you're framing the photo
  saved().then((kept) => {
    if (kept) loadModel().catch(() => {});
  });
}
