// Names the food in a photo, on the phone, with ONNX Runtime Web. Nothing is uploaded.
//
// Two models look at it. vision.onnx (TinyCLIP) turns a photo into 512 numbers. foods.bin has 512 for
// each food, worked out from descriptions of how it looks, and the closest foods are the likeliest.
// model.onnx is this app's own model, trained on 101 dishes, so it has a say on those.
//
// ml/build_scanner.py makes the numbers and ml/test_scanner.py does the same sums in Python.

const SIZE = 224;
const OWN_SHARE = 224 / 256; // the app's own model learned from the middle of each photo
const VISION = { mean: [0.48145466, 0.4578275, 0.40821073], std: [0.26862954, 0.26130258, 0.27577711] };
const OWN = { mean: [0.485, 0.456, 0.406], std: [0.229, 0.224, 0.225] };

async function download(url, received) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url} didn't download (${response.status}).`);
  if (!response.body) return new Uint8Array(await response.arrayBuffer());
  const reader = response.body.getReader();
  const parts = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value);
    size += value.length;
    received(value.length);
  }
  const bytes = new Uint8Array(size);
  let at = 0;
  for (const part of parts) {
    bytes.set(part, at);
    at += part.length;
  }
  return bytes;
}

async function json(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url} didn't download (${response.status}).`);
  return response.json();
}

// ---------- Photos to numbers ----------

// One part of a picture, squeezed into a small square. Big ones are halved in steps first, so the
// shrink is smooth, like the one the models learned from.
function squeeze(picture, area) {
  let { x, y, width, height } = area;
  let source = picture;
  while (width > SIZE * 2 || height > SIZE * 2) {
    const canvas = document.createElement("canvas");
    canvas.width = width > SIZE * 2 ? Math.round(width / 2) : Math.round(width);
    canvas.height = height > SIZE * 2 ? Math.round(height / 2) : Math.round(height);
    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(source, x, y, width, height, 0, 0, canvas.width, canvas.height);
    source = canvas;
    x = y = 0;
    ({ width, height } = canvas);
  }
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIZE;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.imageSmoothingQuality = "high";
  context.drawImage(source, x, y, width, height, 0, 0, SIZE, SIZE);
  return context.getImageData(0, 0, SIZE, SIZE).data;
}

function toFloats(pixels, { mean, std }) {
  const plane = SIZE * SIZE;
  const floats = new Float32Array(3 * plane);
  for (let i = 0, p = 0; i < plane; i += 1, p += 4) {
    for (let colour = 0; colour < 3; colour += 1) {
      floats[i + colour * plane] = (pixels[p + colour] / 255 - mean[colour]) / std[colour];
    }
  }
  return floats;
}

function middle(picture, share = 1) {
  const side = Math.min(picture.width, picture.height) * share;
  return { x: (picture.width - side) / 2, y: (picture.height - side) / 2, width: side, height: side };
}

const shrinkAround = ({ x, y, width, height }, share) => ({
  x: x + (width * (1 - share)) / 2,
  y: y + (height * (1 - share)) / 2,
  width: width * share,
  height: height * share,
});

// ---------- Numbers to foods ----------

function unit(values) {
  const length = Math.hypot(...values);
  return values.map((value) => value / length);
}

function logSoftmax(values) {
  const most = Math.max(...values);
  const total = Math.log(values.reduce((sum, value) => sum + Math.exp(value - most), 0));
  return values.map((value) => value - most - total);
}

// How alike two photos' numbers are: 1 is the same photo, and photos of one dish are mostly 0.65 or more.
function alike(one, other) {
  let sum = 0;
  for (let i = 0; i < one.length; i += 1) sum += one[i] * other[i];
  return sum;
}

// ---------- Learning from what you add ----------

// A photo's numbers as text, small enough to keep a few hundred of.
export function pack(numbers) {
  const most = Math.max(...numbers.map(Math.abs));
  return btoa(String.fromCharCode(...numbers.map((value) => Math.round((value / most) * 127) + 128)));
}

