// Food scanner: runs the trained model on the phone with ONNX Runtime Web.
// The photo never leaves the device. Loaded as a module on the scan page only.
//
// The model gives two answers: which dish this is (one of Food-101's), and which everyday
// foods it can see (FoodSeg103's), so a plate of chicken, rice and broccoli works too.
// While you add each food, the results are kept in sessionStorage, so you come back to them.

const SIZE = 224;
const MEAN = [0.485, 0.456, 0.406];
const STD = [0.229, 0.224, 0.225];
const UNSURE = 0.35; // below this, the top dish is shown as a maybe
const SEEN = 0.3; // foods at least this likely are listed
const MAX_FOODS = 6;
const STORE = "food-scan-results";

const root = document.querySelector("[data-scanner]");
if (root) start(root);

function readJson(id, fallback) {
  try {
    return JSON.parse(document.getElementById(id).textContent);
  } catch (error) {
    return fallback;
  }
}

function start(root) {
  const labels = readJson("scan-labels", []);
  const choices = readJson("scan-choices", {});
  const foodLabels = readJson("ingredient-labels", []);
  const foodChoices = readJson("ingredient-choices", {});
  const find = (name) => root.querySelector(`[data-scan-${name}]`);
  const photo = find("photo");
  const placeholder = find("placeholder");
  const busy = find("busy");
  const status = find("status");
  const results = find("results");
  const dishList = find("guesses");
  const dishGroup = find("dishes-group");
  const foodList = find("foods");
  const foodGroup = find("foods-group");
  const heading = find("heading");
  const errorBox = find("error");
  const done = find("done");
  const params = new URLSearchParams(location.search);
  let ort = null;
  let session = null;
  let loading = null;
  let photoUrl = null;
  let state = null; // { dishes: [{label, chance}], foods: [{label, chance}], photo, added: [] }

  function setBusy(message) {
    busy.hidden = !message;
    if (message) status.textContent = message;
  }

  function showError(message) {
    errorBox.hidden = !message;
    errorBox.textContent = message || "";
  }

  function save() {
    try {
      sessionStorage.setItem(STORE, JSON.stringify(state));
    } catch (error) {
      try {
        sessionStorage.setItem(STORE, JSON.stringify({ ...state, photo: null })); // too big with the photo
      } catch (ignored) {
        // Private browsing can refuse storage; the results just won't come back
      }
    }
  }

  function restore() {
    try {
      return JSON.parse(sessionStorage.getItem(STORE) || "null");
    } catch (error) {
      return null;
    }
  }

  async function download(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`The model didn't download (${response.status}).`);
    const total = Number(response.headers.get("Content-Length")) || 0;
    if (!response.body || !total) return new Uint8Array(await response.arrayBuffer());
    const reader = response.body.getReader();
    const bytes = new Uint8Array(total);
    let received = 0;
    for (;;) {
      const { done: finished, value } = await reader.read();
      if (finished) break;
      bytes.set(value, received);
      received += value.length;
      setBusy(`Downloading the food model… ${Math.round((received / total) * 100)}%`);
    }
    return bytes;
  }

  async function loadModel() {
    if (session) return session;
    if (!loading) {
      loading = (async () => {
        setBusy("Loading the food model…");
        ort = await import(root.dataset.runtime);
        ort.env.wasm.wasmPaths = root.dataset.wasmPath;
        ort.env.wasm.numThreads = 1; // threads need cross-origin isolation, which this site doesn't use
        ort.env.wasm.proxy = false;
        const bytes = await download(root.dataset.model);
        setBusy("Getting the model ready…");
        session = await ort.InferenceSession.create(bytes, { executionProviders: ["wasm"] });
        return session;
      })();
    }
    try {
      return await loading;
    } catch (error) {
      loading = null;
      throw error;
    }
  }

  async function decode(file) {
    if ("createImageBitmap" in window) {
      try {
        return await createImageBitmap(file, { imageOrientation: "from-image" });
      } catch (error) {
        // Some browsers can't decode HEIC this way; fall back to an <img>
      }
    }
    const image = new Image();
    image.src = URL.createObjectURL(file);
    await image.decode();
    return image;
  }

  // Draws the centre square of a picture at `size`, halving big photos in steps first so the
  // shrink is smooth like the training code's.
  function centreSquare(picture, size, share) {
    const side = Math.min(picture.width, picture.height) * share;
    let source = picture;
    let sx = (picture.width - side) / 2;
    let sy = (picture.height - side) / 2;
    let sw = side;
    while (sw > size * 2) {
      const half = Math.round(sw / 2);
      const step = document.createElement("canvas");
      step.width = step.height = half;
      const stepContext = step.getContext("2d");
      stepContext.imageSmoothingQuality = "high";
      stepContext.drawImage(source, sx, sy, sw, sw, 0, 0, half, half);
      source = step;
      sx = sy = 0;
      sw = half;
    }
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = size;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    context.imageSmoothingQuality = "high";
    context.drawImage(source, sx, sy, sw, sw, 0, 0, size, size);
    return canvas;
  }

  // The same preparation as training's test photos: shorter side to 256, centre 224 x 224,
  // then ImageNet's mean and standard deviation.
  function toTensor(picture) {
    const { data } = centreSquare(picture, SIZE, SIZE / 256).getContext("2d").getImageData(0, 0, SIZE, SIZE);
    const plane = SIZE * SIZE;
    const floats = new Float32Array(3 * plane);
    for (let i = 0, p = 0; i < plane; i += 1, p += 4) {
      floats[i] = (data[p] / 255 - MEAN[0]) / STD[0];
      floats[i + plane] = (data[p + 1] / 255 - MEAN[1]) / STD[1];
      floats[i + 2 * plane] = (data[p + 2] / 255 - MEAN[2]) / STD[2];
    }
    return new ort.Tensor("float32", floats, [1, 3, SIZE, SIZE]);
  }

  function topDishes(logits, count) {
    const values = Array.from(logits);
    const max = Math.max(...values);
    const exps = values.map((value) => Math.exp(value - max));
    const sum = exps.reduce((a, b) => a + b, 0);
    return exps
      .map((value, index) => ({ label: labels[index], chance: value / sum }))
      .sort((a, b) => b.chance - a.chance)
      .slice(0, count);
  }

  // Foods the model can see, most likely first. Two labels for the same food (kelp and seaweed)
  // count once, and garnishes the page didn't send a choice for are skipped.
  function seenFoods(logits) {
    const best = new Map();
    Array.from(logits).forEach((value, index) => {
      const label = foodLabels[index];
      const choice = foodChoices[label];
      if (!choice) return;
      const chance = 1 / (1 + Math.exp(-value));
      const current = best.get(choice.food);
      if (chance >= SEEN && (!current || chance > current.chance)) best.set(choice.food, { label, chance });
    });
    return [...best.values()].sort((a, b) => b.chance - a.chance).slice(0, MAX_FOODS);
  }

  function linkFor(choice, chance) {
    const back = new URL(location.href);
    back.search = "";
    back.searchParams.set("day", root.dataset.day);
    if (root.dataset.meal) back.searchParams.set("meal", root.dataset.meal);
    back.searchParams.set("restore", "1");
    if (!choice.food) {
      const url = new URL(root.dataset.search, location.href);
      url.searchParams.set("q", choice.search);
      url.searchParams.set("day", root.dataset.day);
      if (root.dataset.meal) url.searchParams.set("meal", root.dataset.meal);
      return url.pathname + url.search;
    }
    back.searchParams.set("added", choice.scan);
    const url = new URL(root.dataset.add.replace("FOOD_ID", choice.food), location.href);
    url.searchParams.set("portion", choice.portion);
    url.searchParams.set("count", choice.count);
    url.searchParams.set("scan", choice.scan);
    url.searchParams.set("confidence", String(Math.round(chance * 100)));
    url.searchParams.set("day", root.dataset.day);
    if (root.dataset.meal) url.searchParams.set("meal", root.dataset.meal);
    url.searchParams.set("next", back.pathname + back.search);
    return url.pathname + url.search;
  }

  function card(choice, chance, highlight) {
    const added = choice.scan && state.added.includes(choice.scan);
    const item = document.createElement("li");
    item.className = "scan-guess" + (highlight ? " is-top" : "") + (added ? " is-added" : "");
    const link = document.createElement("a");
    link.className = "scan-guess__link";
    link.href = linkFor(choice, chance);
    const text = document.createElement("span");
    text.className = "scan-guess__text";
    const name = document.createElement("span");
    name.className = "scan-guess__name";
    name.textContent = choice.name;
    const detail = document.createElement("span");
    detail.className = "scan-guess__detail";
    if (added) detail.textContent = "Added. Tap to add more.";
    else if (choice.food) detail.textContent = `${choice.serving}${choice.kcal != null ? ` · ${choice.kcal} kcal` : ""}`;
    else detail.textContent = "Search for it";
    text.append(name, detail);
    const meter = document.createElement("span");
    meter.className = "scan-guess__chance";
    meter.textContent = added ? "✓" : `${Math.round(chance * 100)}%`;
    meter.setAttribute("aria-label", added ? "Added" : `${Math.round(chance * 100)}% sure`);
    const bar = document.createElement("span");
    bar.className = "scan-guess__bar";
    bar.style.setProperty("--chance", chance.toFixed(3));
    bar.setAttribute("aria-hidden", "true");
    link.append(text, meter, bar);
    item.append(link);
    return item;
  }

  function render() {
    const dishes = state.dishes;
    const foods = state.foods;
    const sure = dishes.length > 0 && dishes[0].chance >= UNSURE;
    heading.textContent = sure ? "Is it one of these dishes?" : "Or one of these dishes?";
    dishList.replaceChildren(
      ...dishes.map(({ label, chance }, position) => {
        const choice = choices[label] || { name: label.replace(/_/g, " "), search: label.replace(/_/g, " ") };
        return card(choice, chance, position === 0 && sure && (!foods.length || chance >= foods[0].chance));
      })
    );
    foodList.replaceChildren(...foods.map(({ label, chance }) => card(foodChoices[label], chance, false)));
    foodGroup.hidden = foods.length === 0;
    // Whichever answer the model is surer of goes first
    const dishesFirst = sure && (!foods.length || dishes[0].chance >= foods[0].chance);
    if (dishesFirst) results.prepend(dishGroup);
    else results.prepend(foodGroup);
    if (!foods.length && !sure) heading.textContent = "Not sure. Is it one of these dishes?";
    done.hidden = state.added.length === 0;
    results.hidden = false;
    if (state.photo) {
      photo.src = state.photo;
      photo.hidden = false;
      placeholder.hidden = true;
    }
  }

  function thumbnail(picture) {
    try {
      return centreSquare(picture, 480, 1).toDataURL("image/jpeg", 0.7);
    } catch (error) {
      return null;
    }
  }

  async function scan(file) {
    showError("");
    results.hidden = true;
    if (photoUrl) URL.revokeObjectURL(photoUrl);
    photoUrl = URL.createObjectURL(file);
    photo.src = photoUrl;
    photo.hidden = false;
    placeholder.hidden = true;
    try {
      const model = await loadModel();
      setBusy("Looking at your food…");
      const picture = await decode(file);
      const input = toTensor(picture);
      const small = thumbnail(picture);
      if (picture.close) picture.close();
      const output = await model.run({ [model.inputNames[0]]: input });
      const dishName = model.outputNames.includes("dish_logits") ? "dish_logits" : model.outputNames[0];
      const foodName = model.outputNames.find((name) => name !== dishName);
      state = {
        dishes: topDishes(output[dishName].data, Math.min(3, labels.length)),
        foods: foodName && foodLabels.length ? seenFoods(output[foodName].data) : [],
        photo: small,
        added: [],
      };
      save();
      render();
      results.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (error) {
      console.error(error);
      showError("The scanner couldn't read that photo. Check your connection and try again, or search for the food instead.");
    } finally {
      setBusy("");
    }
  }

  root.querySelectorAll("[data-scan-input]").forEach((input) => {
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      input.value = "";
      if (file) scan(file);
    });
  });

  // Back from adding a food: show the same results, with what's been added ticked
  if (params.get("restore") === "1") {
    const saved = restore();
    if (saved && Array.isArray(saved.dishes)) {
      state = { dishes: saved.dishes, foods: saved.foods || [], photo: saved.photo || null, added: saved.added || [] };
      const added = params.get("added");
      if (added && !state.added.includes(added)) state.added.push(added);
      save();
      render();
    }
  }
}
