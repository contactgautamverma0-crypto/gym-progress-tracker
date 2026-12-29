/*
  The iPhone app's side of the food scanner. food-model.js does the recognising, the same one the website uses.
  The app downloads the engine and the models once, keeps them on the phone, and hands them to this page.
*/
import { lifts, loadFoodModel, pack } from "./food-model.js";

const file = (name) => new URL(name, window.location.href).href;
let loading = null;

async function open(name) {
  const image = new Image();
  image.src = name;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  canvas.getContext("2d").drawImage(image, 0, 0);
  return canvas;
}

window.scanner = {
  /** Gets the engine and the models ready, which takes a few seconds. */
  load() {
    if (!loading) {
      const files = { runtime: file("ort.wasm.min.mjs"), wasm: file("./"), vision: file("vision.onnx"), own: file("model.onnx"), numbers: file("foods.bin"), foods: file("foods.json"), ownLabels: file("labels.json"), bytes: 1 };
      loading = loadFoodModel(files, () => {});
      loading.catch(() => {
        loading = null;
      });
    }
    return loading;
  },

  /**
   * What's in a photo, or in one part of it: { x, y, width, height } in its pixels. `learned` is what you've added
   * before, with its numbers, so those foods are recognised more easily.
   */
  async look(photo, area, learned, most) {
    const model = await this.load();
    const seen = await model.look(await open(photo), { area, bonus: lifts(learned) });
    return { food: seen.food, numbers: pack(seen.vector), guesses: seen.guesses.slice(0, most).map(({ label, chance }) => ({ label, chance })) };
  },
};
window.webkit.messageHandlers.page.postMessage({ name: "ready", value: null });
