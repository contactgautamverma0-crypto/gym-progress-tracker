/*
  Choosing a profile picture. The middle of the photo is cut to a small square here, on your phone,
  so it's quick to send and nothing else in the file goes with it, like where it was taken.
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

  async function cut(file) {
    const photo = await open(file);
    const width = photo.naturalWidth || photo.width;
    const height = photo.naturalHeight || photo.height;
    const side = Math.min(width, height);
    const canvas = document.createElement("canvas");
    canvas.width = SIDE;
    canvas.height = SIDE;
    const pen = canvas.getContext("2d");
    pen.fillStyle = "#fff"; // behind a see-through picture
    pen.fillRect(0, 0, SIDE, SIDE);
    pen.imageSmoothingQuality = "high";
    // People are usually near the top of a tall photo, so it's cut from a bit above the middle.
    pen.drawImage(photo, (width - side) / 2, (height - side) * 0.35, side, side, 0, 0, SIDE, SIDE);
    for (const quality of [0.86, 0.75, 0.6, 0.45, 0.3]) {
      const blob = await jpeg(canvas, quality);
      if (blob && blob.size <= MOST) return blob;
    }
    throw new Error("too big");
  }

  input.addEventListener("change", async () => {
    const [file] = input.files;
    if (!file) return;
    problem.hidden = true;
    form.classList.add("is-busy");
    try {
      const small = new File([await cut(file)], "picture.jpg", { type: "image/jpeg" });
      const list = new DataTransfer();
      list.items.add(small);
      input.files = list.files;
      form.requestSubmit ? form.requestSubmit() : form.submit();
    } catch (error) {
      form.classList.remove("is-busy");
      input.value = "";
      problem.textContent = "That photo didn't open. Try another one.";
      problem.hidden = false;
    }
  });
})();
