// The barcode page. Reads the barcode on the phone, asks Open Food Facts what it is, then opens the
// page where you check it and choose how much you ate.
(() => {
  "use strict";

  const root = document.querySelector("[data-barcode]");
  const reader = window.ZXingWASM;
  if (!root || !reader) return;

  const find = (name) => root.querySelector(`[data-barcode-${name}]`);
  const video = find("video");
  const status = find("status");
  const problem = find("problem");
  const labelLink = find("label");
  const FIELDS = "product_name,product_name_en,brands,nutriments,serving_quantity,serving_quantity_unit,product_quantity,product_quantity_unit";
  // Their name for each number, and ours. They count cholesterol in grams, and we count it in milligrams.
  const NUTRIENTS = {
    kcal: "energy-kcal", protein: "proteins", carbs: "carbohydrates", fat: "fat", fibre: "fiber", sugars: "sugars",
    sat_fat: "saturated-fat", mono_fat: "monounsaturated-fat", poly_fat: "polyunsaturated-fat", cholesterol: "cholesterol",
  };
  const LOOK_EVERY = 120; // ms
  const canvas = document.createElement("canvas");
  const pen = canvas.getContext("2d", { willReadFrequently: true });

  let stream = null;
  let busy = false; // looking a product up, or leaving for its page
  let last = ""; // the barcode in the last picture: two in a row have to agree
  let timer = 0;

  reader.prepareZXingModule({ overrides: { locateFile: (path, prefix) => (path.endsWith(".wasm") ? root.dataset.reader : prefix + path) } });

  const say = (words) => { status.textContent = words; };

  function trouble(words, code) {
    problem.hidden = false;
    find("problem-text").textContent = words;
    labelLink.hidden = !code;
    if (code) labelLink.href = address(code, { label: "1" });
    status.textContent = "";
  }

  // The last digit of a barcode checks the rest, which catches most typing mistakes.
  function isBarcode(digits) {
    if (!/^(\d{8}|\d{12,14})$/.test(digits)) return false;
    const sum = [...digits].reverse().reduce((total, digit, at) => total + Number(digit) * (at % 2 ? 3 : 1), 0);
    return sum % 10 === 0;
  }

  function address(code, values) {
    const url = new URL(root.dataset.product.replace("00000000", code), window.location.href);
    Object.entries({ ...values, day: root.dataset.day, meal: root.dataset.meal }).forEach(([key, value]) => {
      if (value !== "" && value != null) url.searchParams.set(key, value);
    });
    return url.href;
  }

  async function read(source, thorough) {
    const found = await reader.readBarcodes(source, {
      formats: ["EAN13", "EAN8", "UPCA", "UPCE"], tryHarder: thorough, tryRotate: true, tryInvert: false, maxNumberOfSymbols: 1,
    });
    return found.map((each) => each.text.replace(/\D/g, "")).find((digits) => digits.length >= 8) || "";
  }

  async function look() {
    if (!stream || busy) return;
    if (video.videoWidth && !document.hidden) {
      const scale = Math.min(1, 1280 / video.videoWidth);
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      pen.drawImage(video, 0, 0, canvas.width, canvas.height);
      try {
        const code = await read(pen.getImageData(0, 0, canvas.width, canvas.height), false);
        if (code && code === last) {
          lookUp(code);
          return;
        }
        last = code;
      } catch (error) {
        stop();
        trouble("The barcode reader didn't load. Check your signal and try again, or type the number.");
        return;
      }
    }
    timer = window.setTimeout(look, last ? 0 : LOOK_EVERY);
  }

  function stop() {
    window.clearTimeout(timer);
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    video.hidden = true;
    root.classList.remove("is-live");
  }

  async function start() {
    stop();
    problem.hidden = true;
    busy = false;
    last = "";
    if (!navigator.mediaDevices?.getUserMedia) {
      say("Use a photo of the barcode, or type its number.");
      return;
    }
    say("Starting the camera…");
    try {
      const opened = await navigator.mediaDevices.getUserMedia({
        audio: false, video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1080 } },
      });
      if (busy) { // they typed a number while it was asking
        opened.getTracks().forEach((track) => track.stop());
        return;
      }
      stream = opened;
      video.srcObject = stream;
      video.hidden = false;
      await video.play();
      root.classList.add("is-live");
      say("Looking for a barcode…");
      look();
    } catch (error) {
      stop();
      say("The camera isn't available. Use a photo of the barcode, or type its number.");
    }
  }

  const number = (value) => {
    const amount = typeof value === "string" ? parseFloat(value) : value;
    return Number.isFinite(amount) && amount >= 0 ? amount : null;
  };
  const tidy = (value) => String(Math.round(value * 1000) / 1000);

  function describe(product) {
    const name = (product.product_name_en || product.product_name || "").trim();
    const brand = (product.brands || "").split(",")[0].trim();
    const values = { name: name && brand && !name.toLowerCase().includes(brand.toLowerCase()) ? `${brand} ${name}` : name || brand };
    const facts = product.nutriments || {};
    Object.entries(NUTRIENTS).forEach(([key, theirs]) => {
      let amount = number(facts[`${theirs}_100g`]);
      if (key === "kcal" && amount == null) {
        const kj = number(facts["energy-kj_100g"]) ?? number(facts.energy_100g);
        amount = kj == null ? null : kj / 4.184;
      }
      if (amount != null) values[key] = tidy(key === "cholesterol" ? amount * 1000 : amount);
    });
    const serving = number(product.serving_quantity);
    const pack = number(product.product_quantity);
    if (serving) values.serving = tidy(serving);
    if (pack && pack <= 5000) values.pack = tidy(pack);
    if ([product.serving_quantity_unit, product.product_quantity_unit].includes("ml")) values.unit = "ml";
    return values;
  }

  async function lookUp(code) {
    busy = true;
    window.clearTimeout(timer);
    problem.hidden = true;
    navigator.vibrate?.(40);
    say(`Found ${code}. Looking it up…`);
    const giveUp = new AbortController();
    const patience = window.setTimeout(() => giveUp.abort(), 12000);
    let answer;
    try {
      const response = await fetch(`https://world.openfoodfacts.org/api/v2/product/${code}.json?fields=${FIELDS}&app_name=SpotMeBro`, {
        credentials: "omit", signal: giveUp.signal,
      });
      if (!response.ok && response.status !== 404) throw new Error(String(response.status));
      answer = await response.json();
    } catch (error) {
      stop();
      trouble("The food database didn't answer. Try again in a moment, or copy it from the label.", code);
      return;
    } finally {
      window.clearTimeout(patience);
    }
    stop();
    // Without values, the page has what you logged last time, or a form to copy the label.
    window.location.assign(address(code, answer.product ? describe(answer.product) : {}));
  }

  find("retry").addEventListener("click", start);

  find("photo").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    problem.hidden = true;
    stop();
    busy = true;
    say("Reading the photo…");
    try {
      const code = await read(file, true);
      if (code) lookUp(code);
      else trouble("There's no barcode to read in that photo. Get closer, keep it flat and in focus, or type the number.");
    } catch (error) {
      trouble("That photo couldn't be read. Try another, or type the number.");
    }
  });

  find("form").addEventListener("submit", (event) => {
    event.preventDefault();
    const digits = find("digits").value.replace(/\D/g, "");
    if (isBarcode(digits)) lookUp(digits);
    else trouble("That isn't a whole barcode number. Check each digit, including the small ones at the ends.");
  });

  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", (event) => { if (event.persisted) start(); });
  start();
})();
