/*
  The workout and meal photo pages: pick a picture, a style and a shape, then share it.

  This is the page's own controls. photo-studio.js does the work behind them, and photo-styles.js
  the drawing. Everything happens here in the browser: the finished picture is handed to your
  phone to share or save. It's only uploaded if you share it with your friends in the app.
*/
(() => {
  "use strict";

  const script = document.currentScript;
  const root = document.querySelector("[data-studio]");
  const source = document.getElementById("photo-data");
  if (!root || !source || !window.SpotStudio) return;

  const { SIZE_RANGE } = window.SpotPhoto;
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
  function keepPlaces(now) {
    try {
      window.localStorage.setItem(KEPT, JSON.stringify(now));
    } catch (error) {
      // Then it's just not remembered.
    }
  }

  // ---------- What to draw ----------

  const chosen = (name) => (all(name).find((input) => input.checked) || {}).value || "";

  const styleNow = () => (data.kind === "plain" ? "plain" : chosen("style") || "receipt");

  function options() {
    const shows = (name) => {
      const box = root.querySelector(`[data-photo-show="${name}"]`);
      return Boolean(box && box.checked && !box.disabled);
    };
    const minutes = minutesField ? Number.parseInt(minutesField.value, 10) : 0;
    return {
      style: styleNow(),
      shape: chosen("shape") || "portrait",
      look: chosen("look") || undefined,
      title: (titleField && titleField.value.trim()) || data.title,
      minutes: Number.isInteger(minutes) && minutes > 0 && minutes <= 600 ? minutes : null,
      spotter: spotterField ? spotterField.value.trim() : "",
      records: shows("records"),
      exercises: shows("exercises"),
      streak: shows("streak"),
    };
  }

  // Dragging, pinching and the slider work on the words or on the photo, whichever is picked.
  const studio = window.SpotStudio(canvas, data, {
    options,
    onWords: () => chosen("target") !== "photo" && styleNow() !== "plain",
    places,
    kept: keepPlaces,
    changed: showSize,
    touched() {
      hint.hidden = true;
    },
    thumbs: () => thumbs,
  });

  // Words to paste under the post, as apps ignore text sent along with a picture.
  let written = "";
  function writeCaption() {
    if (!caption || caption.value !== written) return; // you've changed it, so leave it alone
    written = studio.caption();
    caption.value = written;
  }

  // ---------- Pictures ----------

  function showError(message) {
    errorBox.textContent = message || "";
    errorBox.hidden = !message;
  }

  // Says whose picture it is, before it goes in.
  function using(isYours, url) {
    hint.hidden = !isYours;
    if (isYours) root.classList.remove("is-empty");
    all("backdrop").forEach((button) => {
      const on = !isYours && button.dataset.photoBackdrop === url;
      button.classList.toggle("is-active", on);
      button.setAttribute("aria-pressed", String(on));
    });
  }

  all("input").forEach((input) => {
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      input.value = "";
      if (!file) return;
      showError("");
      try {
        await studio.open(file);
        using(true);
      } catch (error) {
        showError("That photo couldn't be opened. Try another one, or a JPEG or PNG.");
      }
    });
  });

  async function useBackdrop(url) {
    const image = new Image();
    image.src = url;
    await image.decode();
    using(false, url);
    studio.use(image);
  }
  all("backdrop").forEach((button) => {
    button.addEventListener("click", () => {
      showError("");
      useBackdrop(button.dataset.photoBackdrop).catch(() => showError("That picture couldn't be loaded. Check your connection and try again."));
    });
  });

  // ---------- Moving and zooming ----------

  function showSize() {
    const { least, most, value, usual } = studio.size();
    const percent = Math.round(value * 100);
    slider.min = String(least * 100);
    slider.max = String(most * 100);
    slider.value = String(percent);
    slider.setAttribute("aria-valuetext", `${percent}%`);
    resetButton.disabled = usual;
  }

  slider.addEventListener("input", () => studio.resize(Number(slider.value) / 100));
  slider.addEventListener("change", studio.dropped);
  resetButton.addEventListener("click", studio.reset);

  // ---------- Choices ----------

  root.addEventListener("change", (event) => {
    if (event.target.matches("[data-photo-shape]")) {
      canvas.closest(".studio__stage").dataset.shape = event.target.value;
      studio.settle();
      showSize();
      studio.redraw({ previews: false });
    } else if (event.target.matches("[data-photo-target]")) {
      showSize();
    } else if (event.target.matches("[data-photo-style]")) {
      showSize();
      markStyle();
      studio.redraw({ previews: false });
    } else if (event.target.matches("[data-photo-look], [data-photo-show]")) {
      studio.redraw();
      writeCaption();
    }
  });
  [titleField, minutesField, spotterField].filter(Boolean).forEach((field) => {
    field.addEventListener("input", () => {
      studio.redraw();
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
  let hidden = []; // the rest of the page, switched off while the camera covers it

  function markStyle() {
    styleChips.forEach((chip) => {
      const on = chip.dataset.photoChip === styleNow();
      chip.setAttribute("aria-pressed", String(on));
      if (on && studio.live()) chip.scrollIntoView({ block: "nearest", inline: "center" });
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

  function closeCamera() {
    if (!studio.live()) return;
    studio.closeCamera();
    cover(false);
    cameraInput.focus({ preventScroll: true });
  }

  async function openCamera() {
    if (opening) return;
    opening = true;
    showError("");
    try {
      const cameras = await studio.openCamera(stage);
      const words = root.querySelector('[data-photo-target][value="words"]');
      if (words) words.checked = true;
      showSize();
      hint.hidden = false;
      cover(true);
      markStyle();
      find("shutter").focus({ preventScroll: true });
      flipButton.hidden = cameras < 2;
    } catch (error) {
      refused = true;
      showError("The camera didn't open here. Tap Camera again to use your phone's own camera app, or allow the camera for this site in your browser's settings.");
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
    if (opening || !studio.live()) return;
    opening = true;
    try {
      await studio.flipCamera();
    } catch (error) {
      closeCamera();
      showError("The camera stopped. Tap Camera to try again.");
    }
    opening = false;
  });
  find("shutter").addEventListener("click", () => {
    if (opening || !studio.shoot()) return;
    cover(false);
    cameraInput.focus({ preventScroll: true });
    using(true);
  });
  styleChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      const input = all("style").find((item) => item.value === chip.dataset.photoChip);
      input.checked = true;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeCamera();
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

  const make = async () => new File([await studio.make()], fileName, { type: "image/jpeg" });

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
        body.set("title", styleNow() === "plain" ? "" : titleField.value.trim() || data.title); // no words means no words
        body.set("picture", await studio.toSend(), "photo.jpg");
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

  // ---------- Keeping it just for you ----------

  const keepForm = find("keep");
  if (keepForm) keepForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const go = keepForm.querySelector("button");
    showError("");
    go.disabled = true;
    try {
      await make();
      const body = new FormData(keepForm);
      body.set("picture", await studio.toSend(), "photo.jpg");
      const response = await fetch(keepForm.action, { method: "POST", body, headers: { Accept: "application/json" }, credentials: "same-origin" });
      const answer = response.headers.get("Content-Type") === "application/json" ? await response.json() : {};
      if (answer.next) {
        window.location.assign(answer.next);
        return;
      }
      showError(answer.error || "That didn't save. Refresh the page and try again.");
    } catch (error) {
      showError("That didn't save. Check your connection and try again.");
    }
    go.disabled = false;
  });

  if (copyButton) copyButton.addEventListener("click", async () => {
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
      using(true);
      studio.use(studio.shrink(image));
      return true;
    } catch (error) {
      return false; // private windows can refuse storage
    }
  }

  markStyle();
  writeCaption();
  const backdrop = all("backdrop")[0];
  Promise.all([
    studio.load({ brand: script.dataset.brand, body: script.dataset.body }),
    scannedPhoto()
      .then((found) => found || (backdrop ? useBackdrop(backdrop.dataset.photoBackdrop) : studio.use(studio.shrink(canvas))))
      .catch(() => studio.use(studio.shrink(canvas))),
  ]).then(() => {
    studio.begin();
    // The gym picture behind the canvas is only for while it loads. It showed as a thin line along the top.
    canvas.classList.add("is-drawn");
  });
})();
