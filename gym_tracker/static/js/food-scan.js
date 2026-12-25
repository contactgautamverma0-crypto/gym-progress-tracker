// Food scanner: runs the trained model on the phone with ONNX Runtime Web.
// The photo never leaves the device. Loaded as a module on the scan page only.

const SIZE = 224;
const MEAN = [0.485, 0.456, 0.406];
const STD = [0.229, 0.224, 0.225];
const UNSURE = 0.35; // below this, the top guess is shown as a maybe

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
  const find = (name) => root.querySelector(`[data-scan-${name}]`);
  const photo = find("photo");
  const placeholder = find("placeholder");
  const busy = find("busy");
  const status = find("status");
  const results = find("results");
  const guesses = find("guesses");
  const heading = find("heading");
  const errorBox = find("error");
  let ort = null;
  let session = null;
  let loading = null;
  let photoUrl = null;

  function setBusy(message) {
    busy.hidden = !message;
    if (message) status.textContent = message;
  }

  function showError(message) {
    errorBox.hidden = !message;
    errorBox.textContent = message || "";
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
      const { done, value } = await reader.read();
      if (done) break;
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

  // The same preparation as training's test photos: shorter side to 256, centre 224 x 224,
  // then ImageNet's mean and standard deviation. Big photos are halved in steps first, so the
  // shrink is smooth like the training code's.
  function toTensor(picture) {
    const width = picture.width;
    const height = picture.height;
    const side = (Math.min(width, height) * SIZE) / 256;
    let source = picture;
    let sx = (width - side) / 2;
    let sy = (height - side) / 2;
    let sw = side;
    while (sw > SIZE * 2) {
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
    canvas.width = canvas.height = SIZE;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    context.imageSmoothingQuality = "high";
    context.drawImage(source, sx, sy, sw, sw, 0, 0, SIZE, SIZE);
    const { data } = context.getImageData(0, 0, SIZE, SIZE);
    const plane = SIZE * SIZE;
    const floats = new Float32Array(3 * plane);
    for (let i = 0, p = 0; i < plane; i += 1, p += 4) {
      floats[i] = (data[p] / 255 - MEAN[0]) / STD[0];
      floats[i + plane] = (data[p + 1] / 255 - MEAN[1]) / STD[1];
      floats[i + 2 * plane] = (data[p + 2] / 255 - MEAN[2]) / STD[2];
    }
    return new ort.Tensor("float32", floats, [1, 3, SIZE, SIZE]);
  }

  function topGuesses(logits, count) {
    const values = Array.from(logits);
    const max = Math.max(...values);
    const exps = values.map((value) => Math.exp(value - max));
    const sum = exps.reduce((a, b) => a + b, 0);
    return exps
      .map((value, index) => ({ index, chance: value / sum }))
      .sort((a, b) => b.chance - a.chance)
      .slice(0, count);
  }

  function addLink(label, choice, chance) {
    const percent = Math.round(chance * 100);
    if (!choice.food) {
      const url = new URL(root.dataset.search, location.href);
      url.searchParams.set("q", choice.search || label.replace(/_/g, " "));
      url.searchParams.set("day", root.dataset.day);
      if (root.dataset.meal) url.searchParams.set("meal", root.dataset.meal);
      return url.pathname + url.search;
    }
    const url = new URL(root.dataset.add.replace("FOOD_ID", choice.food), location.href);
    url.searchParams.set("portion", choice.portion);
    url.searchParams.set("count", choice.count);
    url.searchParams.set("scan", label);
    url.searchParams.set("confidence", String(percent));
    url.searchParams.set("day", root.dataset.day);
    if (root.dataset.meal) url.searchParams.set("meal", root.dataset.meal);
    return url.pathname + url.search;
  }

  function showGuesses(found) {
    guesses.replaceChildren();
    const sure = found[0].chance >= UNSURE;
    heading.textContent = sure ? "Is it one of these?" : "Not sure. Is it one of these?";
    found.forEach(({ index, chance }, position) => {
      const label = labels[index];
      const choice = choices[label] || { name: label.replace(/_/g, " "), search: label.replace(/_/g, " ") };
      const item = document.createElement("li");
      item.className = "scan-guess" + (position === 0 && sure ? " is-top" : "");
      const link = document.createElement("a");
      link.className = "scan-guess__link";
      link.href = addLink(label, choice, chance);
      const text = document.createElement("span");
      text.className = "scan-guess__text";
      const name = document.createElement("span");
      name.className = "scan-guess__name";
      name.textContent = choice.name;
      const detail = document.createElement("span");
      detail.className = "scan-guess__detail";
      detail.textContent = choice.food
        ? `${choice.serving}${choice.kcal != null ? ` · ${choice.kcal} kcal` : ""}`
        : "Search for it";
      text.append(name, detail);
      const meter = document.createElement("span");
      meter.className = "scan-guess__chance";
      meter.textContent = `${Math.round(chance * 100)}%`;
      meter.setAttribute("aria-label", `${Math.round(chance * 100)}% sure`);
      const bar = document.createElement("span");
      bar.className = "scan-guess__bar";
      bar.style.setProperty("--chance", chance.toFixed(3));
      bar.setAttribute("aria-hidden", "true");
      link.append(text, meter, bar);
      item.append(link);
      guesses.append(item);
    });
    results.hidden = false;
    results.scrollIntoView({ behavior: "smooth", block: "nearest" });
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
      if (picture.close) picture.close();
      const output = await model.run({ [model.inputNames[0]]: input });
      const logits = output[model.outputNames[0]].data;
      showGuesses(topGuesses(logits, Math.min(3, labels.length)));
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
}
