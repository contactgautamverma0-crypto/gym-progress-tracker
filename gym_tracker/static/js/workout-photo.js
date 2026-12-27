/*
  The workout and meal photo pages: pick a picture, a style and a shape, then share it.

  photo-styles.js does the drawing. Everything happens here in the browser: the
  finished picture is handed to your phone to share or save, and nothing is uploaded.
*/
(() => {
  "use strict";

  const script = document.currentScript;
  const root = document.querySelector("[data-studio]");
  const source = document.getElementById("photo-data");
  if (!root || !source || !window.SpotPhoto) return;

  const { SIZES, load, render } = window.SpotPhoto;
  const data = JSON.parse(source.textContent);
  const find = (name) => root.querySelector(`[data-photo-${name}]`);
  const all = (name) => [...root.querySelectorAll(`[data-photo-${name}]`)];
  const canvas = find("canvas");
  const hint = find("hint");
  const errorBox = find("error");
  const shareButton = find("share");
  const saveButton = find("save");
  const minutesField = find("minutes");
  const titleField = find("title");
  const spotterField = find("spotter");
  const caption = find("caption");
  const copyButton = find("copy");
  const dayForm = find("day");
  const thumbs = all("thumb");

  // The photo is shrunk to this many pixels a side when it's opened: plenty for a
  // 1920-pixel story, and quick to redraw while you drag it around.
  const MOST = 2400;
  const MAX_ZOOM = 4;

  let picture = null; // the photo or gym picture behind the stats
  let yours = false; // whether it's your photo
  let view = { zoom: 1, x: 0, y: 0 };
  let ready = false;
  let frame = 0;
  let thumbTimer = 0;
  let finished = null; // the last picture made for sharing, until something changes
  let moving = false; // while you're dragging or pinching

  // ---------- What to draw ----------

  const chosen = (name) => (all(name).find((input) => input.checked) || {}).value || "";

  function settings() {
    const shows = (name) => {
      const box = root.querySelector(`[data-photo-show="${name}"]`);
      return Boolean(box && box.checked && !box.disabled);
    };
    const minutes = minutesField ? Number.parseInt(minutesField.value, 10) : 0;
    return {
      style: chosen("style") || "clean",
      shape: chosen("shape") || "portrait",
      look: chosen("look") || undefined,
      title: titleField.value.trim() || data.title,
      minutes: Number.isInteger(minutes) && minutes > 0 && minutes <= 600 ? minutes : null,
      spotter: spotterField ? spotterField.value.trim() : "",
      records: shows("records"),
      exercises: shows("exercises"),
      streak: shows("streak"),
      quick: moving,
      view,
    };
  }

  function draw() {
    frame = 0;
    if (!ready || !picture) return;
    render(canvas, data, settings(), picture);
  }

  function drawThumbs() {
    if (!ready || !picture) return;
    const options = settings();
    // One at a time, so a slow phone stays responsive.
    const queue = [...thumbs];
    window.clearTimeout(thumbTimer);
    const next = () => {
      const thumb = queue.shift();
      if (!thumb) return;
      render(thumb, data, { ...options, style: thumb.dataset.photoThumb, shape: "portrait" }, picture, 0.2);
      thumbTimer = window.setTimeout(next, 0);
    };
    next();
  }

  function redraw({ previews = true } = {}) {
    finished = null;
    if (!frame) frame = window.requestAnimationFrame(draw);
    if (previews) {
      window.clearTimeout(thumbTimer);
      thumbTimer = window.setTimeout(drawThumbs, 180);
    }
  }

  // Words to paste under the post, as apps ignore text sent along with a picture.
  let written = "";
  function writeCaption() {
    if (caption.value !== written) return; // you've changed it, so leave it alone
    const options = settings();
    if (data.kind === "meal") {
      const foods = options.exercises ? data.foods.map((food) => food.name.toLowerCase()) : [];
      const listed = foods.length > 1 ? `${foods.slice(0, -1).join(", ")} and ${foods[foods.length - 1]}` : foods.join("");
      written = `${options.title}${listed ? `: ${listed}` : ""}. ${data.kcal} calories, ${data.protein} g protein. Logged with Spot Me Bro.`;
      caption.value = written;
      return;
    }
    const many = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;
    const { top } = data;
    const records = options.records ? data.records : [];
    const parts = [`${options.title} done.`, `${many(data.sets, "set")}${options.minutes ? ` in ${many(options.minutes, "minute")}` : ""}.`];
    // The heaviest set, unless it's one of the records or the title already names the lift.
    if (!records.some((record) => record.name === top.name)) parts.push(`Top set: ${options.title === top.name ? "" : `${top.name.toLowerCase()} `}${top.best}.`);
    if (records.length) parts.push(`New PR: ${records.map((record) => `${record.name.toLowerCase()} ${record.best}`).join(", ")}.`);
    if (options.streak && data.streak) parts.push(`Day ${data.streak} of my streak.`);
    if (options.spotter) parts.push(`Spotted by ${options.spotter}.`);
    parts.push("Logged with Spot Me Bro.");
    written = parts.join(" ");
    caption.value = written;
  }

  // ---------- Pictures ----------

  function showError(message) {
    errorBox.textContent = message || "";
    errorBox.hidden = !message;
  }

  async function readPhoto(file) {
    if ("createImageBitmap" in window) {
      try {
        return await createImageBitmap(file, { imageOrientation: "from-image" });
      } catch (error) {
        // Some browsers can't read every format this way; try the old way below.
      }
    }
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = reject;
        image.src = reader.result;
      };
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  function shrink(image) {
    const width = image.naturalWidth || image.width;
    const height = image.naturalHeight || image.height;
    const scale = Math.min(1, MOST / Math.max(width, height));
    const small = document.createElement("canvas");
    small.width = Math.max(1, Math.round(width * scale));
    small.height = Math.max(1, Math.round(height * scale));
    const context = small.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(image, 0, 0, small.width, small.height);
    if (image.close) image.close();
    return small;
  }

  function use(image, isYours) {
    picture = image;
    yours = isYours;
    view = { zoom: 1, x: 0, y: 0 };
    hint.hidden = !isYours;
    canvas.classList.toggle("is-movable", isYours);
    all("backdrop").forEach((button) => {
      const on = !isYours && button.dataset.photoBackdrop === image.dataset.url;
      button.classList.toggle("is-active", on);
      button.setAttribute("aria-pressed", String(on));
    });
    redraw();
  }

  all("input").forEach((input) => {
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      input.value = "";
      if (!file) return;
      showError("");
      try {
        use(shrink(await readPhoto(file)), true);
      } catch (error) {
        showError("That photo couldn't be opened. Try another one, or a JPEG or PNG.");
      }
    });
  });

  async function useBackdrop(url) {
    const image = new Image();
    image.dataset.url = url;
    image.src = url;
    await image.decode();
    use(image, false);
  }
  all("backdrop").forEach((button) => {
    button.addEventListener("click", () => {
      showError("");
      useBackdrop(button.dataset.photoBackdrop).catch(() => showError("That picture couldn't be loaded. Check your connection and try again."));
    });
  });

  // ---------- Moving and zooming ----------

  const fingers = new Map();
  let pinch = 0;

  // Keeps the photo covering the frame, and stops the position running off past the edge.
  function settle() {
    const [w, h] = SIZES[chosen("shape")] || SIZES.portrait;
    const scale = Math.max(w / picture.width, h / picture.height) * view.zoom;
    const roomX = Math.max(0, (picture.width * scale - w) / 2 / w);
    const roomY = Math.max(0, (picture.height * scale - h) / 2 / h);
    view.x = Math.max(-roomX, Math.min(roomX, view.x));
    view.y = Math.max(-roomY, Math.min(roomY, view.y));
  }

  function zoom(factor) {
    const before = view.zoom;
    view.zoom = Math.max(1, Math.min(MAX_ZOOM, view.zoom * factor));
    view.x *= view.zoom / before;
    view.y *= view.zoom / before;
    settle();
    redraw({ previews: false });
  }

  function move(dx, dy) {
    view.x += dx;
    view.y += dy;
    settle();
    redraw({ previews: false });
  }

  const spread = () => {
    const [a, b] = [...fingers.values()];
    return Math.hypot(a.x - b.x, a.y - b.y);
  };

  canvas.addEventListener("pointerdown", (event) => {
    if (!yours) return;
    canvas.setPointerCapture(event.pointerId);
    fingers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    moving = true;
    if (fingers.size === 2) pinch = spread();
    hint.hidden = true;
  });
  canvas.addEventListener("pointermove", (event) => {
    const finger = fingers.get(event.pointerId);
    if (!finger) return;
    const box = canvas.getBoundingClientRect();
    const share = fingers.size;
    move((event.clientX - finger.x) / box.width / share, (event.clientY - finger.y) / box.height / share);
    finger.x = event.clientX;
    finger.y = event.clientY;
    if (share === 2 && pinch) {
      const now = spread();
      zoom(now / pinch);
      pinch = now;
    }
  });
  const lift = (event) => {
    if (!fingers.delete(event.pointerId)) return;
    pinch = 0;
    moving = fingers.size > 0;
    if (!moving) redraw();
  };
  canvas.addEventListener("pointerup", lift);
  canvas.addEventListener("pointercancel", lift);
  canvas.addEventListener(
    "wheel",
    (event) => {
      if (!yours) return;
      event.preventDefault();
      zoom(Math.exp(-event.deltaY * 0.002));
    },
    { passive: false },
  );
  canvas.addEventListener("keydown", (event) => {
    if (!yours) return;
    const steps = { ArrowLeft: [-0.02, 0], ArrowRight: [0.02, 0], ArrowUp: [0, -0.02], ArrowDown: [0, 0.02] };
    if (steps[event.key]) move(...steps[event.key]);
    else if (event.key === "+" || event.key === "=") zoom(1.1);
    else if (event.key === "-") zoom(1 / 1.1);
    else return;
    event.preventDefault();
  });

  // ---------- Choices ----------

  root.addEventListener("change", (event) => {
    if (event.target.matches("[data-photo-shape]")) {
      canvas.closest(".studio__stage").dataset.shape = event.target.value;
      if (yours) settle();
      redraw({ previews: false });
    } else if (event.target.matches("[data-photo-style]")) {
      redraw({ previews: false });
    } else if (event.target.matches("[data-photo-look], [data-photo-show]")) {
      redraw();
      writeCaption();
    }
  });
  [titleField, minutesField, spotterField].filter(Boolean).forEach((field) => {
    field.addEventListener("input", () => {
      redraw();
      writeCaption();
    });
  });

  // Choosing another workout opens it straight away.
  if (dayForm) {
    const go = dayForm.querySelector('button[type="submit"]');
    if (go) go.hidden = true;
    dayForm.querySelector("select").addEventListener("change", () => (dayForm.requestSubmit ? dayForm.requestSubmit() : dayForm.submit()));
  }

  // ---------- Saving and sharing ----------

  const fileName = `spot-me-bro-${data.day}.jpg`;

  async function make() {
    if (finished) return finished;
    if (frame) window.cancelAnimationFrame(frame);
    draw();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.93));
    if (!blob) throw new Error("no picture");
    finished = new File([blob], fileName, { type: "image/jpeg" });
    return finished;
  }

  saveButton.addEventListener("click", async () => {
    try {
      const url = URL.createObjectURL(await make());
      const link = document.createElement("a");
      link.href = url;
      link.download = fileName;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (error) {
      showError("Your browser couldn't make the picture.");
    }
  });

  function canShare() {
    try {
      const probe = new File([new Blob(["x"], { type: "image/jpeg" })], "probe.jpg", { type: "image/jpeg" });
      return Boolean(navigator.share && navigator.canShare && navigator.canShare({ files: [probe] }));
    } catch (error) {
      return false;
    }
  }
  if (canShare()) shareButton.hidden = false;
  else saveButton.classList.replace("button--secondary", "button--primary");

  shareButton.addEventListener("click", async () => {
    showError("");
    try {
      // Only the picture: with a title or text as well, some phones leave out Instagram.
      await navigator.share({ files: [await make()] });
    } catch (error) {
      if (error && error.name !== "AbortError") showError("Sharing didn't work. Try Save instead.");
    }
  });

  copyButton.addEventListener("click", async () => {
    const label = copyButton.querySelector("span");
    try {
      await navigator.clipboard.writeText(caption.value);
    } catch (error) {
      caption.select();
      document.execCommand("copy");
    }
    label.textContent = "Copied";
    window.setTimeout(() => {
      label.textContent = "Copy caption";
    }, 2000);
  });

  // ---------- Start ----------

  // The photo you just scanned, if it was for this meal's day.
  async function scannedPhoto() {
    try {
      const scan = data.kind === "meal" && JSON.parse(sessionStorage.getItem("food-scan-results") || "null");
      if (!scan || scan.day !== data.day || !scan.added.length) return false;
      const image = new Image();
      image.src = scan.photo;
      await image.decode();
      use(shrink(image), true);
      return true;
    } catch (error) {
      return false; // private windows can refuse storage
    }
  }

  // A record gets the style made for one.
  const first = all("style").find((input) => input.value === (data.records && data.records.length ? "big" : "clean"));
  if (first && !all("style").some((input) => input.checked && !input.defaultChecked)) first.checked = true;
  writeCaption();
  const backdrop = all("backdrop")[0];
  Promise.all([load({ brand: script.dataset.brand, body: script.dataset.body }), scannedPhoto().then((found) => found || useBackdrop(backdrop.dataset.photoBackdrop)).catch(() => use(shrink(canvas), false))]).then(() => {
    ready = true;
    redraw();
  });
})();
