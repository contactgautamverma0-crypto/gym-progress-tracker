/*
  The looks and layouts for workout and meal photos.

  SpotPhoto.render() draws one finished picture on a canvas: the photo, a colour
  look, then the workout's or the meal's stats in one of the styles. The photo pages
  use it at full size and for the little style previews; Home uses it for the share card.

  Safari can't narrow a font or blur on a canvas, so the narrow lettering is its
  own font file, letter spacing is done by hand, and looks use blend modes only.
*/
window.SpotPhoto = (() => {
  "use strict";

  const SIZES = { portrait: [1080, 1350], story: [1080, 1920], square: [1080, 1080] };
  // Where words can go. Stories keep clear of Instagram's own buttons and name.
  const SAFE = {
    portrait: { t: 68, r: 68, b: 72, l: 68 },
    story: { t: 210, r: 72, b: 250, l: 72 },
    square: { t: 60, r: 60, b: 62, l: 60 },
  };
  const STYLES = [
    { id: "receipt", name: "Receipt", look: "original" },
    { id: "muscles", name: "Muscles", look: "midnight" },
    { id: "manga", name: "Manga", look: "original" },
    { id: "brush", name: "Ink brush", look: "original" },
    { id: "clean", name: "Clean", look: "original" },
    { id: "big", name: "Big lift", look: "mono" },
    { id: "movie", name: "Movie", look: "midnight" },
    { id: "cover", name: "Cover", look: "original" },
    { id: "snapshot", name: "Snapshot", look: "film" },
    { id: "plain", name: "No words", look: "original" },
  ];
  const LOOKS = [
    { id: "original", name: "Original" },
    { id: "midnight", name: "Midnight" },
    { id: "mono", name: "Black & white" },
    { id: "film", name: "Film" },
  ];

  const LIME = "#c8f53d";
  const INK = "#0b0f14";
  const FAMILY = {
    sans: '"Archivo", system-ui, -apple-system, "Segoe UI", sans-serif',
    tall: '"Photo Tall", "Archivo", "Arial Narrow", sans-serif',
    serif: '"Photo Serif", Georgia, serif',
    mono: '"Photo Mono", ui-monospace, Menlo, Consolas, monospace',
    brush: '"Photo Brush", "Hiragino Mincho ProN", "Yu Mincho", serif',
    pen: '"Photo Pen", "Archivo", sans-serif',
    manga: '"Photo Manga", "Archivo", "Arial Black", sans-serif',
    hand: '"Photo Hand", "Marker Felt", "Comic Sans MS", cursive',
  };
  const FONTS = ['800 60px "Archivo"', '500 30px "Archivo"', '850 60px "Photo Tall"', '500 30px "Photo Tall"', '400 60px "Photo Serif"', 'italic 400 60px "Photo Serif"', '500 30px "Photo Mono"', '400 60px "Photo Hand"'];
  // The Japanese letters have to be asked for by name.
  const JAPANESE = [['400 60px "Photo Manga"', "A1×ガシャンドモグ！"], ['400 60px "Photo Brush"', "力限界突破鍛錬食栄養鉄味"], ['400 60px "Photo Pen"', "A1×"]];
  const TROPHY = "M10 14.66V17a1 1 0 0 1-1 1 2 2 0 0 0-2 2v2M14 14.66V17a1 1 0 0 0 1 1 2 2 0 0 1 2 2v2M17.916 10H19.5A2.5 2.5 0 0 0 22 7.5V5a1 1 0 0 0-1-1h-3M4 22h16M6 9a6 6 0 0 0 12 0V3a1 1 0 0 0-1-1H7a1 1 0 0 0-1 1zM6.084 10H4.5A2.5 2.5 0 0 1 2 7.5V5a1 1 0 0 1 1-1h3";

  const whole = new Intl.NumberFormat("en-AU", { maximumFractionDigits: 0 });

  const art = { word: null, plates: null, wordBox: [0, 7, 595, 92], bubble: null, bar: null, body: { front: {}, back: {} } };
  let c = null; // the canvas being drawn on
  // Where the words sit: `size` is 1 at full size, `x` and `y` move them by a share of the frame.
  // The receipt starts smaller and to one side, so the photo still shows.
  const PLACES = { receipt: { size: 0.7, x: 0.13, y: 0.1 } };
  const SIZE_RANGE = [0.35, 1.3];
  const placeFor = (style) => ({ size: 1, x: 0, y: 0, ...PLACES[style] });
  let unit = 1; // canvas pixels for each pixel of the full-size picture
  let away = 0; // how far the words are from their usual spot, from 0 to 1
  let area = [0, 0, 0, 0]; // what the style drew, before it was moved: x, y, width, height
  let settled = (rect) => rect; // where a rectangle ends up once it's moved
  let onPhoto = false; // small words straight on the photo get a soft shadow, so they stay readable

  // ---------- Loading ----------

  async function shapes(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(url);
    return new DOMParser().parseFromString(await response.text(), "image/svg+xml");
  }

  /** Gets the fonts, the logo and the body map ready. Drawing still works if any of them fail. */
  async function load({ brand, body }) {
    const jobs = [];
    if (document.fonts && document.fonts.load) jobs.push(...FONTS.map((font) => document.fonts.load(font)), ...JAPANESE.map((each) => document.fonts.load(...each)));
    jobs.push(
      shapes(brand).then((svg) => {
        const paths = (id) => [...svg.getElementById(id).querySelectorAll("path")].map((path) => new Path2D(path.getAttribute("d")));
        [art.bubble, art.bar] = paths("mark");
        [art.word, art.plates] = paths("word");
        art.wordBox = svg.getElementById("word").getAttribute("viewBox").split(/\s+/).map(Number);
      }),
    );
    if (body) {
      jobs.push(
        shapes(body).then((svg) => {
          svg.querySelectorAll("path[id]").forEach((path) => {
            const [side, ...rest] = path.id.split("-");
            const move = /translate\((-?\d+)/.exec(path.getAttribute("transform") || "");
            art.body[side][rest.join("-")] = { path: new Path2D(path.getAttribute("d")), dx: move ? Number(move[1]) : 0 };
          });
        }),
      );
    }
    await Promise.allSettled(jobs);
  }

  // ---------- Words ----------

  function type(family, size, weight = 400, italic = false) {
    c.font = `${italic ? "italic " : ""}${weight} ${size}px ${FAMILY[family]}`;
  }

  // Widths and drawing with letter spacing, given in ems of the current size.
  const sizeNow = () => Number.parseFloat(/([\d.]+)px/.exec(c.font)[1]);
  function wide(text, track = 0) {
    return c.measureText(text).width + track * sizeNow() * Math.max(0, [...text].length - 1);
  }

  function say(text, x, y, { align = "left", track = 0, color = "#fff" } = {}) {
    const size = sizeNow();
    const width = wide(text, track);
    const at = align === "center" ? x - width / 2 : align === "right" ? x - width : x;
    c.fillStyle = color;
    c.textAlign = "left";
    c.textBaseline = "alphabetic";
    const write = () => {
      if (!track) {
        c.fillText(text, at, y);
        return;
      }
      const letters = [...text];
      letters.forEach((letter, index) => {
        const before = letters.slice(0, index).join("");
        c.fillText(letter, at + c.measureText(before + letter).width - c.measureText(letter).width + track * size * index, y);
      });
    };
    if (onPhoto) {
      shadow(size < 60 ? 16 : 40, size < 60 ? "rgba(0, 0, 0, 0.6)" : "rgba(0, 0, 0, 0.28)", 1);
      write();
      shadow(0);
      // Again without the shadow, so no letter sits under the next one's.
      if (track) write();
    } else {
      write();
    }
    return width;
  }

  // The biggest size, up to `most`, at which the text fits the width.
  function fit(text, family, weight, most, width, track = 0, italic = false) {
    type(family, 100, weight, italic);
    return Math.min(most, (width / wide(text, track)) * 100);
  }

  function wrap(text, width, most) {
    const lines = [];
    let line = "";
    for (const word of text.split(/\s+/).filter(Boolean)) {
      const next = line ? `${line} ${word}` : word;
      if (!line || wide(next) <= width) line = next;
      else {
        lines.push(line);
        line = word;
      }
    }
    if (line) lines.push(line);
    if (lines.length <= most) return lines;
    const kept = lines.slice(0, most);
    kept[most - 1] = clip(`${kept[most - 1]} ${lines[most]}`, width);
    return kept;
  }

  function clip(text, width) {
    if (wide(text) <= width) return text;
    let short = text;
    while (short.length > 1 && wide(`${short}…`) > width) short = short.slice(0, -1).trimEnd();
    return `${short.replace(/[,·]$/, "")}…`;
  }

  // ---------- Shapes ----------

  function box(x, y, w, h, r) {
    c.beginPath();
    if (c.roundRect) c.roundRect(x, y, w, h, r);
    else c.rect(x, y, w, h);
  }

  function shadow(blur = 0, color = "rgba(0, 0, 0, 0.45)", dy = 0) {
    c.shadowColor = blur ? color : "transparent";
    c.shadowBlur = blur * (c.getTransform ? c.getTransform().a : 1);
    c.shadowOffsetX = 0;
    c.shadowOffsetY = blur ? dy * (c.getTransform ? c.getTransform().a : 1) : 0;
  }

  // A fade to dark that eases in, so there's no visible edge.
  function fade(x0, y0, x1, y1, alpha, w, h, rgb = "6, 9, 13") {
    pinned(() => fadeFrame(x0, y0, x1, y1, alpha * (1 - away * 0.6), w, h, rgb));
  }

  // Draws on the frame itself, not moved or resized with the words.
  function pinned(draw) {
    c.save();
    c.setTransform(unit, 0, 0, unit, 0, 0);
    draw();
    c.restore();
  }

  function fadeFrame(x0, y0, x1, y1, alpha, w, h, rgb) {
    const paint = c.createLinearGradient(x0, y0, x1, y1);
    for (let i = 0; i <= 10; i += 1) {
      const t = i / 10;
      paint.addColorStop(t, `rgba(${rgb}, ${(alpha * t * t * (3 - 2 * t)).toFixed(3)})`);
    }
    c.fillStyle = paint;
    c.fillRect(0, 0, w + 4, h + 4);
  }

  function trophy(x, y, size, color, weight = 2.2) {
    c.save();
    c.translate(x, y);
    c.scale(size / 24, size / 24);
    c.strokeStyle = color;
    c.lineWidth = weight;
    c.lineCap = "round";
    c.lineJoin = "round";
    c.stroke(new Path2D(TROPHY));
    c.restore();
  }

  // The logo: the speech bubble, then the name. `h` is the bubble's height. Returns the width.
  function logo(x, y, h, { ink = "#fff", plate = LIME, bubble = LIME, bar = INK, align = "left", mark = true } = {}) {
    const k = h / 48;
    const [, , wordWidth, wordHeight] = art.wordBox;
    const ws = (h * 0.72) / wordHeight;
    const gap = mark ? h * 0.2 : 0;
    const width = (mark ? 40 * k + gap : 0) + wordWidth * ws;
    let at = align === "center" ? x - width / 2 : align === "right" ? x - width : x;
    if (!art.word) {
      type("sans", h * 0.6, 800);
      say("spot me bro", at, y + h * 0.62, { color: ink });
      return width;
    }
    if (mark) {
      c.save();
      c.translate(at - 4 * k, y);
      c.scale(k, k);
      c.fillStyle = bubble;
      c.fill(art.bubble);
      c.fillStyle = bar;
      c.fill(art.bar);
      c.restore();
      at += 40 * k + gap;
    }
    c.save();
    // Line the middle of the small letters up with the middle of the bubble.
    c.translate(at, y + 20.5 * k - 51.7 * ws);
    c.scale(ws, ws);
    c.fillStyle = ink;
    c.fill(art.word);
    c.fillStyle = plate;
    c.fill(art.plates, "nonzero");
    c.restore();
    return width;
  }

  // The logo in the top corner. It goes to the bottom one when the words have been moved up there.
  function corner(h, s) {
    const [, top, , tall] = settled(area);
    const taken = top < s.t + 84 && top + tall < h - s.b - 70;
    pinned(() => logo(s.l, taken ? h - s.b - 52 : s.t, 58));
  }

  function figure(side, x, y, h, paint) {
    const k = h / 1262;
    c.save();
    c.translate(x, y);
    c.scale(k, k);
    c.translate(-44, -88);
    for (const [area, { path, dx }] of Object.entries(art.body[side])) {
      const look = paint(area);
      if (!look) continue;
      c.save();
      if (dx) c.translate(dx, 0);
      if (look.glow) shadow(look.glow / k, look.color);
      c.fillStyle = look.color;
      c.fill(path);
      c.restore();
    }
    c.restore();
    return 640 * k;
  }

  // ---------- The photo and its look ----------

  function noise(size) {
    const tile = document.createElement("canvas");
    tile.width = size;
    tile.height = size;
    const g = tile.getContext("2d");
    const pixels = g.createImageData(size, size);
    let seed = 11;
    for (let i = 0; i < pixels.data.length; i += 4) {
      seed = (seed * 16807) % 2147483647;
      const value = 128 + ((seed / 2147483647) * 2 - 1) * 90;
      pixels.data[i] = value;
      pixels.data[i + 1] = value;
      pixels.data[i + 2] = value;
      pixels.data[i + 3] = 255;
    }
    g.putImageData(pixels, 0, 0);
    return tile;
  }
  let grain = null;

  // ---------- Manga ink ----------

  // The colours of the ink and the paper for each look.
  const PRINTS = {
    original: { ink: [10, 10, 12], paper: [255, 255, 255] },
    midnight: { ink: [14, 22, 58], paper: [226, 236, 255] },
    mono: { ink: [32, 32, 34], paper: [240, 239, 235] },
    film: { ink: [70, 14, 20], paper: [255, 240, 214] },
  };
  const WASHES = {
    original: { ink: [22, 20, 24], paper: [240, 232, 216], stamp: [176, 32, 42] },
    midnight: { ink: [20, 32, 78], paper: [232, 238, 246], stamp: [190, 52, 48] },
    mono: { ink: [18, 18, 20], paper: [250, 250, 248], stamp: [18, 18, 20] },
    film: { ink: [74, 40, 20], paper: [246, 230, 200], stamp: [186, 48, 26] },
  };
  const rgb = ([r, g, b]) => `rgb(${r}, ${g}, ${b})`;
  const DOT = 9; // pixels between dots at full size
  const BLUR = 28; // how far around a pixel counts as its surroundings, at full size
  const inkwell = { photo: null, soft: null };

  function scratch(key, w, h) {
    const canvas = inkwell[key] || document.createElement("canvas");
    inkwell[key] = canvas;
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    return canvas.getContext("2d", { willReadFrequently: true });
  }

  // How dark each spot has to be to get ink: dots on a slant, as one repeating tile.
  function screen(step) {
    const size = Math.max(3, Math.round(step * Math.SQRT2));
    const tile = new Float32Array(size * size);
    const turn = (2 * Math.PI) / size;
    for (let y = 0; y < size; y += 1) {
      for (let x = 0; x < size; x += 1) tile[y * size + x] = 0.5 + 0.5 * Math.cos(x * turn) * Math.cos(y * turn);
    }
    return { size, tile };
  }

  /**
   * Redraws a photo with one ink on paper. `mark` gets how light a pixel is, how light its surroundings are, and
   * where it is, and answers from 0 for ink to 1 for paper. The light is evened out first, as gym photos are often
   * dark. Moving pictures are done at a smaller size.
   */
  function develop(canvas, { ink, paper }, press) {
    const small = live || quick ? Math.min(1, 480 / canvas.width) : 1;
    const w = Math.max(1, Math.round(canvas.width * small));
    const h = Math.max(1, Math.round(canvas.height * small));
    const g = scratch("photo", w, h);
    g.imageSmoothingQuality = "high";
    g.drawImage(canvas, 0, 0, w, h);
    const pixels = g.getImageData(0, 0, w, h);
    const { data } = pixels;
    const each = Math.max(1, Math.round((BLUR * w) / 1080));
    const sw = Math.max(2, Math.ceil(w / each));
    const sh = Math.max(2, Math.ceil(h / each));
    const s = scratch("soft", sw, sh);
    s.imageSmoothingQuality = "high";
    s.drawImage(canvas, 0, 0, sw, sh);
    const around = s.getImageData(0, 0, sw, sh).data;
    const soft = new Float32Array(sw * sh);
    for (let i = 0; i < soft.length; i += 1) soft[i] = (0.299 * around[i * 4] + 0.587 * around[i * 4 + 1] + 0.114 * around[i * 4 + 2]) / 255;
    // The darkest and lightest parts become black and white, and the middle of the picture a mid grey.
    const sorted = Float32Array.from(soft).sort();
    const at = (share) => sorted[Math.floor(share * (sorted.length - 1))];
    const low = at(0.04);
    const range = Math.max(0.12, at(0.97) - low);
    const middle = Math.min(0.9, Math.max(0.05, (at(0.5) - low) / range));
    const bend = Math.min(1.25, Math.max(0.45, Math.log(0.5) / Math.log(middle)));
    const mark = press(w, h);
    for (let y = 0; y < h; y += 1) {
      const fy = Math.min(sh - 1.001, Math.max(0, ((y + 0.5) * sh) / h - 0.5));
      const row = Math.floor(fy) * sw;
      const ty = fy - Math.floor(fy);
      for (let x = 0; x < w; x += 1) {
        const i = (y * w + x) * 4;
        const fx = Math.min(sw - 1.001, Math.max(0, ((x + 0.5) * sw) / w - 0.5));
        const sx = Math.floor(fx);
        const tx = fx - sx;
        const near = (soft[row + sx] * (1 - tx) + soft[row + sx + 1] * tx) * (1 - ty) + (soft[row + sw + sx] * (1 - tx) + soft[row + sw + sx + 1] * tx) * ty;
        const light = (0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2]) / 255;
        const level = Math.min(1, Math.max(0, (light - low) / range)) ** bend;
        const base = Math.min(1, Math.max(0, (near - low) / range)) ** bend;
        const share = Math.min(1, Math.max(0, mark(level, base, x, y)));
        data[i] = ink[0] + (paper[0] - ink[0]) * share;
        data[i + 1] = ink[1] + (paper[1] - ink[1]) * share;
        data[i + 2] = ink[2] + (paper[2] - ink[2]) * share;
        data[i + 3] = 255;
      }
    }
    g.putImageData(pixels, 0, 0);
    canvas.getContext("2d").drawImage(inkwell.photo, 0, 0, canvas.width, canvas.height);
  }

  // Manga: solid blacks, dots for the greys, and edges picked out like pen lines.
  function dots(w) {
    const { size, tile } = screen(Math.max(2.6, (DOT * w) / 1080));
    const crisp = 7; // how sharp the edge of a dot is
    return (level, base, x, y) => {
      const tone = (level - 0.5) * 1.5 + 0.54 + (level - base) * 1.1;
      return (tone - (0.08 + tile[(y % size) * size + (x % size)] * 0.84)) * crisp + 0.5;
    };
  }

  // Uneven like wet paper: smooth noise from 0 to 1 that repeats, 512 across.
  let damp = null;
  function dampness() {
    if (damp) return damp;
    const size = 512;
    damp = new Float32Array(size * size);
    let seed = 23;
    const chance = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    for (const [cells, weight] of [[12, 0.5], [34, 0.3], [96, 0.2]]) {
      const grid = Float32Array.from({ length: cells * cells }, chance);
      for (let y = 0; y < size; y += 1) {
        const fy = (y * cells) / size;
        const y0 = Math.floor(fy);
        const ty = fy - y0;
        const above = y0 * cells;
        const below = ((y0 + 1) % cells) * cells;
        for (let x = 0; x < size; x += 1) {
          const fx = (x * cells) / size;
          const x0 = Math.floor(fx);
          const x1 = (x0 + 1) % cells;
          const tx = fx - x0;
          damp[y * size + x] += weight * ((grid[above + x0] * (1 - tx) + grid[above + x1] * tx) * (1 - ty) + (grid[below + x0] * (1 - tx) + grid[below + x1] * tx) * ty);
        }
      }
    }
    return damp;
  }

  // Where the wash sits in the frame: left, top, right and bottom, as shares.
  const WASH = { story: [0.02, 0.13, 0.98, 0.75], portrait: [0.02, 0.02, 0.98, 0.73], square: [0.02, 0.02, 0.98, 0.68] };

  // Ink brush: a few flat washes of grey with soft, wandering edges, fading out into the paper.
  function wash(w, h) {
    const paperNoise = dampness();
    const [left, top, right, bottom] = WASH[h / w > 1.5 ? "story" : h / w > 1.1 ? "portrait" : "square"];
    const step = 512 / w;
    const soften = (value) => (value <= 0 ? 0 : value >= 1 ? 1 : value * value * (3 - 2 * value));
    return (level, base, x, y) => {
      const wet = paperNoise[(Math.floor(y * step) & 511) * 512 + (Math.floor(x * step) & 511)];
      // Small differences are mostly grain and squares from the photo's compression, so they're smoothed away.
      const detail = (level - base) * soften((Math.abs(level - base) - 0.015) * 9);
      const dark = 1 - base - detail * 1.9 + (wet - 0.5) * 0.16;
      const grey = 0.05 + 0.2 * soften((dark - 0.2) * 9) + 0.3 * soften((dark - 0.44) * 9) + 0.36 * soften((dark - 0.68) * 9);
      const edge = Math.min((x / w - left) / 0.2, (right - x / w) / 0.2, (((y / h - top) * h) / w) / 0.2, (((bottom - y / h) * h) / w) / 0.2);
      const reach = soften((Math.min(1, edge) - (wet - 0.12) * 0.95) * 3.4);
      return 1 - grey * (0.9 + wet * 0.2) * reach;
    };
  }

  function grade(canvas, look) {
    const g = canvas.getContext("2d");
    if (look.startsWith("ink-") || look.startsWith("wash-")) {
      const [kind, name] = look.split("-");
      try {
        if (kind === "ink") develop(canvas, PRINTS[name] || PRINTS.original, dots);
        else develop(canvas, WASHES[name] || WASHES.original, wash);
      } catch (error) {
        grade(canvas, "mono"); // some privacy settings block reading a canvas
      }
      return;
    }
    const { width: w, height: h } = canvas;
    const fill = (mode, color, alpha = 1) => {
      g.globalCompositeOperation = mode;
      g.globalAlpha = alpha;
      g.fillStyle = color;
      g.fillRect(0, 0, w, h);
    };
    const contrast = (alpha) => {
      g.globalCompositeOperation = "soft-light";
      g.globalAlpha = alpha;
      g.drawImage(canvas, 0, 0);
    };
    if (look === "mono") {
      fill("saturation", "#808080");
      contrast(0.85);
      fill("multiply", "#e6e9ee");
    } else if (look === "midnight") {
      fill("saturation", "#808080", 0.6);
      contrast(0.6);
      fill("multiply", "#93abd2", 0.72);
      fill("lighten", "#0c121b");
    } else if (look === "film") {
      contrast(0.25);
      fill("soft-light", "#ff9d5c", 0.38);
      fill("lighten", "#221a16");
      fill("darken", "#fff0d9");
    }
    if (look === "film" || look === "mono") {
      grain = grain || noise(256);
      fill("overlay", g.createPattern(grain, "repeat"), look === "film" ? 0.2 : 0.13);
    }
    if (look !== "original") {
      const edge = g.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.35, w / 2, h / 2, Math.hypot(w, h) * 0.56);
      edge.addColorStop(0, "rgba(0, 0, 0, 0)");
      edge.addColorStop(1, "rgba(0, 0, 0, 0.42)");
      fill("source-over", edge);
    }
    g.globalCompositeOperation = "source-over";
    g.globalAlpha = 1;
  }

  // The photo filling a w by h frame, zoomed and moved as asked.
  function cover(g, source, w, h, view = {}, mirror = false) {
    const iw = source.naturalWidth || source.videoWidth || source.width;
    const ih = source.naturalHeight || source.videoHeight || source.height;
    const scale = Math.max(w / iw, h / ih) * (view.zoom || 1);
    const dw = iw * scale;
    const dh = ih * scale;
    const clampTo = (value, room) => Math.max(-room, Math.min(room, value));
    const x = (w - dw) / 2 + clampTo((view.x || 0) * w, (dw - w) / 2);
    const y = (h - dh) / 2 + clampTo((view.y || 0) * h, (dh - h) / 2);
    g.imageSmoothingQuality = "high";
    if (mirror) {
      g.save();
      g.translate(w, 0);
      g.scale(-1, 1);
      g.drawImage(source, x, y, dw, dh);
      g.restore();
    } else {
      g.drawImage(source, x, y, dw, dh);
    }
  }

  // Finished backgrounds, newest last. Phones have little room for canvases, so only a few are
  // kept and the oldest is drawn over.
  let layers = [];
  const MOST_BIG = 3;
  const MOST_SMALL = 8;

  // The camera changes all the time, so its backgrounds are drawn again for every frame, on canvases of their own.
  let live = null; // while the camera is on: whether it's mirrored
  const liveLayers = new Map();

  function cameraLayer(source, w, h, look, view, scale) {
    const width = Math.round(w * scale);
    const height = Math.round(h * scale);
    const key = w === SIZES.portrait[0] ? "frame" : "print";
    const canvas = liveLayers.get(key) || document.createElement("canvas");
    liveLayers.set(key, canvas);
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
    cover(canvas.getContext("2d"), source, width, height, view, live.mirror);
    grade(canvas, look);
    return canvas;
  }

  function photoLayer(source, w, h, look, view, scale) {
    if (live) return cameraLayer(source, w, h, look, view, scale);
    if (layers.length && layers[layers.length - 1].source !== source) layers = [];
    const key = [w, h, look, view.zoom, view.x, view.y, scale, /^(ink|wash)-/.test(look) && quick].join("|");
    const found = layers.findIndex((layer) => layer.key === key);
    if (found >= 0) {
      const [layer] = layers.splice(found, 1);
      layers.push(layer);
      return layer.canvas;
    }
    const big = scale > 0.5;
    const alike = layers.filter((layer) => layer.big === big);
    let canvas = null;
    if (alike.length >= (big ? MOST_BIG : MOST_SMALL)) {
      canvas = alike[0].canvas;
      layers.splice(layers.indexOf(alike[0]), 1);
    } else {
      canvas = document.createElement("canvas");
    }
    canvas.width = Math.round(w * scale); // setting the size also clears it
    canvas.height = Math.round(h * scale);
    cover(canvas.getContext("2d"), source, canvas.width, canvas.height, view);
    grade(canvas, look);
    layers.push({ source, key, canvas, big });
    return canvas;
  }

  // How bright part of the picture is, from 0 to 1, so the fade can be stronger on bright photos.
  // Reading a canvas back is slow, so while you're dragging the photo the last answer will do.
  const measured = new Map();
  let quick = false;

  function brightness(layer, y0, y1) {
    const key = `${y0}|${y1}`;
    if (quick && measured.has(key)) return measured.get(key);
    let light = 0.6;
    try {
      const probe = document.createElement("canvas");
      probe.width = 12;
      probe.height = 12;
      const g = probe.getContext("2d", { willReadFrequently: true });
      g.drawImage(layer, 0, layer.height * y0, layer.width, layer.height * (y1 - y0), 0, 0, 12, 12);
      const { data } = g.getImageData(0, 0, 12, 12);
      let sum = 0;
      for (let i = 0; i < data.length; i += 4) sum += 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2];
      light = sum / (144 * 255);
    } catch (error) {
      // Some privacy settings block reading a canvas. A middling answer still looks right.
    }
    measured.set(key, light);
    return light;
  }

  // ---------- The workout or meal, ready to write ----------

  function facts(data, options) {
    if (data.kind === "meal") return mealFacts(data, options);
    const minutes = options.minutes || null;
    const hours = minutes ? Math.floor(minutes / 60) : 0;
    const rest = minutes ? minutes % 60 : 0;
    const day = new Date(`${data.day}T12:00:00`);
    return {
      title: (options.title || data.title || "Workout").trim(),
      date: data.date,
      day,
      minutes,
      time: minutes ? (hours ? `${hours}h ${String(rest).padStart(2, "0")}m` : `${rest} min`) : "",
      top: data.top, // the heaviest set, and the lift it was
      sets: data.sets,
      records: options.records ? data.records : [],
      exercises: options.exercises ? data.exercises : [],
      names: options.exercises && !(data.exercises.length === 1 && data.exercises[0].name === (options.title || data.title)) ? data.exercises.map((exercise) => exercise.name).join(", ") : "",
      streak: options.streak ? data.streak : 0,
      spotter: (options.spotter || "").trim(),
      name: data.name || "",
      areas: data.areas || { main: [], helped: [] },
    };
  }

  // A meal has the same parts as a workout, so most styles draw it the same way: the foods stand in for
  // the exercises, and calories and protein for the top set.
  function mealFacts(data, options) {
    const foods = options.exercises ? data.foods : [];
    return {
      meal: true,
      title: (options.title || data.title).trim(),
      date: data.date,
      day: new Date(`${data.day}T12:00:00`),
      minutes: null,
      time: "",
      kcal: data.kcal,
      protein: data.protein,
      carbs: data.carbs,
      fat: data.fat,
      // Protein is the one to show off. For a snack without much of it, calories are.
      star: data.protein >= 15 ? [String(data.protein), "G", "Protein"] : [data.kcal, "KCAL", options.title || data.title],
      foods: data.foods.length,
      records: [],
      exercises: foods,
      names: foods.map((food) => food.name).join(", "),
      streak: 0,
      spotter: "",
      name: data.name || "",
    };
  }

  const count = (number, word) => `${whole.format(number)} ${word}${number === 1 ? "" : "s"}`;
  // "120 kg × 4" as ["120", "4"].
  const split = (best) => best.replace(/\s*kg/, "").split(/\s*×\s*/);

  function numbers(f) {
    if (f.meal) return [[f.kcal, "Calories"], [`${f.protein} g`, "Protein"], [`${f.carbs} g`, "Carbs"], [`${f.fat} g`, "Fat"]];
    const list = [];
    if (f.time) list.push([f.time, "Time"]);
    list.push([f.top.best, "Top set"]);
    list.push([String(f.sets), f.sets === 1 ? "Set" : "Sets"]);
    if (f.streak) list.push([String(f.streak), "Day streak"]);
    return list;
  }

  // A row of numbers with their names underneath, spread across the width.
  function numberRow(f, x, y, width, { size = 62, label = 27 } = {}) {
    const list = numbers(f);
    type("sans", label, 500);
    const names = list.map(([, name]) => wide(name));
    type("sans", size, 750);
    const values = list.map(([value]) => wide(value, -0.02));
    // Each column is as wide as its number or its name, and the numbers shrink until they all fit.
    const sum = (widths) => widths.reduce((total, one) => total + one, 0);
    const columns = (scale) => values.map((value, index) => Math.max(value * scale, names[index]));
    let k = 1;
    while (k > 0.5 && sum(columns(k)) + 40 * (list.length - 1) > width) k -= 0.02;
    const widths = columns(k);
    const gap = list.length > 1 ? Math.min(96, (width - sum(widths)) / (list.length - 1)) : 0;
    let at = x;
    list.forEach(([value, name], index) => {
      type("sans", size * k, 750);
      say(value, at, y, { track: -0.02 });
      type("sans", label, 500);
      say(name, at + 1, y + label * 1.5, { color: "rgba(255, 255, 255, 0.76)" });
      at += widths[index] + gap;
    });
  }

  // ---------- Styles ----------

  /* Clean: the photo does the talking, with the numbers along the bottom. */
  function clean(f, w, h, s, layer) {
    const light = brightness(layer, 0.55, 1);
    fade(0, h * 0.34, 0, h * 0.94, 0.7 + light * 0.28, w, h);
    fade(0, h * 0.24, 0, 0, 0.3 + brightness(layer, 0, 0.18) * 0.4, w, h);
    const width = w - s.l - s.r;
    let y = h - s.b;

    numberRow(f, s.l, y - 40, width);
    y -= 40 + 62 + 34;
    c.fillStyle = "rgba(255, 255, 255, 0.26)";
    c.fillRect(s.l, y, width, 2);
    y -= 38;

    if (f.records.length) {
      const shown = f.records.slice(0, 2);
      if (f.records.length > 2) {
        type("sans", 30, 600);
        say(`and ${count(f.records.length - 2, "more record")}`, s.l + 46, y, { color: "rgba(255, 255, 255, 0.8)" });
        y -= 46;
      }
      for (const record of shown.reverse()) {
        type("sans", 33, 700);
        trophy(s.l, y - 28, 32, LIME, 2.4);
        const label = "New PR  ";
        const start = s.l + 46;
        const gone = say(label, start, y, { color: LIME });
        type("sans", 33, 600);
        say(clip(`${record.name} ${record.best}`, width - 46 - gone), start + gone, y);
        y -= 48;
      }
      y -= 8;
    }
    if (f.names) {
      type("sans", 32, 500);
      const lines = wrap(f.names, width, 2);
      for (const line of lines.reverse()) {
        say(line, s.l, y, { color: "rgba(255, 255, 255, 0.82)" });
        y -= 42;
      }
      y -= 12;
    }
    const size = fit(f.title, "sans", 800, 112, width, -0.03);
    type("sans", size, 800);
    say(f.title, s.l - size * 0.04, y, { track: -0.03 });
    y -= size * 0.86 + 14;
    type("sans", 32, 600);
    say(f.spotter ? `${f.date}  ·  Spotted by ${f.spotter}` : f.date, s.l, y, { color: "rgba(255, 255, 255, 0.86)" });
    area = [s.l, y - 34, width, h - s.b - y + 34];
    corner(h, s);
  }

  /* Big lift: a record, or the day's heaviest set, as large as it goes. */
  function big(f, w, h, s, layer) {
    fade(0, h * 0.3, 0, h, 0.72 + brightness(layer, 0.5, 1) * 0.25, w, h);
    fade(0, h * 0.2, 0, 0, 0.45, w, h);
    const width = w - s.l - s.r;
    const record = f.records[0];
    const lift = f.meal ? null : record || f.top;
    const [number, reps] = f.meal ? f.star : split(lift.best);
    let y = h - s.b;

    type("sans", 30, 600);
    const small = f.meal
      ? [f.date, f.star[1] === "G" ? `${f.kcal} kcal` : `${f.protein} g protein`, `${f.carbs} g carbs`, `${f.fat} g fat`]
      : [f.date, f.time, count(f.sets, "set"), f.streak ? `${f.streak}-day streak` : ""].filter(Boolean);
    const lines = wrap(small.join("  ·  "), width, 2);
    for (const line of lines.reverse()) {
      say(line, s.l, y, { color: "rgba(255, 255, 255, 0.84)" });
      y -= 42;
    }
    if (record && f.records.length > 1) {
      const more = f.records.slice(1, 3).map((item) => `${item.name} ${item.best}`).join(", ");
      type("sans", 30, 650);
      say(clip(`Also a PR: ${more}${f.records.length > 3 ? ` and ${f.records.length - 3} more` : ""}`, width), s.l, y, { color: LIME });
      y -= 42;
    }
    y -= 14;
    const line = (f.meal ? f.star[2] : `${lift.name} × ${reps}`).toUpperCase();
    const lineSize = fit(line, "tall", 800, 118, width, 0);
    type("tall", lineSize, 800);
    say(line, s.l, y);
    y -= lineSize * 0.74 + 40;

    const numberSize = fit(`${number}\u2009`, "tall", 900, h > 1500 ? 560 : 470, width - 120, -0.025);
    type("tall", numberSize, 900);
    const wideNumber = say(number, s.l - numberSize * 0.03, y, { track: -0.025, color: LIME });
    type("tall", numberSize * 0.24, 850);
    say(f.meal ? f.star[1] : "KG", s.l + wideNumber + numberSize * 0.03, y - numberSize * 0.54, { color: LIME });
    y -= numberSize * 0.72 + 44;
    if (record) trophy(s.l, y - 33, 38, "#fff", 2.4);
    type("sans", 36, 700);
    if (f.meal) say(clip(f.star[2] === f.title ? f.names || f.title : [f.title, f.names].filter(Boolean).join(": "), width), s.l, y);
    else say(record ? "New personal record" : f.title === lift.name ? "Top set" : f.title, s.l + (record ? 54 : 0), y);
    area = [s.l, y - 38, width, h - s.b - y + 38];
    corner(h, s);
  }

  /* Movie: a film poster, with the workout as the cast and crew. */
  function laurel(cx, cy, r, color) {
    c.fillStyle = color;
    for (const side of [-1, 1]) {
      for (let i = 0; i < 9; i += 1) {
        const t = i / 8;
        const angle = Math.PI * (0.62 + t * 0.62);
        const size = r * (0.3 - t * 0.11);
        for (const lean of [-0.62, 0.5]) {
          c.save();
          c.translate(cx + side * Math.cos(angle) * r, cy + Math.sin(angle) * r);
          c.scale(side, 1);
          c.rotate(angle + Math.PI / 2 + lean);
          c.beginPath();
          c.moveTo(0, 0);
          c.quadraticCurveTo(size * 0.5, -size * 0.3, size, 0);
          c.quadraticCurveTo(size * 0.5, size * 0.3, 0, 0);
          c.fill();
          c.restore();
        }
      }
    }
  }

  function movie(f, w, h, s, layer) {
    fade(0, h * 0.34, 0, h * 0.98, 0.86 + brightness(layer, 0.6, 1) * 0.12, w, h);
    fade(0, h * 0.34, 0, 0, 0.62, w, h);
    const width = w - s.l - s.r;
    const mid = w / 2;

    // Tagline and awards at the top.
    let y = s.t + 34;
    let ceiling = y + 40; // where the title has to stop
    const bits = f.meal ? [`${f.kcal} calories`, `${f.protein} g protein`] : [count(f.sets, "set")];
    if (f.minutes) bits.push(count(f.minutes, "minute"));
    if (bits.length < 2 && f.streak) bits.push(`Day ${f.streak}`);
    const tagline = `${bits.join(". ")}.`;
    type("sans", fit(tagline, "sans", 500, 40, width, 0.03), 500);
    say(tagline, mid, y, { align: "center", track: 0.03, color: "rgba(255, 255, 255, 0.92)" });
    if (f.records.length) {
      const shown = f.records.slice(0, 2);
      const r = 92;
      const step = width / shown.length;
      y += 164;
      shown.forEach((record, index) => {
        const cx = s.l + step * (index + 0.5);
        const cy = y;
        laurel(cx, cy, r * 1.42, "rgba(255, 255, 255, 0.92)");
        // Long names take two lines, so they stay readable inside the leaves.
        const room = r * 2.02;
        const name = record.name.toUpperCase();
        type("tall", 40, 800);
        const names = wide(name) > room * 1.25 ? wrap(name, wide(name) * 0.62, 2) : [name];
        const size = Math.min(44, ...names.map((text) => fit(text, "tall", 800, names.length > 1 ? 34 : 44, room)));
        let line = cy - (names.length > 1 ? 58 : 44);
        type("sans", 21, 700);
        say("NEW RECORD", cx, line, { align: "center", track: 0.08 });
        line += 10;
        for (const text of names) {
          line += size * 0.94;
          type("tall", size, 800);
          say(text, cx, line, { align: "center" });
        }
        type("tall", fit(record.best, "tall", 800, 50, r * 1.9), 800);
        say(record.best.toUpperCase(), cx, line + 52, { align: "center", color: LIME });
      });
      ceiling = y + r * 1.42 + 34;
    }

    // Release date, then the billing block, then the title above it.
    y = h - s.b - 50;
    logo(mid, y, 48, { align: "center" });
    y -= 34;

    // One star, not the whole cast. A record is already up in the leaves.
    const credits = [];
    if (f.meal && f.exercises.length) credits.push(["starring", f.exercises[0].name.toUpperCase()]);
    if (!f.meal && !f.records.length) credits.push(["starring", `${f.top.name.toUpperCase()} ${f.top.best.toUpperCase()}`]);
    if (f.spotter) credits.push(["spotted by", f.spotter.toUpperCase()]);
    y -= credits.length ? billing(credits, mid, y, width) + 26 : 16;

    const date = f.day.toLocaleDateString("en-AU", { day: "numeric", month: "long", year: "numeric" }).toUpperCase();
    type("sans", 30, 650);
    say(date, mid, y, { align: "center", track: 0.16, color: LIME });
    y -= 58;
    const title = f.title.toUpperCase();
    const size = Math.min(fit(title, "tall", 850, h > 1200 ? 330 : 250, width, 0.01), Math.max(90, (y - ceiling) / 0.72));
    type("tall", size, 850);
    say(title, mid, y, { align: "center", track: 0.01 });
  }

  // The block of credits under a film title: tall names with small words tucked between them. Returns its height.
  function billing(credits, mid, bottom, width) {
    const size = 47;
    const tiny = 20;
    const pieces = credits.map(([role, name]) => {
      type("sans", tiny, 500);
      const roleWidth = role ? wide(role) + 9 : 0;
      type("tall", size, 500);
      return { role, name, roleWidth, width: roleWidth + wide(name, 0.02) };
    });
    const rows = [[]];
    const space = 20;
    let used = 0;
    for (const piece of pieces) {
      if (rows[rows.length - 1].length && used + space + piece.width > width) {
        rows.push([]);
        used = 0;
      }
      used += (rows[rows.length - 1].length ? space : 0) + piece.width;
      rows[rows.length - 1].push(piece);
    }
    const step = size * 1.02;
    rows.reverse().forEach((row, index) => {
      const total = row.reduce((sum, piece) => sum + piece.width, 0) + space * (row.length - 1);
      let at = mid - total / 2;
      const y = bottom - index * step;
      for (const piece of row) {
        if (piece.role) {
          type("sans", tiny, 500);
          say(piece.role, at, y - 1, { color: "rgba(255, 255, 255, 0.72)" });
        }
        type("tall", size, 500);
        say(piece.name, at + piece.roleWidth, y, { track: 0.02, color: "rgba(255, 255, 255, 0.86)" });
        at += piece.width + space;
      }
    });
    return rows.length * step;
  }

  /* Receipt: the workout or the meal, itemised. */
  function receipt(f, w, h, s) {
    onPhoto = false;
    fade(0, h * 0.2, 0, h, 0.35, w, h);
    const paper = Math.min(690, w - s.l - s.r - 60);
    const pad = 46;
    const inner = paper - pad * 2;
    const items = f.exercises.slice(0, 7);
    const more = f.exercises.length - items.length;
    const best = new Set(f.records.map((record) => record.name));
    const rows = [];
    const add = (height, draw) => rows.push({ height, draw });
    const dash = () =>
      add(34, (y) => {
        c.strokeStyle = "rgba(20, 22, 26, 0.55)";
        c.lineWidth = 2;
        c.setLineDash([9, 8]);
        c.beginPath();
        c.moveTo(pad, y + 14);
        c.lineTo(paper - pad, y + 14);
        c.stroke();
        c.setLineDash([]);
      });
    const pair = (left, right, { size = 27, weight = 500, height = 42, mark = false, color = "#17191d" } = {}) =>
      add(height, (y) => {
        if (mark) {
          c.save();
          c.globalCompositeOperation = "multiply";
          c.fillStyle = "#d3fb4f";
          c.beginPath();
          c.moveTo(pad - 14, y + 1);
          c.lineTo(paper - pad + 10, y - 2);
          c.lineTo(paper - pad + 15, y + height - 7);
          c.lineTo(pad - 10, y + height - 4);
          c.closePath();
          c.fill();
          c.restore();
        }
        type("mono", size, weight);
        const gone = wide(right);
        say(right, paper - pad, y + size * 1.02, { align: "right", color });
        say(clip(left, inner - gone - 22), pad, y + size * 1.02, { color });
      });

    add(70, (y) => logo(paper / 2, y + 2, 56, { align: "center", ink: "#17191d", plate: "#17191d", bubble: "#17191d", bar: "#fbfaf5" }));
    dash();
    pair(f.date.toUpperCase(), f.time ? f.time.toUpperCase() : "");
    pair(`${f.title.toUpperCase()}${f.name ? `, ${f.name.toUpperCase()}` : ""}`, "");
    dash();
    if (f.meal) for (const item of items) pair(item.name.toUpperCase(), item.kcal, { height: 46 });
    else for (const item of items) pair(`${item.sets}x ${item.name.toUpperCase()}`, `${best.has(item.name) ? "PR " : ""}${item.best.replace(/\s*kg\s*×\s*/, "x")}`, { mark: best.has(item.name), height: 46 });
    if (!items.length) for (const record of f.records.slice(0, 4)) pair(`NEW PR ${record.name.toUpperCase()}`, record.best.replace(/\s*kg\s*×\s*/, "x"), { mark: true, height: 46 });
    if (more > 0) pair(`+ ${more} MORE`, "");
    if (items.length || f.records.length) dash();
    if (f.meal) {
      pair("PROTEIN", `${f.protein} G`);
      pair("CARBS", `${f.carbs} G`);
      pair("FAT", `${f.fat} G`);
      pair("TOTAL", `${f.kcal} KCAL`, { size: 36, height: 58, weight: 500 });
    } else {
      pair("SETS", String(f.sets));
      if (f.streak) pair("DAY STREAK", String(f.streak));
      if (f.spotter) pair("SPOTTED BY", f.spotter.toUpperCase().slice(0, 18));
      pair("TOP SET", f.top.best.toUpperCase().replace(/\s*KG\s*×\s*/, "KG x"), { size: 36, height: 58, weight: 500 });
    }
    dash();
    add(92, (y) => {
      // A barcode made from the date.
      let seed = Math.floor(f.day.getTime() / 86400000);
      let x = pad + inner * 0.08;
      const end = paper - pad - inner * 0.08;
      c.fillStyle = "#17191d";
      while (x < end) {
        seed = (seed * 48271) % 2147483647;
        const bar = 2.5 + (seed % 4) * 2;
        c.fillRect(x, y + 4, Math.min(bar, end - x), 72);
        x += bar + 3 + ((seed >> 5) % 3) * 2.4;
      }
    });
    add(44, (y) => {
      type("mono", 24, 500);
      say("NO REFUNDS ON GAINS", paper / 2, y + 28, { align: "center", color: "#17191d" });
    });

    const content = rows.reduce((sum, row) => sum + row.height, 0);
    const height = content + pad * 2 - 10;
    const room = h - s.t - s.b + 30;
    const k = Math.min(1.06, room / height, (w - s.l - s.r) / paper);
    area = [w / 2 - (paper * k) / 2, s.t - 15 + room / 2 - (height * k) / 2, paper * k, height * k];
    c.save();
    c.translate(w / 2, s.t - 15 + room / 2);
    c.rotate(-0.032);
    c.scale(k, k);
    c.translate(-paper / 2, -height / 2);
    // The paper, with torn teeth along the top and bottom.
    const teeth = 23;
    const step = paper / teeth;
    c.beginPath();
    c.moveTo(0, 0);
    for (let i = 0; i < teeth; i += 1) {
      c.lineTo(step * (i + 0.5), 11);
      c.lineTo(step * (i + 1), 0);
    }
    c.lineTo(paper, height);
    for (let i = teeth; i > 0; i -= 1) {
      c.lineTo(step * (i - 0.5), height - 11);
      c.lineTo(step * (i - 1), height);
    }
    c.closePath();
    shadow(70, "rgba(0, 0, 0, 0.6)", 26);
    c.fillStyle = "#fbfaf5";
    c.fill();
    shadow(0);
    c.save();
    c.clip();
    const fold = c.createLinearGradient(0, 0, 0, height);
    [[0, 0.07], [0.12, 0], [0.33, 0.045], [0.34, 0], [0.66, 0.04], [0.67, 0], [0.9, 0], [1, 0.08]].forEach(([at, alpha]) => fold.addColorStop(at, `rgba(60, 62, 70, ${alpha})`));
    c.fillStyle = fold;
    c.fillRect(0, 0, paper, height);
    c.restore();
    let y = pad;
    for (const row of rows) {
      row.draw(y);
      y += row.height;
    }
    c.restore();
  }

  /* Muscles: what you trained, lit up on the body map. */
  function muscles(f, w, h, s, layer) {
    pinned(() => {
      c.fillStyle = `rgba(6, 9, 13, ${0.34 + brightness(layer, 0.1, 0.9) * 0.34})`;
      c.fillRect(0, 0, w, h);
    });
    fade(0, h * 0.5, 0, h, 0.72, w, h);
    const width = w - s.l - s.r;
    const main = new Set(f.areas.main);
    const helped = new Set(f.areas.helped);
    let y = h - s.b;
    numberRow(f, s.l, y - 40, width);
    y -= 40 + 62 + 30;
    const record = f.records[0];
    if (record) {
      type("sans", 32, 700);
      trophy(s.l, y - 27, 31, LIME, 2.4);
      const label = f.records.length > 1 ? `${f.records.length} new PRs  ` : "New PR  ";
      const gone = say(label, s.l + 44, y, { color: LIME });
      type("sans", 32, 600);
      say(clip(f.records.map((item) => `${item.name} ${item.best}`).join(", "), width - 44 - gone), s.l + 44 + gone, y);
      y -= 50;
    }
    const size = fit(f.title, "sans", 800, 92, width, -0.03);
    type("sans", size, 800);
    say(f.title, s.l - size * 0.04, y, { track: -0.03 });
    y -= size * 0.86 + 8;
    type("sans", 31, 600);
    say(f.spotter ? `${f.date}  ·  Spotted by ${f.spotter}` : f.date, s.l, y, { color: "rgba(255, 255, 255, 0.86)" });
    y -= 58;

    const top = s.t + 104;
    const tall = Math.min(y - top, 1120);
    const wideOne = tall * (640 / 1262);
    const gap = Math.min(70, w - wideOne * 2 > 0 ? (w - wideOne * 2) / 4 : 0);
    const paint = (area) => {
      if (main.has(area)) return { color: LIME, glow: 26 };
      if (helped.has(area)) return { color: "rgba(200, 245, 61, 0.42)" };
      if (area === "hair") return { color: "rgba(255, 255, 255, 0.13)" };
      return { color: "rgba(255, 255, 255, 0.24)" };
    };
    const y0 = top + (y - top - tall) / 2;
    figure("front", w / 2 - gap / 2 - wideOne, y0, tall, paint);
    figure("back", w / 2 + gap / 2, y0, tall, paint);
    area = [s.l, top, width, h - s.b - top];
    corner(h, s);
  }

  /* Cover: a magazine front page. */
  function coverStyle(f, w, h, s, layer) {
    fade(0, h * 0.42, 0, h * 0.96, 0.66 + brightness(layer, 0.6, 1) * 0.32, w, h);
    fade(0, h * 0.46, 0, 0, 0.42 + brightness(layer, 0, 0.3) * 0.46, w, h);
    const width = w - s.l - s.r;
    // The issue details run above the name, clear of the letters that hang below it.
    let y = s.t + 8;
    const issue = f.day.toLocaleDateString("en-AU", { day: "numeric", month: "long", year: "numeric" });
    type("sans", 26, 600);
    say(issue, s.l, y);
    if (f.streak) say(`Streak day ${f.streak}`, w - s.r, y, { align: "right" });
    const masthead = "Spot Me Bro";
    const size = fit(masthead, "serif", 400, 400, width + 14, -0.045);
    type("serif", size, 400);
    y += 26 + size * 0.7;
    say(masthead, w / 2, y, { align: "center", track: -0.045 });

    // Cover lines, from the bottom up.
    const column = Math.min(width, 800);
    y = h - s.b;
    const line = (big_, small, most, color = "#fff") => {
      if (small) {
        type("sans", 30, 550);
        for (const text of wrap(small, column, 2).reverse()) {
          say(text, s.l, y, { color: "rgba(255, 255, 255, 0.88)" });
          y -= 40;
        }
        y -= 8;
      }
      const bigSize = fit(big_, "serif", 400, most, width, -0.02, true);
      type("serif", bigSize, 400, true);
      say(big_, s.l - 3, y, { track: -0.02, color });
      y -= bigSize * 0.74 + 34;
    };
    if (f.meal) {
      line(`${f.kcal} kcal`, `${f.carbs} g of carbs and ${f.fat} g of fat`, 104);
      line(`${f.protein} g protein`, "", 104, LIME);
      line(`The ${f.title.toLowerCase()} issue`, f.names, 150);
      return;
    }
    const sets = count(f.sets, "set");
    const rest = [f.time ? `in ${f.time}` : "", f.spotter ? `spotted by ${f.spotter}` : ""].filter(Boolean).join(", ");
    if (f.records.length) line(sets, rest, 104);
    else line(f.top.best, [f.top.name, rest ? `${sets} ${rest}` : sets].join(", "), 104);
    if (f.records.length) {
      const [first, ...others] = f.records;
      line(`${first.best.replace(/\s*×\s*/, " × ")}`, `The ${first.name.toLowerCase()} record${others.length ? `, plus new bests on ${others.map((item) => item.name.toLowerCase()).join(" and ")}` : " nobody saw coming"}`, 104, LIME);
    }
    line(`The ${f.title.toLowerCase()} issue`, f.names, 150);
  }

  /* Snapshot: an instant photo with a note on it. */
  function snapshot(f, w, h, s, layer, source, options, scale) {
    onPhoto = false;
    // The table: the same photo, out of focus and dark.
    const tiny = document.createElement("canvas");
    tiny.width = 18;
    tiny.height = Math.round((18 * h) / w);
    const g = tiny.getContext("2d");
    g.imageSmoothingQuality = "high";
    g.drawImage(layer, 0, 0, tiny.width, tiny.height);
    c.imageSmoothingEnabled = true;
    c.imageSmoothingQuality = "high";
    pinned(() => {
      c.drawImage(tiny, -w * 0.06, -h * 0.06, w * 1.12, h * 1.12);
      c.fillStyle = "rgba(8, 11, 15, 0.5)";
      c.fillRect(0, 0, w, h);
    });

    const room = h - s.t - s.b - 70;
    const frame = Math.min(w - 150, room / 1.24);
    const edge = frame * 0.058;
    const picture = frame - edge * 2;
    const tall = h < 1200 ? picture * 0.94 : picture * 1.04;
    const note = Math.max(150, frame * 0.25);
    const height = edge + tall + note;
    area = [w / 2 - frame / 2, s.t + 6 + (h - s.t - s.b - 60) / 2 - height / 2, frame, height];
    c.save();
    c.translate(w / 2, s.t + 6 + (h - s.t - s.b - 60) / 2);
    c.rotate(-0.035);
    c.translate(-frame / 2, -height / 2);
    shadow(80, "rgba(0, 0, 0, 0.62)", 30);
    c.fillStyle = "#f8f5ee";
    box(0, 0, frame, height, 10);
    c.fill();
    shadow(0);
    const print = photoLayer(source, picture, tall, options.look, options.view, scale);
    c.drawImage(print, edge, edge, picture, tall);
    c.strokeStyle = "rgba(0, 0, 0, 0.18)";
    c.lineWidth = 2;
    c.strokeRect(edge, edge, picture, tall);

    // The date the camera would print.
    const stamp = `${String(f.day.getDate()).padStart(2, "0")} ${String(f.day.getMonth() + 1).padStart(2, "0")} '${String(f.day.getFullYear()).slice(2)}`;
    type("mono", 34, 500);
    shadow(16, "rgba(255, 90, 20, 0.9)");
    say(stamp, edge + picture - 26, edge + tall - 26, { align: "right", track: 0.04, color: "#ffb068" });
    shadow(0);

    const ink = "#23262e";
    const inside = frame - edge * 2 - 10;
    const record = f.records[0];
    const proud = f.meal && f.star[1] === "G"; // enough protein to show off
    const top = f.meal ? `${f.title}, ${proud ? `${f.protein} g protein` : `${f.kcal} kcal`}` : record ? `${record.name} ${record.best} PR!` : `${f.top.name} ${f.top.best}`;
    const size = fit(top, "hand", 400, note * 0.44, inside);
    const mid = edge + tall + note * 0.46;
    type("hand", size, 400);
    say(top, frame / 2, mid, { align: "center", color: ink });
    const foods = f.exercises.slice(0, 3).map((food) => food.name.toLowerCase());
    const rest = f.meal ? [proud ? `${f.kcal} kcal` : "", foods.join(", ")].filter(Boolean).join("  ·  ") || f.date : [f.title === (record || f.top).name ? "" : f.title, f.time, count(f.sets, "set"), f.streak ? `day ${f.streak}` : "", f.spotter ? `thanks ${f.spotter}` : ""].filter(Boolean).join("  ·  ");
    type("hand", fit(rest, "hand", 400, note * 0.27, inside), 400);
    say(rest, frame / 2, mid + note * 0.33, { align: "center", color: "#4a4f5b" });
    c.restore();
    const [, top_, , tall_] = settled(area);
    const covered = away > 0 && top_ + tall_ > h - s.b - 50 && top_ > s.t + 40;
    pinned(() => logo(w / 2, covered ? s.t - 20 : h - s.b - 44, 46, { align: "center" }));
  }

  /* Manga: your photo as ink and dots, cut into panels, with the lift in a burst. */
  function manga(f, w, h, s, layer, source, options) {
    onPhoto = false;
    const print = PRINTS[options.look] || PRINTS.original;
    const ink = rgb(print.ink);
    const paper = rgb(print.paper);
    let seed = 7;
    const chance = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    // Lettering with an outline, so it reads on anything.
    const shout = (text, x, y, size, { color = paper, edge = ink, line = 0.2, turn = 0 } = {}) => {
      c.save();
      c.translate(x, y);
      c.rotate(turn);
      type("manga", size);
      c.textAlign = "center";
      c.textBaseline = "alphabetic";
      if (line) {
        c.lineJoin = "round";
        c.lineWidth = size * line;
        c.strokeStyle = edge;
        c.strokeText(text, 0, 0);
      }
      c.fillStyle = color;
      c.fillText(text, 0, 0);
      c.restore();
    };

    // The panels: two slanted gutters across the photo, lines rushing out of the bottom one, and a border.
    const tall = h > 1500;
    const upper = [h * (tall ? 0.225 : 0.175), h * (tall ? 0.15 : 0.09)];
    const lower = [h * (tall ? 0.715 : 0.71), h * (tall ? 0.765 : 0.775)];
    const edge = 34;
    pinned(() => {
      c.save();
      c.beginPath();
      c.moveTo(0, lower[0]);
      c.lineTo(w, lower[1]);
      c.lineTo(w, h);
      c.lineTo(0, h);
      c.clip();
      c.fillStyle = ink;
      c.fillRect(0, 0, w, h);
      c.fillStyle = paper;
      const cx = w / 2;
      const cy = (lower[1] + h) / 2;
      c.beginPath();
      for (let i = 0; i < 110; i += 1) {
        const angle = chance() * Math.PI * 2;
        const thin = 0.003 + chance() * 0.011;
        const from = 1 + chance() * 0.45;
        const point = (a, r) => [cx + Math.cos(a) * r * w * 0.46, cy + Math.sin(a) * r * (h - cy) * 0.86];
        c.moveTo(...point(angle, from));
        c.lineTo(...point(angle - thin * 2, 4));
        c.lineTo(...point(angle + thin * 2, 4));
      }
      c.fill();
      c.restore();
      for (const [color, thick] of [[ink, 44], [paper, 24]]) {
        c.strokeStyle = color;
        c.lineWidth = thick;
        c.beginPath();
        for (const [left, right] of [upper, lower]) {
          c.moveTo(-60, left - ((right - left) * 60) / w);
          c.lineTo(w + 60, right + ((right - left) * 60) / w);
        }
        c.stroke();
      }
      c.strokeStyle = ink;
      c.lineWidth = 20;
      c.strokeRect(edge, edge, w - edge * 2, h - edge * 2);
      c.strokeStyle = paper;
      c.lineWidth = edge * 2;
      c.strokeRect(0, 0, w, h);
    });

    const record = f.records[0];
    const lift = f.meal ? null : record || f.top;
    const [number, reps] = f.meal ? f.star : split(lift.best);
    const loose = away > 0;

    // The noise it makes: a crash of plates, a boom for a record, or munching.
    const sound = f.meal ? "モグモグ" : record ? "ドン！！" : "ガシャン";
    const k = tall ? 1 : 0.72;
    const top = tall ? 186 : 66;
    [...sound].forEach((letter, index) => {
      const small = letter === "ャ";
      shout(letter, (118 + index * 122) * (tall ? 1 : 0.8) + 24, top + (118 + [0, 62, 84, 128][index]) * k, (small ? 132 : [212, 196, 178, 190][index]) * k, { line: 0.15, turn: [-0.2, -0.1, 0.05, 0.14][index] });
    });

    // The story so far, in a box.
    const boxWidth = 360;
    type("sans", 27, 650);
    const story = wrap([f.title, f.spotter ? `with ${f.spotter} spotting` : ""].filter(Boolean).join(", "), boxWidth - 48, 2);
    const names = f.names ? wrap(f.names, boxWidth - 48, 2) : [];
    const boxHeight = 34 + 38 + (story.length + names.length) * 34 + 6;
    const bx = w - edge - 22 - boxWidth;
    const by = tall ? 214 : edge + 22;
    c.fillStyle = paper;
    c.strokeStyle = ink;
    c.lineWidth = 7;
    c.fillRect(bx, by, boxWidth, boxHeight);
    c.strokeRect(bx, by, boxWidth, boxHeight);
    type("sans", 25, 600);
    say(clip(f.date, boxWidth - 48), bx + 24, by + 44, { color: ink });
    type("sans", 29, 850);
    story.forEach((text, index) => say(text, bx + 24, by + 82 + index * 34, { color: ink }));
    type("sans", 25, 550);
    names.forEach((text, index) => say(text, bx + 24, by + 82 + (story.length + index) * 34, { color: ink }));

    // The burst.
    const cx = w / 2 + 6;
    const cy = lower[0] - (tall ? 96 : h > 1200 ? 66 : 98);
    const rx = tall ? 400 : 356;
    const ry = tall ? 222 : h > 1200 ? 172 : 144;
    const points = 17;
    c.beginPath();
    for (let i = 0; i < points * 2; i += 1) {
      const angle = (i / points) * Math.PI;
      const reach = i % 2 ? 0.76 + chance() * 0.06 : 1.02 + chance() * 0.15;
      c.lineTo(cx + Math.cos(angle) * rx * reach, cy + Math.sin(angle) * ry * reach);
    }
    c.closePath();
    c.fillStyle = paper;
    c.fill();
    c.lineWidth = 10;
    c.lineJoin = "round";
    c.strokeStyle = ink;
    c.stroke();
    c.save();
    c.translate(cx, cy);
    c.rotate(-0.06);
    const inside = rx * 1.36;
    const name = (f.meal ? f.star[2] : `${lift.name} × ${reps}`).toUpperCase();
    type("manga", 100);
    const nameSize = Math.min(tall ? 46 : h > 1200 ? 40 : 34, (inside / wide(name)) * 100 * 0.86);
    const unitText = `${f.meal ? f.star[1] : "KG"}!!`;
    // The number and its unit side by side, as big as the burst allows.
    const together = wide(String(number)) + 8 + wide(unitText) * 0.36;
    const big_ = Math.min(tall ? 218 : h > 1200 ? 172 : 146, (inside / together) * 100);
    const across = (together * big_) / 100;
    const base = big_ * 0.42 + nameSize * 0.34;
    type("manga", big_);
    say(String(number), -across / 2, base, { color: ink });
    type("manga", big_ * 0.36);
    say(unitText, across / 2, base, { align: "right", color: ink });
    type("manga", nameSize);
    say(name, 0, base - big_ * 0.86, { align: "center", color: ink });
    c.restore();

    // The headline and the numbers.
    const width = w - edge * 2 - 60;
    const headline = `${(record ? (f.records.length > 1 ? `${f.records.length} new records` : "New record") : f.title).toUpperCase()}!`;
    type("manga", 100);
    const headSize = Math.min(tall ? 122 : 84, (width / (wide(headline) + 24)) * 100);
    const y = tall ? h - 300 : h - 196;
    shout(headline, w / 2, y, headSize, { turn: 0.02, line: loose ? 0.26 : 0.2 });
    const numbers_ = f.meal ? [f.star[1] === "G" ? `${f.kcal} kcal` : `${f.protein} g protein`, `${f.carbs} g carbs`, `${f.fat} g fat`] : [count(f.sets, "set"), f.time, f.streak ? `day ${f.streak}` : ""].filter(Boolean);
    const strip = numbers_.join("   ").toUpperCase();
    type("manga", 100);
    const stripSize = Math.min(tall ? 42 : 34, ((width - 70) / wide(strip)) * 100);
    type("manga", stripSize);
    const stripWidth = wide(strip) + 70;
    const stripTall = stripSize * 1.75;
    const sy = y + (tall ? 48 : 26);
    c.fillStyle = paper;
    c.fillRect(w / 2 - stripWidth / 2, sy, stripWidth, stripTall);
    c.strokeStyle = ink;
    c.lineWidth = 7;
    c.strokeRect(w / 2 - stripWidth / 2, sy, stripWidth, stripTall);
    say(strip, w / 2, sy + stripTall * 0.5 + stripSize * 0.37, { align: "center", color: ink });
    area = [edge, top - 20, w - edge * 2, sy + stripTall - top + 20];
    pinned(() => logo(w / 2, h - edge - (tall ? 92 : 56), tall ? 50 : 38, { align: "center", ink: paper }));
  }

  /* Ink brush: your photo as a wash of ink on paper, with a stroke of the brush under it. */
  function brush(f, w, h, s, layer, source, options) {
    onPhoto = false;
    const print = WASHES[options.look] || WASHES.original;
    const ink = rgb(print.ink);
    const paper = rgb(print.paper);
    const stamp = rgb(print.stamp);
    const tall = h > 1500;
    const middle = h > 1200; // a post, rather than a square
    let seed = 5;
    const chance = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    const loose = away > 0;
    // Words on the wash get a line of paper around them, so they read wherever they're moved to.
    const write = (text, x, y, family, size, color, halo = 0.16) => {
      type(family, size);
      c.textAlign = "left";
      c.lineJoin = "round";
      if (halo) {
        c.strokeStyle = paper;
        c.lineWidth = size * halo;
        c.strokeText(text, x, y);
      }
      c.fillStyle = color;
      c.fillText(text, x, y);
    };

    const record = f.records[0];
    const left = 76;
    const strokeY = h * (tall ? 0.772 : middle ? 0.76 : 0.72);
    const strokeWide = tall ? 146 : middle ? 122 : 104;

    // Strength, or food, in red. Down the side: breaking limits, training, or nourishment.
    const big_ = tall ? 330 : middle ? 236 : 196;
    const top = tall ? s.t + 10 : 44;
    write(f.meal ? "食" : "力", w - left - big_ + 14, top + big_ * 0.9, "brush", big_, stamp, 0.05);
    const side = tall ? 88 : middle ? 68 : 56;
    [...(f.meal ? "栄養" : record ? "限界突破" : "鍛錬")].forEach((letter, index) => write(letter, left, top + side * (1 + index * 1.16), "brush", side, ink, 0.14));

    // The stroke: many hairs, running dry towards the end.
    const x0 = left - 6;
    const x1 = w - left + 10;
    c.save();
    c.translate(w / 2, strokeY);
    c.rotate(-0.05);
    c.translate(-w / 2, 0);
    c.strokeStyle = ink;
    c.lineCap = "round";
    const hairs = Math.round(strokeWide * 0.8);
    const long = x1 - x0;
    for (let i = 0; i < hairs; i += 1) {
      const across = (i / hairs - 0.5) * strokeWide;
      const curve = 1 - Math.abs((across / strokeWide) * 2) ** 3;
      const from = x0 + chance() * 34 - curve * 14;
      const to = x1 - chance() ** 2 * long * 0.36 * (1.2 - curve * 0.4) + curve * 10;
      const bow = across + strokeWide * 0.07 + Math.sin(i) * 1.5;
      c.globalAlpha = 0.6 + chance() * 0.4;
      c.lineWidth = 1.4 + chance() * 3;
      c.beginPath();
      c.moveTo(from, across);
      c.quadraticCurveTo((from + to) / 2, bow, to, across);
      if (chance() > 0.5) {
        c.moveTo(to + 10, across);
        c.lineTo(to + 10 + chance() * long * 0.09, across);
      }
      c.stroke();
    }
    c.fillStyle = ink;
    for (let i = 0; i < 26; i += 1) {
      c.globalAlpha = 0.3 + chance() * 0.6;
      c.beginPath();
      c.arc(w * 0.74 + chance() * w * 0.2, (chance() - 0.5) * strokeWide * 1.7, 1 + chance() ** 2 * 7, 0, Math.PI * 2);
      c.fill();
    }
    c.globalAlpha = 1;
    const [number, reps] = f.meal ? f.star : split((record || f.top).best);
    const weight = `${number} ${f.meal ? f.star[1] : "KG"}`;
    const size = fit(weight, "pen", 400, strokeWide * 0.92, long * 0.66);
    type("pen", size);
    say(weight, left + 40, size * 0.36, { color: paper });
    c.restore();

    // What it was, then the rest in one line, and a red seal.
    const sealSize = tall ? 122 : middle ? 104 : 88;
    const room = w - left * 2 - sealSize - 40;
    const lift = f.meal ? f.star[2] : `${(record || f.top).name} × ${reps}`;
    const headline = f.meal ? (f.star[2] === f.title ? f.title : `${lift}, ${f.title.toLowerCase()}`) : record ? `${lift}, a new record` : lift;
    let y = strokeY + strokeWide * 0.5 + (tall ? 92 : middle ? 74 : 62);
    const first = y;
    const lineSize = fit(headline, "pen", 400, tall ? 50 : middle ? 43 : 37, room);
    write(headline, left, y, "pen", lineSize, ink, loose ? 0.3 : 0);
    const rest = f.meal ? [`${f.kcal} kcal`, `${f.carbs} g carbs`, `${f.fat} g fat`] : [f.title === (record || f.top).name ? "" : f.title, count(f.sets, "set"), f.time, f.streak ? `day ${f.streak}` : "", f.spotter ? `spotted by ${f.spotter}` : ""];
    const line = rest.filter(Boolean).join(", ");
    y += tall ? 58 : middle ? 48 : 42;
    write(line, left, y, "pen", fit(line, "pen", 400, tall ? 34 : middle ? 31 : 28, room), ink, loose ? 0.3 : 0);
    c.save();
    c.translate(w - left - sealSize / 2, first + (y - first) / 2 - (tall ? 12 : 10));
    c.rotate(0.05);
    c.fillStyle = stamp;
    box(-sealSize / 2, -sealSize / 2, sealSize, sealSize, sealSize * 0.12);
    c.fill();
    type("brush", sealSize * 0.82);
    say(f.meal ? "味" : "鉄", 0, sealSize * 0.3, { align: "center", color: paper });
    c.restore();
    area = [left - 20, top - 10, w - left * 2 + 40, y + 16 - top];
    pinned(() => logo(left, h - (tall ? 160 : middle ? 78 : 66), tall ? 46 : 38, { ink, plate: ink, bubble: ink, bar: rgb([200, 245, 61]) }));
  }

  const DRAW = { brush, manga, clean, big, movie, receipt, muscles, cover: coverStyle, snapshot, plain() {} }; // plain is just the photo

  /**
   * Draws a workout photo.
   * `source` is the photo: an image or a canvas. `options.quick` is for while it's being dragged.
   * `scale` makes small previews: 0.2 draws a 216-pixel-wide picture.
   * `options.place` is where the words go and how big they are. `options.camera` is for a video as the
   * source, and says whether to mirror it.
   */
  function render(canvas, data, options, source, scale = 1) {
    const shape = SIZES[options.shape] ? options.shape : "portrait";
    const [w, h] = SIZES[shape];
    const style = DRAW[options.style] ? options.style : "clean";
    quick = Boolean(options.quick);
    const settings = { ...options, look: options.look || STYLES.find((item) => item.id === style).look, view: options.view || {} };
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
    c = canvas.getContext("2d");
    live = options.camera || null;
    unit = scale;
    const place = { ...placeFor(style), ...options.place };
    const s = SAFE[shape];
    // The words along the bottom grow from their corner, and everything else from the middle.
    const [ax, ay] = style === "clean" || style === "big" ? [s.l, h - s.b] : [w / 2, h / 2];
    const dx = ax + place.x * w;
    const dy = ay + place.y * h;
    const onItsOwn = ["receipt", "snapshot", "manga", "brush", "plain"].includes(style); // on paper, so it reads the same anywhere
    away = onItsOwn ? Number(place.x !== 0 || place.y !== 0 || place.size !== 1) : Math.min(1, (Math.abs(place.x) + Math.abs(place.y)) / 0.4);
    settled = ([x, y, wide_, tall_]) => [dx + (x - ax) * place.size, dy + (y - ay) * place.size, wide_ * place.size, tall_ * place.size];
    c.save();
    const layer = photoLayer(source, w, h, `${{ manga: "ink-", brush: "wash-" }[style] || ""}${settings.look}`, settings.view, scale);
    c.drawImage(layer, 0, 0);
    c.scale(scale, scale);
    if (away && !onItsOwn) {
      c.fillStyle = `rgba(6, 9, 13, ${0.3 * away})`;
      c.fillRect(0, 0, w, h);
    }
    c.translate(dx, dy);
    c.scale(place.size, place.size);
    c.translate(-ax, -ay);
    onPhoto = true;
    area = [s.l, s.t, w - s.l - s.r, h - s.t - s.b];
    DRAW[style](style === "plain" ? null : facts(data, settings), w, h, s, layer, source, settings, scale);
    c.restore();
    live = null;
    const [x, y, across, down] = settled(area);
    return { x: x / w, y: y / h, w: across / w, h: down / h }; // where the words ended up, as shares of the frame
  }

  /** Lets go of the camera's canvases. */
  function forgetCamera() {
    liveLayers.clear();
    inkwell.photo = null;
    inkwell.soft = null;
  }

  return { SIZES, STYLES, LOOKS, SIZE_RANGE, placeFor, load, render, forgetCamera };
})();
