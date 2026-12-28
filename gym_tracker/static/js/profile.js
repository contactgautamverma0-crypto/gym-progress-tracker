/*
  Choosing a profile picture. You move and zoom the photo inside a circle, and that part is cut out
  here, on your phone, so it's quick to send and nothing else in the file goes with it, like where
  it was taken.
*/
(() => {
  "use strict";

  const form = document.querySelector("[data-picture-form]");
  const input = form && form.querySelector("[data-picture-input]");
  const problem = document.querySelector("[data-picture-error]");
  if (!input) return;
  const SIDE = 400; // pixels
  const MOST = 52 * 1024; // bytes; the server takes a little more

  const jpeg = (canvas, quality) => new Promise((done) => canvas.toBlob(done, "image/jpeg", quality));

  // The same as readPhoto() in workout-photo.js.
  async function open(file) {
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

  // ---------- Cropping ----------

  const dialog = document.querySelector("[data-crop]");
  const stage = dialog.querySelector("[data-crop-canvas]");
  const slider = dialog.querySelector("[data-crop-size]");
  const MAX_ZOOM = 4;
  let photo = null;
  let view = { zoom: 1, x: 0, y: 0 }; // x and y are shares of the circle's width

  function sizes() {
    const width = photo.naturalWidth || photo.width;
    const height = photo.naturalHeight || photo.height;
    const scale = view.zoom / Math.min(width, height);
    return [width * scale, height * scale];
  }

  // The photo always fills the circle.
  function settle() {
    const [width, height] = sizes();
    const within = (value, size) => Math.max(-(size - 1) / 2, Math.min((size - 1) / 2, value));
    view.x = within(view.x, width);
    view.y = within(view.y, height);
  }

  function paint(canvas) {
    const side = canvas.width;
    const [width, height] = sizes();
    const pen = canvas.getContext("2d");
    pen.fillStyle = "#fff"; // behind a see-through picture
    pen.fillRect(0, 0, side, side);
    pen.imageSmoothingQuality = "high";
    pen.drawImage(photo, ((1 - width) / 2 + view.x) * side, ((1 - height) / 2 + view.y) * side, width * side, height * side);
  }

  function show() {
    settle();
    slider.value = String(Math.round(view.zoom * 100));
    paint(stage);
  }

  function zoomTo(next) {
    const before = view.zoom;
    view.zoom = Math.max(1, Math.min(MAX_ZOOM, next));
    view.x *= view.zoom / before;
    view.y *= view.zoom / before;
    show();
  }

  window.SpotTouch(stage, {
    move(dx, dy) {
      view.x += dx;
      view.y += dy;
      show();
    },
    zoom: (factor) => zoomTo(view.zoom * factor),
  });
  slider.addEventListener("input", () => zoomTo(Number(slider.value) / 100));

  async function cut() {
    const canvas = document.createElement("canvas");
    canvas.width = SIDE;
    canvas.height = SIDE;
    paint(canvas);
    for (const quality of [0.86, 0.75, 0.6, 0.45, 0.3]) {
      const blob = await jpeg(canvas, quality);
      if (blob && blob.size <= MOST) return blob;
    }
    throw new Error("too big");
  }

  function fail() {
    form.classList.remove("is-busy");
    input.value = "";
    problem.textContent = "That photo didn't open. Try another one.";
    problem.hidden = false;
  }

  async function send() {
    form.classList.add("is-busy");
    try {
      const small = new File([await cut()], "picture.jpg", { type: "image/jpeg" });
      const list = new DataTransfer();
      list.items.add(small);
      input.files = list.files;
      form.requestSubmit ? form.requestSubmit() : form.submit();
    } catch (error) {
      fail();
    }
  }

  input.addEventListener("change", async () => {
    const [file] = input.files;
    if (!file) return;
    problem.hidden = true;
    try {
      photo = await open(file);
    } catch (error) {
      fail();
      return;
    }
    // People are usually near the top of a tall photo, so it starts a bit above the middle.
    view = { zoom: 1, x: 0, y: 0 };
    view.y = (sizes()[1] - 1) * 0.15;
    show();
    dialog.returnValue = "";
    if (dialog.showModal) dialog.showModal();
    else send();
  });

  dialog.addEventListener("close", () => {
    if (dialog.returnValue === "save") send();
    else input.value = "";
  });
})();
