/*
  The workout and meal photo pages: pick a picture, a style and a shape, then share it.

  photo-styles.js does the drawing. Everything happens here in the browser: the
  finished picture is handed to your phone to share or save. It's only uploaded if you
  share it with your friends in the app.
*/
(() => {
  "use strict";

  const script = document.currentScript;
  const root = document.querySelector("[data-studio]");
  const source = document.getElementById("photo-data");
  if (!root || !source || !window.SpotPhoto) return;

  const { SIZES, SIZE_RANGE, placeFor, load, render, forgetCamera } = window.SpotPhoto;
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
  const slider = find("size");
  const resetButton = find("reset");
  const stage = find("stage");

  // The photo is shrunk to this many pixels a side when it's opened: plenty for a
  // 1920-pixel story, and quick to redraw while you drag it around.
  const MOST = 2400;
  const MAX_ZOOM = 4;

  let picture = null; // the photo or gym picture behind the stats
  let view = { zoom: 1, x: 0, y: 0 };
  let ready = false;
  let frame = 0;
  let thumbTimer = 0;
  let finished = null; // the last picture made for sharing, until something changes
  let moving = false; // while you're dragging or pinching

  let area = { x: 0, y: 0, w: 1, h: 1 }; // where the words are in the frame
  let live = null; // the camera, while it's on
  const LIVE_SCALE = 2 / 3; // smaller while the camera is on, so it keeps up

  // Where you put each style's words, remembered for next time.
  const KEPT = "spot-me-bro-photo-places";
  let places = {};
  try {
    const kept = JSON.parse(window.localStorage.getItem(KEPT) || "{}");
    Object.entries(kept).forEach(([style, place]) => {
      if (place && ["size", "x", "y"].every((key) => Number.isFinite(place[key]) && Math.abs(place[key]) <= 2) && place.size >= SIZE_RANGE[0]) places[style] = place;
    });
  } catch (error) {
    places = {}; // storage can be turned off
  }
  function keepPlaces() {
    try {
      window.localStorage.setItem(KEPT, JSON.stringify(places));
    } catch (error) {
      // Then it's just not remembered.
    }
  }

  // ---------- What to draw ----------

  const chosen = (name) => (all(name).find((input) => input.checked) || {}).value || "";

  const styleNow = () => chosen("style") || "receipt";
  const placeNow = () => places[styleNow()] || placeFor(styleNow());

  function settings() {
    const shows = (name) => {
      const box = root.querySelector(`[data-photo-show="${name}"]`);
      return Boolean(box && box.checked && !box.disabled);
    };
    const minutes = minutesField ? Number.parseInt(minutesField.value, 10) : 0;
    return {
      style: styleNow(),
      place: placeNow(),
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
    if (!ready || !picture || live) return;
    area = render(canvas, data, settings(), picture);
  }

  function drawThumbs() {
    if (!ready || !picture || live) return;
    const options = settings();
    // One at a time, so a slow phone stays responsive.
    const queue = [...thumbs];
    window.clearTimeout(thumbTimer);
    const next = () => {
      const thumb = queue.shift();
      if (!thumb) return;
      render(thumb, data, { ...options, style: thumb.dataset.photoThumb, place: places[thumb.dataset.photoThumb], shape: "portrait" }, picture, 0.2);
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
    view = { zoom: 1, x: 0, y: 0 };
    hint.hidden = !isYours;
    showSize();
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

  // Dragging, pinching and the slider work on the words or on the photo, whichever is picked.
  const onWords = () => chosen("target") !== "photo";

  // Keeps the photo covering the frame, and stops the position running off past the edge.
  function settle() {
    const [w, h] = SIZES[chosen("shape")] || SIZES.portrait;
    const scale = Math.max(w / picture.width, h / picture.height) * view.zoom;
    const roomX = Math.max(0, (picture.width * scale - w) / 2 / w);
    const roomY = Math.max(0, (picture.height * scale - h) / 2 / h);
    view.x = Math.max(-roomX, Math.min(roomX, view.x));
    view.y = Math.max(-roomY, Math.min(roomY, view.y));
  }

  // Three quarters of the words stay in the frame, so they can hang off a side but not get lost.
  function keepIn(place, dx, dy) {
    const limit = (at, size, step) => {
      const least = Math.min(-size * 0.25, 1 - size);
      const most = Math.max(1 - size * 0.75, 0);
      if (step < 0) return Math.min(0, Math.max(step, least - at));
      return Math.max(0, Math.min(step, most - at));
    };
    const x = limit(area.x, area.w, dx);
    const y = limit(area.y, area.h, dy);
    area.x += x;
    area.y += y;
    return { ...place, x: place.x + x, y: place.y + y };
  }

  function resize(size) {
    const place = placeNow();
    const next = Math.max(SIZE_RANGE[0], Math.min(SIZE_RANGE[1], size));
    // Grows and shrinks around the middle of the words, so they stay under your fingers.
    const middle = [area.x + area.w / 2, area.y + area.h / 2];
    places[styleNow()] = { ...place, size: next };
    const camera = live ? { mirror: live.mirror } : null;
    area = render(canvas, data, { ...settings(), camera, quick: true }, live ? live.video : picture, live ? LIVE_SCALE : 1);
    places[styleNow()] = keepIn(places[styleNow()], middle[0] - (area.x + area.w / 2), middle[1] - (area.y + area.h / 2));
  }

  function zoomPhoto(next) {
    const before = view.zoom;
    view.zoom = Math.max(1, Math.min(MAX_ZOOM, next));
    view.x *= view.zoom / before;
    view.y *= view.zoom / before;
    settle();
  }

  function zoom(factor) {
    if (onWords()) resize(placeNow().size * factor);
    else zoomPhoto(view.zoom * factor);
    showSize();
    redraw({ previews: false });
  }

  function move(dx, dy) {
    if (onWords()) {
      places[styleNow()] = keepIn(placeNow(), dx, dy);
    } else {
      view.x += dx;
      view.y += dy;
      settle();
    }
    showSize();
    redraw({ previews: false });
  }

  function showSize() {
    const words = onWords();
    const [least, most] = words ? SIZE_RANGE : [1, MAX_ZOOM];
    const value = Math.round((words ? placeNow().size : view.zoom) * 100);
    slider.min = String(least * 100);
    slider.max = String(most * 100);
    slider.value = String(value);
    slider.setAttribute("aria-valuetext", `${value}%`);
    const usual = placeFor(styleNow());
    const place = placeNow();
    resetButton.disabled = words ? ["size", "x", "y"].every((key) => Math.abs(place[key] - usual[key]) < 0.001) : view.zoom === 1 && !view.x && !view.y;
  }

  function dropped() {
    keepPlaces();
    redraw();
  }

  slider.addEventListener("input", () => {
    moving = true;
    if (onWords()) resize(Number(slider.value) / 100);
    else zoomPhoto(Number(slider.value) / 100);
    showSize();
    redraw({ previews: false });
  });
  slider.addEventListener("change", () => {
    moving = false;
    dropped();
  });
  resetButton.addEventListener("click", () => {
    if (onWords()) delete places[styleNow()];
    else view = { zoom: 1, x: 0, y: 0 };
    showSize();
    dropped();
  });

  window.SpotTouch(canvas, {
    start() {
      moving = true;
      hint.hidden = true;
    },
    move,
    zoom,
    end() {
      moving = false;
      dropped();
    },
  });

  // ---------- Choices ----------

  root.addEventListener("change", (event) => {
    if (event.target.matches("[data-photo-shape]")) {
      canvas.closest(".studio__stage").dataset.shape = event.target.value;
      settle();
      showSize();
      redraw({ previews: false });
    } else if (event.target.matches("[data-photo-target]")) {
      showSize();
    } else if (event.target.matches("[data-photo-style]")) {
      showSize();
      markStyle();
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

  // ---------- The camera ----------

  // The camera with the words already on it, so you can line them up before you take the photo.
  // Without permission, or in an old browser, Camera opens the phone's own camera app instead.
  const cameraInput = find("camera");
  const liveBar = find("live");
  const flipButton = find("flip");
  const styleChips = all("chip");
  const possible = Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.HTMLVideoElement && "inert" in HTMLElement.prototype);
  let refused = false;
  let opening = false;
  let facing = "environment";
  let hidden = []; // the rest of the page, switched off while the camera covers it

  function markStyle() {
    styleChips.forEach((chip) => {
      const on = chip.dataset.photoChip === styleNow();
      chip.setAttribute("aria-pressed", String(on));
      if (on && live) chip.scrollIntoView({ block: "nearest", inline: "center" });
    });
  }

  function cover(on) {
    root.classList.toggle("is-live", on);
    document.documentElement.classList.toggle("has-camera", on);
    liveBar.hidden = !on;
    if (on) {
      for (let node = stage; node && node !== document.body; node = node.parentElement) {
        [...node.parentElement.children].forEach((other) => {
          if (other !== node && !other.inert && other.tagName !== "SCRIPT") {
            other.inert = true;
            hidden.push(other);
          }
        });
      }
    } else {
      hidden.forEach((other) => {
        other.inert = false;
      });
      hidden = [];
    }
  }

  const stop = (stream) => stream.getTracks().forEach((track) => track.stop());

  async function startCamera() {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: facing, width: { ideal: 2560 }, height: { ideal: 1440 } },
    });
    const video = document.createElement("video");
    video.className = "studio__video";
    video.muted = true;
    video.playsInline = true;
    video.setAttribute("playsinline", "");
    video.srcObject = stream;
    stage.append(video); // iPhones only play a video that's on the page
    try {
      await video.play();
    } catch (error) {
      stop(stream);
      video.remove();
      throw error;
    }
    const [track] = stream.getVideoTracks();
    const side = track.getSettings ? track.getSettings().facingMode : "";
    // A laptop's camera doesn't say, but it faces you.
    return { stream, video, mirror: side ? side === "user" : facing === "user" || !("ontouchstart" in window) };
  }

  function film(time) {
    if (!live) return;
    live.frame = window.requestAnimationFrame(film);
    if (time - live.last < 38 || !live.video.videoWidth || !ready) return; // about 25 a second
    live.last = time;
    area = render(canvas, data, { ...settings(), quick: true, view: {}, camera: { mirror: live.mirror } }, live.video, LIVE_SCALE);
  }

  function closeCamera() {
    if (!live) return;
    window.cancelAnimationFrame(live.frame);
    stop(live.stream);
    live.video.remove();
    live = null;
    forgetCamera();
    cover(false);
    redraw();
    cameraInput.focus({ preventScroll: true });
  }

  async function openCamera() {
    if (opening) return;
    opening = true;
    showError("");
    try {
      live = { ...(await startCamera()), last: 0, frame: 0 };
      root.querySelector('[data-photo-target][value="words"]').checked = true;
      showSize();
      hint.hidden = false;
      cover(true);
      markStyle();
      find("shutter").focus({ preventScroll: true });
      live.frame = window.requestAnimationFrame(film);
      const cameras = (await navigator.mediaDevices.enumerateDevices()).filter((device) => device.kind === "videoinput");
      flipButton.hidden = cameras.length < 2;
    } catch (error) {
      if (!live) {
        refused = true;
        showError("The camera didn't open here. Tap Camera again to use your phone's own camera app, or allow the camera for this site in your browser's settings.");
      }
    }
    opening = false;
  }

  cameraInput.addEventListener("click", (event) => {
    if (!possible || refused) return;
    event.preventDefault();
    openCamera();
  });
  find("close").addEventListener("click", closeCamera);
  flipButton.addEventListener("click", async () => {
    if (opening || !live) return;
    opening = true;
    const before = facing;
    facing = live.mirror ? "environment" : "user";
    stop(live.stream); // phones only open one camera at a time
    live.video.remove();
    try {
      Object.assign(live, await startCamera());
    } catch (error) {
      facing = before;
      try {
        Object.assign(live, await startCamera());
      } catch (again) {
        closeCamera();
        showError("The camera stopped. Tap Camera to try again.");
      }
    }
    opening = false;
  });
  find("shutter").addEventListener("click", () => {
    if (!live || !live.video.videoWidth || opening) return;
    const { video, mirror } = live;
    // Saved the way you saw it, so a selfie isn't flipped after you've lined it up.
    const photo = document.createElement("canvas");
    photo.width = video.videoWidth;
    photo.height = video.videoHeight;
    const pen = photo.getContext("2d");
    if (mirror) {
      pen.translate(photo.width, 0);
      pen.scale(-1, 1);
    }
    pen.drawImage(video, 0, 0);
    closeCamera();
    use(photo, true);
  });
  styleChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      const input = all("style").find((item) => item.value === chip.dataset.photoChip);
      input.checked = true;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && live) closeCamera();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) closeCamera(); // never leave the camera on behind your back
  });
  window.addEventListener("pagehide", closeCamera);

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
  const friendsButton = find("friends");
  const sheet = document.querySelector("[data-share-sheet]");
  if (friendsButton && sheet && sheet.showModal) friendsButton.hidden = false;
  else if (canShare()) shareButton.hidden = false;
  else saveButton.classList.replace("button--secondary", "button--primary");

  async function shareOut() {
    try {
      // Only the picture: with a title or text as well, some phones leave out Instagram.
      await navigator.share({ files: [await make()] });
    } catch (error) {
      if (error && error.name !== "AbortError") showError("Sharing didn't work. Try Save instead.");
    }
  }
  shareButton.addEventListener("click", () => {
    showError("");
    shareOut();
  });

  // ---------- Sharing with friends in the app ----------

  const UPLOAD_WIDTH = 900;
  const UPLOAD_MOST = 200 * 1024; // bytes

  // A smaller copy to send, squeezed harder until it's light enough.
  async function toSend() {
    const small = document.createElement("canvas");
    small.width = UPLOAD_WIDTH;
    small.height = Math.round((UPLOAD_WIDTH * canvas.height) / canvas.width);
    const context = small.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(canvas, 0, 0, small.width, small.height);
    let blob = null;
    for (let quality = 0.86; quality > 0.3; quality -= 0.08) {
      blob = await new Promise((resolve) => small.toBlob(resolve, "image/jpeg", quality));
      if (!blob) throw new Error("no picture");
      if (blob.size <= UPLOAD_MOST) break;
    }
    return blob;
  }

  if (friendsButton && sheet) {
    const form = sheet.querySelector("[data-share-form]");
    const preview = sheet.querySelector("[data-share-preview]");
    const problem = sheet.querySelector("[data-share-error]");
    const go = sheet.querySelector("[data-share-go]");
    const agree = sheet.querySelector("[data-share-agree]");
    const inApp = () => form.elements.story.checked || form.elements.post.checked;
    const say = (message) => {
      problem.textContent = message || "";
      problem.hidden = !message;
      if (message) problem.scrollIntoView({ block: "nearest" });
    };
    const check = () => {
      go.disabled = !inApp() && !form.elements.save.checked;
      if (agree) agree.hidden = !inApp();
    };

    friendsButton.addEventListener("click", async () => {
      showError("");
      say("");
      try {
        await make(); // so it's ready to hand to the phone as soon as you tap Share
      } catch (error) {
        showError("Your browser couldn't make the picture.");
        return;
      }
      preview.width = canvas.width / 2;
      preview.height = canvas.height / 2;
      preview.getContext("2d").drawImage(canvas, 0, 0, preview.width, preview.height);
      check();
      sheet.showModal();
    });
    sheet.querySelector("[data-share-close]").addEventListener("click", () => sheet.close());
    form.addEventListener("change", check);

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      say("");
      go.disabled = true;
      // The phone's own sharing has to start straight from the tap, so it goes first.
      const out = form.elements.save.checked ? (canShare() ? shareOut() : Promise.resolve(saveButton.click())) : Promise.resolve();
      if (!inApp()) {
        await out;
        go.disabled = false;
        sheet.close();
        return;
      }
      try {
        const body = new FormData(form);
        body.delete("save");
        body.set("title", titleField.value.trim() || data.title);
        body.set("picture", await toSend(), "photo.jpg");
        const response = await fetch(form.action, { method: "POST", body, headers: { Accept: "application/json" }, credentials: "same-origin" });
        const answer = response.headers.get("Content-Type") === "application/json" ? await response.json() : {};
        await out;
        if (answer.next) {
          window.location.assign(answer.next);
          return;
        }
        say(answer.error || "That didn't send. Refresh the page and try again.");
      } catch (error) {
        say("That didn't send. Check your connection and try again.");
      }
      go.disabled = false;
    });
  }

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

  markStyle();
  writeCaption();
  const backdrop = all("backdrop")[0];
  Promise.all([load({ brand: script.dataset.brand, body: script.dataset.body }), scannedPhoto().then((found) => found || useBackdrop(backdrop.dataset.photoBackdrop)).catch(() => use(shrink(canvas), false))]).then(() => {
    ready = true;
    redraw();
  });
})();