function unpack(text) {
  return unit(Array.from(atob(text), (letter) => letter.charCodeAt(0) - 128));
}

// How much to lift each food, going by your own photos of it, each with its label and packed numbers.
// Worked out from how alike photos of the same dish are, and photos of different ones: 0.68 is as
// likely either way, 0.95 is nearly certain.
export function lifts(learned) {
  const kept = learned.map(({ label, numbers }) => ({ label, numbers: unpack(numbers) }));
  let found = null;
  return (label, numbers) => {
    if (!found) {
      found = new Map();
      for (const item of kept) {
        const lift = Math.min(4, Math.max(0, (alike(item.numbers, numbers) - 0.68) * 15));
        found.set(item.label, Math.max(lift, found.get(item.label) || 0));
      }
    }
    return found.get(label) || 0;
  };
}

export async function loadFoodModel(files, progress) {
  let bytes = 0;
  const received = (count) => {
    bytes += count;
    progress(Math.min(1, bytes / files.bytes));
  };
  const [ort, vision, own, packed, info, ownLabels] = await Promise.all([
    import(files.runtime),
    download(files.vision, received),
    download(files.own, received),
    download(files.numbers, () => {}),
    json(files.foods),
    json(files.ownLabels),
  ]);
  progress(1);
  ort.env.wasm.wasmPaths = files.wasm;
  ort.env.wasm.numThreads = 1; // threads need cross-origin isolation, which this site doesn't use
  const options = { executionProviders: ["wasm"] };
  const visionSession = await ort.InferenceSession.create(vision, options);
  const ownSession = await ort.InferenceSession.create(own, options);

  const { foods, size, scales } = info;
  const numbers = new Int8Array(packed.buffer);
  const ownPlace = new Map(ownLabels.map((label, index) => [label, index]));

  function closeness(vector, row) {
    let sum = 0;
    for (let i = 0, at = row * size; i < size; i += 1, at += 1) sum += vector[i] * numbers[at];
    return sum * scales[row];
  }

  async function see(picture, areas) {
    const total = new Float32Array(size);
    for (const area of areas) {
      const input = new ort.Tensor("float32", toFloats(squeeze(picture, area), VISION), [1, 3, SIZE, SIZE]);
      const output = await visionSession.run({ [visionSession.inputNames[0]]: input });
      output[visionSession.outputNames[0]].data.forEach((value, index) => {
        total[index] += value;
      });
    }
    return unit(total);
  }

  // Every food with how likely it is, likeliest first. area is one part of the picture, or null for all
  // of it. bonus(label, vector) can lift foods this person has scanned before.
  async function look(picture, { area = null, bonus = () => 0 } = {}) {
    const square = area || middle(picture);
    const everything = { x: 0, y: 0, width: picture.width, height: picture.height };
    const vector = await see(picture, area ? [area] : [square, everything]);
    const input = new ort.Tensor(
      "float32",
      toFloats(squeeze(picture, shrinkAround(square, OWN_SHARE)), OWN),
      [1, 3, SIZE, SIZE]
    );
    const output = await ownSession.run({ [ownSession.inputNames[0]]: input });
    const own = logSoftmax(Array.from(output[ownSession.outputNames[0]].data));
    const near = foods.map((label, row) => closeness(vector, row));
    const scores = foods.map((label, row) => {
      const say = ownPlace.has(label) ? info.own_weight * own[ownPlace.get(label)] : info.others;
      return info.sharpness * near[row] + say + bonus(label, vector);
    });
    const guesses = logSoftmax(scores)
      .map((value, row) => ({ label: foods[row], chance: Math.exp(value) }))
      .sort((a, b) => b.chance - a.chance);
    let other = -1;
    for (let row = foods.length; row < foods.length + info.not_food; row += 1) {
      other = Math.max(other, closeness(vector, row));
    }
    return { guesses, vector, food: other - Math.max(...near) < info.not_food_lead };
  }

  return { look };
}
