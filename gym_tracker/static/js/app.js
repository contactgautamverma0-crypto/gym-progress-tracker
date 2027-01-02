/*
  Spot Me Bro: the moving parts.

  The pages work without this file. It adds the barbell plates, the live
  preview on the log form, count-ups, toasts, the delete confirmation and
  the record and badge celebration.
*/
(() => {
  "use strict";

  const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
  const reducedMotion = () => motionQuery.matches;
  const LOCALE = "en-AU";

  /* ---------- Numbers (mirrors gym_tracker/formatting.py) ---------- */

  const weightFormat = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 });
  const estimateFormat = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const formatWeight = (value) => weightFormat.format(value);
  const formatEstimate = (value) => estimateFormat.format(value);

  // Epley formula, the same as estimated_1rm() in gym_tracker/analytics.py.
  const estimatedMax = (weight, reps) => (reps === 1 ? weight : weight * (1 + reps / 30));

  function parseNumber(text) {
    const cleaned = String(text == null ? "" : text).trim().replace(",", ".");
    return cleaned === "" ? NaN : Number(cleaned);
  }

  function readJson(id, fallback) {
    const element = document.getElementById(id);
    if (!element) return fallback;
    try {
      return JSON.parse(element.textContent);
    } catch (error) {
      return fallback;
    }
  }

  // Restart a CSS animation by toggling its class.
  function replay(element, className) {
    element.classList.remove(className);
    void element.getBoundingClientRect();
    element.classList.add(className);
  }

  // Keep a number's width steady while it counts, so nothing beside it jumps.
  function reserveWidth(element) {
    element.style.minWidth = `${Math.ceil(element.getBoundingClientRect().width)}px`;
  }

  function whenFontsReady() {
    const timeout = new Promise((resolve) => window.setTimeout(resolve, 700));
    return document.fonts && document.fonts.ready ? Promise.race([document.fonts.ready, timeout]) : timeout;
  }

  function whenVisible(element, callback) {
    if (!("IntersectionObserver" in window)) {
      callback();
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          observer.disconnect();
          callback();
        }
      },
      { threshold: 0.35 }
    );
    observer.observe(element);
  }

  /* ---------- Plate maths (mirrors gym_tracker/plates.py) ---------- */

  const BAR_WEIGHT = 20;
  const MAX_TARGET = 10000;
  const PLATE_QUARTERS = [100, 80, 60, 40, 20, 10, 5, 2, 1]; // 25 kg down to 0.25 kg

  function loadBar(target) {
    if (!Number.isFinite(target) || target < 0 || target > MAX_TARGET) return null;
    if (target < BAR_WEIGHT) return { target, perSide: [], loaded: null };
    const totalQuarters = Math.floor(target * 4 + 0.5);
    let remaining = Math.floor((totalQuarters - BAR_WEIGHT * 4) / 2);
    const perSide = [];
    for (const size of PLATE_QUARTERS) {
      const count = Math.floor(remaining / size);
      remaining -= count * size;
      for (let i = 0; i < count; i += 1) perSide.push(size / 4);
    }
    const loaded = BAR_WEIGHT + 2 * perSide.reduce((sum, plate) => sum + plate, 0);
    return { target, perSide, loaded };
  }

  // Must match bar_caption() in gym_tracker/formatting.py.
  function barCaption(load) {
    if (!load) return "Enter a weight to see the plates.";
    if (load.loaded === null) return `Lighter than the ${formatWeight(BAR_WEIGHT)} kg bar.`;
    let text = load.perSide.length
      ? `Each side: ${load.perSide.map(formatWeight).join(" + ")} kg`
      : `Just the ${formatWeight(BAR_WEIGHT)} kg bar`;
    if (Math.abs(load.loaded - load.target) >= 1e-9) text += ` (nearest load ${formatWeight(load.loaded)} kg)`;
    return `${text}.`;
  }

  /* ---------- Dumbbell sizes (mirrors gym_tracker/formatting.py) ---------- */

  const DUMBBELL_MAX = 60; // heads stop growing past this weight
  const DUMBBELL_NEUTRAL = 10; // size shown before a weight is entered
  const round4 = (value) => Math.round(value * 10000) / 10000;
  const isWeight = (value) => Number.isFinite(value) && value > 0;

  function dumbbellScale(weight) {
    const clamped = Math.min(Math.max(isWeight(weight) ? weight : DUMBBELL_NEUTRAL, 1), DUMBBELL_MAX);
    const share = clamped / DUMBBELL_MAX;
    return { x: round4((22 + 68 * share) / 90), y: round4((80 + 100 * Math.sqrt(share)) / 180) };
  }

  // Must match dumbbell_caption() in gym_tracker/formatting.py.
  function dumbbellCaption(weight) {
    return isWeight(weight) ? `A pair of ${formatWeight(weight)} kg dumbbells.` : "Enter a weight to see the dumbbells.";
  }

  /* ---------- The barbell picture ---------- */

  const SVG_NS = "http://www.w3.org/2000/svg";
  const PLATE_SHAPES = {
    25: { width: 30, height: 200, kind: "25" },
    20: { width: 26, height: 200, kind: "20" },
    15: { width: 22, height: 200, kind: "15" },
    10: { width: 18, height: 200, kind: "10" },
    5: { width: 15, height: 136, kind: "5" },
    2.5: { width: 12, height: 104, kind: "2-5" },
    1.25: { width: 10, height: 84, kind: "1-25" },
    0.5: { width: 7, height: 68, kind: "0-5" },
    0.25: { width: 6, height: 58, kind: "fraction" },
  };
  // Positions in the SVG's viewBox, matching the barbell macro in _macros.html.
  const BAR = { centreY: 120, leftInner: 292, rightInner: 708, capacity: 262, gap: 3, clipWidth: 10, clipHeight: 40, slide: 170 };
  const PLATE_STAGGER = 130; // ms between plates sliding on
  const PLATE_TRAVEL = 500; // ms, matches the .plate transition in app.css

  class Barbell {
    constructor(figure) {
      this.figure = figure;
      this.uid = figure.dataset.uid;
      this.svg = figure.querySelector("[data-barbell-svg]");
      this.caption = figure.querySelector("[data-barbell-caption]");
      this.sides = {
        left: figure.querySelector('[data-side="left"]'),
        right: figure.querySelector('[data-side="right"]'),
      };
      this.plates = { left: [], right: [] };
      this.sizes = [];
      this.timers = [];
      this.clips = { left: this.makeClip("left"), right: this.makeClip("right") };
    }

    later(callback, delay) {
      this.timers.push(window.setTimeout(callback, delay));
    }

    makeClip(side) {
      const clip = document.createElementNS(SVG_NS, "rect");
      clip.setAttribute("class", "barbell__clip");
      clip.setAttribute("width", String(BAR.clipWidth));
      clip.setAttribute("height", String(BAR.clipHeight));
      clip.setAttribute("rx", "3");
      clip.setAttribute("y", String(BAR.centreY - BAR.clipHeight / 2));
      this.sides[side].appendChild(clip);
      this.placeClip(clip, side, 0);
      return clip;
    }

    placeClip(clip, side, offset) {
      const x = side === "left" ? BAR.leftInner - offset - BAR.clipWidth : BAR.rightInner + offset;
      clip.setAttribute("x", x.toFixed(2));
    }

    // Where each plate sits, measured out from the collar. Squeezes the stack if it won't fit.
    layout(sizes) {
      const widths = sizes.map((size) => PLATE_SHAPES[size].width);
      const natural = widths.reduce((sum, width) => sum + width + BAR.gap, 0) + BAR.clipWidth;
      const scale = natural > BAR.capacity ? BAR.capacity / natural : 1;
      let offset = 0;
      const slots = sizes.map((size, index) => {
        const slot = { size, offset, width: widths[index] * scale };
        offset += slot.width + BAR.gap * scale;
        return slot;
      });
      return { slots, clipOffset: offset };
    }

    makePlate(slot, side) {
      const shape = PLATE_SHAPES[slot.size];
      const group = document.createElementNS(SVG_NS, "g");
      group.setAttribute("class", "plate");
      const layers = [
        ["rect", `plate__body plate__body--${shape.kind}`, null],
        ["rect", "plate__shade", `url(#${this.uid}-shade)`],
        ["rect", "plate__rim", null],
      ];
      for (const [tag, className, fill] of layers) {
        const rect = document.createElementNS(SVG_NS, tag);
        rect.setAttribute("class", className);
        if (fill) rect.setAttribute("fill", fill);
        rect.setAttribute("rx", "3");
        rect.setAttribute("y", String(BAR.centreY - shape.height / 2));
        rect.setAttribute("height", String(shape.height));
        group.appendChild(rect);
      }
      this.position(group, slot, side);
      return group;
    }

    position(group, slot, side) {
      const x = side === "left" ? BAR.leftInner - slot.offset - slot.width : BAR.rightInner + slot.offset;
      for (const rect of group.children) {
        rect.setAttribute("x", x.toFixed(2));
        rect.setAttribute("width", slot.width.toFixed(2));
      }
    }

    slideOn(node, outward, delay) {
      node.classList.add("is-out");
      node.style.transition = "none";
      node.style.transform = `translateX(${outward * BAR.slide}px)`;
      void node.getBoundingClientRect(); // lock in the starting point
      node.style.transition = "";
      node.style.transitionDelay = `${delay}ms`;
      node.classList.remove("is-out");
      node.style.transform = "translateX(0px)";
    }

    slideOff(node, outward, delay, motion) {
      if (!motion) {
        node.remove();
        return;
      }
      node.classList.add("is-leaving");
      node.style.transitionDelay = `${delay}ms`;
      node.style.transform = `translateX(${outward * BAR.slide}px)`;
      node.style.opacity = "0";
      this.later(() => node.remove(), delay + 400);
    }

    /*
      Show `sizes` (kg per side, heaviest first). Plates that stay the same
      are left alone; outer plates come off first and new ones slide on from
      the end of the sleeve, the way you would load a real bar.
    */
    show(sizes, { animate = true, onLanded = null } = {}) {
      const motion = animate && !reducedMotion();
      this.timers.forEach((timer) => window.clearTimeout(timer));
      this.timers = [];
      for (const side of ["left", "right"]) {
        this.sides[side].querySelectorAll(".plate.is-leaving").forEach((node) => node.remove());
      }

      let keep = 0;
      while (keep < this.sizes.length && keep < sizes.length && this.sizes[keep] === sizes[keep]) keep += 1;
      const removed = this.sizes.length - keep;
      const { slots, clipOffset } = this.layout(sizes);
      const startDelay = motion && removed > 0 ? Math.min(removed, 6) * 60 + 140 : 0;

      for (const side of ["left", "right"]) {
        const outward = side === "left" ? -1 : 1;
        const plates = this.plates[side];
        plates
          .splice(keep)
          .reverse()
          .forEach((node, order) => this.slideOff(node, outward, motion ? order * 60 : 0, motion));
        plates.forEach((node, index) => this.position(node, slots[index], side));
      }

      const added = sizes.length - keep;
      for (let index = keep; index < sizes.length; index += 1) {
        const delay = motion ? startDelay + (index - keep) * PLATE_STAGGER : 0;
        for (const side of ["left", "right"]) {
          const node = this.makePlate(slots[index], side);
          this.plates[side].push(node);
          this.sides[side].appendChild(node);
          if (motion) this.slideOn(node, side === "left" ? -1 : 1, delay);
        }
        if (onLanded) {
          const loaded = BAR_WEIGHT + 2 * sizes.slice(0, index + 1).reduce((sum, plate) => sum + plate, 0);
          this.later(() => onLanded(loaded), motion ? delay + PLATE_TRAVEL * 0.55 : 0);
        }
        if (motion) this.later(() => replay(this.figure, "is-clanking"), delay + PLATE_TRAVEL * 0.55);
      }

      // The spring clip comes off while plates change, then goes back on the outside.
      const settle = motion ? startDelay + Math.max(added - 1, 0) * PLATE_STAGGER + PLATE_TRAVEL : 0;
      for (const side of ["left", "right"]) {
        const clip = this.clips[side];
        if (!motion || (removed === 0 && added === 0)) {
          this.placeClip(clip, side, clipOffset);
          clip.style.opacity = "1";
          continue;
        }
        clip.style.opacity = "0";
        this.later(() => this.placeClip(clip, side, clipOffset), 160);
        this.later(() => {
          clip.style.opacity = "1";
        }, settle);
      }

      this.figure.classList.toggle("has-floor", sizes.some((size) => size >= 10));
      this.sizes = sizes.slice();
      return settle;
    }

    describe(load) {
      if (this.caption) this.caption.textContent = barCaption(load);
      if (this.svg) {
        const label =
          load && load.loaded !== null ? `Barbell loaded with ${formatWeight(load.loaded)} kg` : "Empty barbell";
        this.svg.setAttribute("aria-label", label);
      }
    }
  }

  /* ---------- The dumbbell picture ---------- */

  const BELL_STAGGER = 160; // ms between the two dumbbells landing
  const BELL_DROP = 420; // ms, about when a dumbbell lands (see .dumbbell in app.css)

  class Dumbbells {
    constructor(figure) {
      this.figure = figure;
      this.svg = figure.querySelector("[data-dumbbells-svg]");
      this.caption = figure.querySelector("[data-dumbbells-caption]");
      this.heads = Array.from(figure.querySelectorAll(".dumbbell__head"));
      this.bells = Array.from(figure.querySelectorAll(".dumbbell"));
    }

    // Resize the heads for a weight. The CSS transition animates the change.
    show(weight, { animate = true } = {}) {
      const motion = animate && !reducedMotion();
      const scale = dumbbellScale(weight);
      for (const head of this.heads) {
        if (!motion) head.style.transition = "none";
        head.style.transform = `scale(${scale.x}, ${scale.y})`;
        if (!motion) {
          void head.getBoundingClientRect();
          head.style.transition = "";
        }
      }
      this.figure.classList.toggle("is-empty", !isWeight(weight));
      if (motion) window.setTimeout(() => replay(this.figure, "is-clanking"), 280);
    }

    // Drop the pair onto the floor, one after the other. Returns when they've landed.
    dropIn() {
      if (reducedMotion()) {
        this.figure.classList.add("is-ready");
        return 0;
      }
      this.bells.forEach((bell, index) => {
        bell.style.transitionDelay = `${index * BELL_STAGGER}ms`;
      });
      this.figure.classList.add("is-ready");
      const settle = (this.bells.length - 1) * BELL_STAGGER + BELL_DROP;
      window.setTimeout(() => replay(this.figure, "is-clanking"), settle);
      return settle;
    }

    describe(weight) {
      if (this.caption) this.caption.textContent = dumbbellCaption(weight);
      if (this.svg) {
        const label = isWeight(weight) ? `A pair of ${formatWeight(weight)} kg dumbbells` : "A pair of dumbbells";
        this.svg.setAttribute("aria-label", label);
      }
    }
  }

  function initPictures() {
    const bars = new Map();
    const bells = new Map();
    document.querySelectorAll("[data-dumbbells]").forEach((figure) => {
      const pair = new Dumbbells(figure);
      bells.set(figure, pair);
      const mode = figure.dataset.animate;
      if (mode === "load") {
        if (reducedMotion()) pair.dropIn();
        else whenVisible(figure, () => pair.dropIn());
      }
    });
    document.querySelectorAll("[data-barbell]").forEach((figure) => {
      const bar = new Barbell(figure);
      bars.set(figure, bar);
      const load = loadBar(parseNumber(figure.dataset.weight));
      const sizes = load ? load.perSide : [];
      const mode = figure.dataset.animate;
      if (mode === "load" && !reducedMotion()) {
        whenVisible(figure, () => bar.show(sizes, { animate: true }));
      } else {
        bar.show(sizes, { animate: false });
      }
    });
    return { bars, bells };
  }

  /* ---------- Numbers that count up ---------- */

  function countUp(element, delay) {
    const target = parseFloat(element.dataset.countup);
    const decimals = parseInt(element.dataset.decimals || "0", 10);
    if (!Number.isFinite(target) || target <= 0) return;
    const format = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
    const finalText = element.textContent;
    const duration = 700;
    reserveWidth(element);
    element.textContent = format.format(0);
    let start = null;
    const step = (now) => {
      if (start === null) start = now + delay;
      const progress = Math.min(1, Math.max(0, (now - start) / duration));
      const eased = 1 - Math.pow(1 - progress, 3);
      element.textContent = progress >= 1 ? finalText : format.format(target * eased);
      if (progress < 1) window.requestAnimationFrame(step);
    };
    window.requestAnimationFrame(step);
  }

  function initCounters() {
    const counters = Array.from(document.querySelectorAll("[data-countup]"));
    if (!counters.length || reducedMotion() || document.documentElement.classList.contains("has-arrived")) return;
    whenFontsReady().then(() => counters.forEach((element, index) => countUp(element, 60 + index * 70)));
  }

  /* ---------- Log form ---------- */

  // Steps of 2.5 kg above `small` (on a 2.5 kg grid) and 1 kg below it. An empty box starts at `small`.
  function stepWeight(current, up, min, max, small = BAR_WEIGHT) {
    let next;
    if (!Number.isFinite(current)) {
      next = up ? small : NaN;
    } else if (up) {
      next = current >= small ? Math.floor(current / 2.5 + 1e-9) * 2.5 + 2.5 : Math.floor(current + 1e-9) + 1;
    } else {
      next = current > small ? Math.ceil(current / 2.5 - 1e-9) * 2.5 - 2.5 : Math.ceil(current - 1e-9) - 1;
    }
    next = Math.round(next * 100) / 100;
    return Number.isFinite(next) && next >= min && next <= max ? next : null;
  }

  function stepCount(current, up, min, max) {
    const next = Number.isFinite(current) ? Math.round(current) + (up ? 1 : -1) : up ? min : NaN;
    return Number.isFinite(next) && next >= min && next <= max ? next : null;
  }

  // A first guess at the equipment from a new exercise's name. You can always change it.
  const EQUIPMENT_GUESSES = [
    ["other", /\b(machine|cable|pulldown|pull-down|leg press|smith|kettlebell|push-?ups?|pull-?ups?|chin-?ups?|dips?|bodyweight|band)\b/i],
    ["dumbbell", /\b(dumbbells?|db|goblet)\b/i],
    ["barbell", /\b(barbell|bb)\b/i],
  ];

  function guessEquipment(name) {
    for (const [equipment, pattern] of EQUIPMENT_GUESSES) {
      if (pattern.test(name)) return equipment;
    }
    return null;
  }

  function initLogForm(pictures) {
    const form = document.querySelector("[data-log-form]");
    if (!form) return;

    const fields = {
      exercise: form.querySelector("#exercise"),
      weight: form.querySelector("#weight"),
      reps: form.querySelector("#reps"),
      sets: form.querySelector("#sets"),
    };
    if (Object.values(fields).some((field) => !field)) return;

    const known = readJson("known-exercises", []);
    const byKey = new Map(known.map((item) => [item.key, item]));
    // What an exercise in the library is done with, whichever of its names you type. There are a lot, so
    // they're unpacked when needed. Same rule for names as name_key() in gym_tracker/exercise_library.py.
    let libraryEquipment = null;
    const libraryKind = (name) => {
      if (!libraryEquipment) {
        libraryEquipment = new Map();
        Object.entries(readJson("library-equipment", {})).forEach(([kind, names]) => {
          names.split("|").forEach((name) => libraryEquipment.set(name, kind));
        });
      }
      return libraryEquipment.get((name.toLowerCase().match(/[a-z0-9]+/g) || []).join(" "));
    };
    const barFigure = form.querySelector("[data-barbell]");
    const bar = barFigure ? pictures.bars.get(barFigure) : null;
    const bellsFigure = form.querySelector("[data-dumbbells]");
    const pair = bellsFigure ? pictures.bells.get(bellsFigure) : null;
    const panels = Array.from(form.querySelectorAll("[data-picture]"));
    const radios = Array.from(form.querySelectorAll('input[name="equipment"]'));
    const touched = form.querySelector("[data-equipment-touched]");
    const weightLabel = form.querySelector('label[for="weight"] [data-label-text]');
    const weightHint = form.querySelector("#weight-hint[data-hint]");
    const hints = readJson("weight-hints", {});
    const estimateLine = form.querySelector("[data-estimate]");
    const recordPreview = form.querySelector("[data-record-preview]");
    const submitLabel = form.querySelector("[data-submit-label]");
    const picks = Array.from(form.querySelectorAll("[data-pick]"));
    const emptyEstimate = estimateLine ? estimateLine.textContent : "";

    // Same rule as name_key() in gym_tracker/forms.py.
    const keyOf = (name) => name.trim().split(/\s+/).join(" ").toLowerCase();
    const limit = (input, fallback) => {
      const value = Number(input.max);
      return Number.isFinite(value) && value > 0 ? value : fallback;
    };

    const readWeight = () => {
      const value = parseNumber(fields.weight.value);
      return value > 0 && value <= limit(fields.weight, 1000) ? value : NaN;
    };
    const readReps = () => {
      const value = Number(fields.reps.value);
      return Number.isInteger(value) && value >= 1 && value <= limit(fields.reps, 100) ? value : NaN;
    };
    const equipment = () => {
      const checked = radios.find((radio) => radio.checked);
      return checked ? checked.value : "barbell";
    };

    function setEquipment(value) {
      const radio = radios.find((item) => item.value === value);
      if (radio) radio.checked = true;
    }

    // Show the picture for the chosen equipment and word the weight box to match.
    function applyEquipment() {
      const kind = equipment();
      panels.forEach((panel) => {
        panel.hidden = panel.dataset.picture !== kind;
      });
      if (weightLabel) weightLabel.textContent = kind === "dumbbell" ? "Weight per dumbbell" : "Weight";
      if (weightHint && hints[kind]) weightHint.textContent = hints[kind];
    }

    // Both pictures follow the weight, so switching equipment shows the right one at once.
    let shownPlates = null;
    let shownBells = null;
    function updatePictures(animate) {
      const kind = equipment();
      const weight = readWeight();
      if (bar) {
        const load = Number.isFinite(weight) ? loadBar(weight) : null;
        const sizes = load ? load.perSide : [];
        const key = sizes.join(",");
        if (key !== shownPlates) {
          bar.show(sizes, { animate: animate && kind === "barbell" });
          shownPlates = key;
        }
        bar.describe(load);
      }
      if (pair) {
        const key = Number.isFinite(weight) ? String(weight) : "empty";
        if (key !== shownBells) {
          pair.show(weight, { animate: animate && kind === "dumbbell" && shownBells !== null });
          shownBells = key;
        }
        pair.describe(weight);
      }
    }

    function updateEstimate() {
      if (!estimateLine) return;
      const weight = readWeight();
      const reps = readReps();
      const match = byKey.get(keyOf(fields.exercise.value));
      let isRecord = false;
      if (Number.isFinite(weight) && Number.isFinite(reps)) {
        const estimate = estimatedMax(weight, reps);
        const strong = document.createElement("strong");
        strong.textContent = `${formatEstimate(estimate)} kg`;
        estimateLine.replaceChildren("Estimated max ", strong);
        estimateLine.append(match ? `. Your best so far is ${formatEstimate(match.best)} kg.` : ".");
        isRecord = Boolean(match) && !form.elements.warmup?.checked && estimate > match.best + 1e-9;
      } else {
        estimateLine.textContent = emptyEstimate;
      }
      if (recordPreview && recordPreview.hidden === isRecord) recordPreview.hidden = !isRecord;
    }

    function updateSubmit() {
      if (!submitLabel) return;
      const count = Number(fields.sets.value);
      const dropping = form.querySelector("[data-drops][open]");
      const kind = form.querySelector("[data-partner][open]") ? "superset" : form.elements.warmup?.checked ? "warm-up set" : "set";
      submitLabel.textContent =
        (Number.isInteger(count) && count > 1 ? `Log ${count} ${kind}s` : `Log ${kind}`) + (dropping ? " and drop" : "");
    }

    function markPick() {
      const key = keyOf(fields.exercise.value);
      picks.forEach((pick) => pick.classList.toggle("is-active", key !== "" && keyOf(pick.dataset.name) === key));
    }

    // Last time and your best, for a lift you've done before.
    const facts = form.querySelector("[data-lift-facts]");
    function updateFacts() {
      if (!facts) return;
      const match = byKey.get(keyOf(fields.exercise.value));
      if (match) {
        facts.querySelector("[data-fact-when]").textContent = match.when ? ` · ${match.when}` : "";
        facts.querySelector("[data-fact-last]").textContent = `${formatWeight(match.weight)} kg × ${match.reps}`;
        facts.querySelector("[data-fact-best]").textContent = `${formatWeight(match.bestWeight)} kg × ${match.bestReps}`;
      }
      if (facts.hidden === Boolean(match)) facts.hidden = !match;
    }

    function refresh(animate) {
      updatePictures(animate);
      updateEstimate();
      updateSubmit();
    }

    // A known exercise shows the equipment it uses. A new one gets a guess from its
    // name, unless you've already picked the equipment yourself.
    let lastKey = keyOf(fields.exercise.value);
    function nameChanged() {
      const key = keyOf(fields.exercise.value);
      if (key === lastKey) return;
      lastKey = key;
      const match = byKey.get(key);
      if (match) {
        setEquipment(match.equipment);
        if (touched) touched.value = "0";
      } else if (!touched || touched.value !== "1") {
        const guess = libraryKind(fields.exercise.value) || guessEquipment(fields.exercise.value);
        if (guess) setEquipment(guess);
      }
      applyEquipment();
      updatePictures(true);
    }

    radios.forEach((radio) => {
      radio.addEventListener("change", () => {
        if (touched) touched.value = "1";
        applyEquipment();
        updatePictures(true);
      });
    });

    form.querySelector("[data-drops]")?.addEventListener("toggle", updateSubmit);
    form.elements.warmup?.addEventListener("change", () => refresh(false));
    const partner = form.querySelector("[data-partner]");
    partner?.addEventListener("toggle", () => {
      // Closed means it isn't a superset after all, so nothing left in there gets logged
      if (!partner.open) partner.querySelectorAll("input").forEach((input) => { input.value = ""; });
      updateSubmit();
    });

    form.querySelectorAll("[data-stepper]").forEach((stepper) => {
      const input = stepper.querySelector("input");
      stepper.querySelectorAll("[data-step]").forEach((button) => {
        button.addEventListener("click", () => {
          const up = button.dataset.step === "up";
          const current = parseNumber(input.value);
          const min = Number(input.min) || 0;
          const max = limit(input, Infinity);
          const small = equipment() === "dumbbell" ? 10 : BAR_WEIGHT;
          const next =
            input === fields.weight ? stepWeight(current, up, min, max, small) : stepCount(current, up, min, max);
          if (next === null) {
            replay(stepper, "is-blocked");
            return;
          }
          input.value = String(next);
          replay(input, "is-bumped");
          refresh(true);
        });
      });
    });

    let typingTimer = null;
    fields.weight.addEventListener("input", () => {
      updateEstimate();
      window.clearTimeout(typingTimer);
      typingTimer = window.setTimeout(() => updatePictures(true), 180);
    });
    fields.reps.addEventListener("input", updateEstimate);
    fields.sets.addEventListener("input", updateSubmit);
    fields.exercise.addEventListener("input", () => {
      markPick();
      nameChanged();
      updateFacts();
      updateEstimate();
    });
    fields.exercise.addEventListener("change", () => {
      nameChanged();
      // Picking a known exercise fills in what you lifted last time, if the boxes are empty.
      const match = byKey.get(keyOf(fields.exercise.value));
      if (match && fields.weight.value === "" && fields.reps.value === "") {
        fields.weight.value = String(match.weight);
        fields.reps.value = String(match.reps);
        replay(fields.weight, "is-bumped");
        replay(fields.reps, "is-bumped");
        refresh(true);
      }
    });

    picks.forEach((pick) => {
      pick.addEventListener("click", (event) => {
        event.preventDefault();
        fields.exercise.value = pick.dataset.name;
        fields.weight.value = pick.dataset.weight;
        fields.reps.value = pick.dataset.reps;
        markPick();
        nameChanged();
        updateFacts();
        replay(fields.weight, "is-bumped");
        replay(fields.reps, "is-bumped");
        refresh(true);
      });
    });

    applyEquipment();
    markPick();
    updateFacts();
    refresh(false);
  }

  // Like pressing the form's own button, so the rest of the page hears about it. Older browsers can't.
  function submitForm(form) {
    if (form.requestSubmit) form.requestSubmit();
    else form.submit();
  }

  /* ---------- Delete confirmation ---------- */

  function initConfirm() {
    const dialog = document.querySelector("[data-confirm-dialog]");
    if (!dialog || typeof dialog.showModal !== "function") return; // forms then submit straight away
    const body = dialog.querySelector("#confirm-body");
    const title = dialog.querySelector("[data-dialog-title]");
    const action = dialog.querySelector("[data-dialog-action]");
    // The dialog is worded for deleting a set unless the form says otherwise.
    const wording = { title: title ? title.textContent : "", action: action ? action.textContent : "" };
    let pending = null;
    let confirmed = null;

    document.addEventListener("submit", (event) => {
      const form = event.target;
      if (!(form instanceof HTMLFormElement) || !form.dataset.confirm || form === confirmed) return;
      event.preventDefault();
      pending = form;
      body.textContent = form.dataset.confirm;
      if (title) title.textContent = form.dataset.confirmTitle || wording.title;
      if (action) action.textContent = form.dataset.confirmButton || wording.action;
      dialog.returnValue = "";
      dialog.showModal();
    });

    dialog.addEventListener("close", () => {
      const form = pending;
      pending = null;
      if (!form || dialog.returnValue !== "confirm") return;
      confirmed = form;
      submitForm(form);
      confirmed = null;
    });

    // A click on the dimmed backdrop cancels.
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close("cancel");
    });
  }

  /* ---------- Account menu ---------- */

  // A <details> menu works without JavaScript. This closes it the way people
  // expect: clicking elsewhere, pressing Escape, or tabbing out of it.
  function initAccountMenu() {
    const menu = document.querySelector("[data-account-menu]");
    if (!menu) return;
    const summary = menu.querySelector("summary");
    const close = (returnFocus) => {
      if (!menu.open) return;
      menu.open = false;
      if (returnFocus && summary) summary.focus();
    };
    document.addEventListener("click", (event) => {
      if (!menu.contains(event.target)) close(false);
    });
    menu.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && menu.open) {
        event.preventDefault();
        close(true);
      }
    });
    menu.addEventListener("focusout", (event) => {
      if (event.relatedTarget && !menu.contains(event.relatedTarget)) close(false);
    });
  }

  /* ---------- Passwords ---------- */

  function initPasswordReveal() {
    const buttons = Array.from(document.querySelectorAll("[data-reveal]"));
    buttons.forEach((button) => {
      const input = document.getElementById(button.dataset.reveal);
      if (!input) return;
      button.hidden = false;
      button.addEventListener("click", () => {
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        button.setAttribute("aria-pressed", String(show));
      });
      // Hide it again before sending, so the browser never stores it as ordinary text.
      if (input.form) {
        input.form.addEventListener("submit", () => {
          input.type = "password";
          button.setAttribute("aria-pressed", "false");
        });
      }
    });
  }

  /* ---------- Toasts ---------- */

  function dismiss(toast) {
    if (!toast.isConnected || toast.classList.contains("is-leaving")) return;
    toast.classList.add("is-leaving");
    const remove = () => toast.remove();
    toast.addEventListener("animationend", remove, { once: true });
    window.setTimeout(remove, 600);
  }

  function setupToast(toast, index) {
    const close = toast.querySelector("[data-toast-close]");
    if (close) close.addEventListener("click", () => dismiss(toast));
    if (toast.dataset.toast === "error") return; // errors stay until you close them

    const life = (toast.dataset.toast === "record" || toast.dataset.toast === "badge" ? 7000 : 5000) + index * 400;
    let timer = window.setTimeout(() => dismiss(toast), life);
    const pause = () => window.clearTimeout(timer);
    const resume = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => dismiss(toast), 2500);
    };
    toast.addEventListener("mouseenter", pause);
    toast.addEventListener("focusin", pause);
    toast.addEventListener("mouseleave", resume);
    toast.addEventListener("focusout", resume);
  }

  // A message from another script, like a record the site has just told outbox.js about.
  const PICTURES = { record: "trophy", error: "circle-alert", badge: "award", friend: "users", streak: "flame" };
  window.sayToast = (kind, words) => {
    const region = document.querySelector("[data-toasts]");
    const drawn = document.querySelector("use[href*='#i-']");
    if (!region) return;
    if (kind === "error") region.querySelectorAll('[data-toast="error"]').forEach((old) => old.remove()); // one's enough
    const toast = document.createElement("div");
    toast.className = `toast toast--${kind}`;
    toast.dataset.toast = kind;
    const icon = (name, look) => {
      const made = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      made.setAttribute("class", `icon ${look}`);
      made.setAttribute("aria-hidden", "true");
      const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
      if (drawn) use.setAttribute("href", drawn.getAttribute("href").replace(/#.*/, `#i-${name}`));
      made.append(use);
      return made;
    };
    const text = document.createElement("p");
    text.className = "toast__message";
    text.textContent = words;
    const close = document.createElement("button");
    close.className = "toast__close";
    close.type = "button";
    close.dataset.toastClose = "";
    close.setAttribute("aria-label", "Dismiss message");
    close.append(icon("x", ""));
    toast.append(icon(PICTURES[kind] || "check", "toast__icon"), text, close);
    region.append(toast);
    setupToast(toast, region.children.length - 1);
    if (["record", "badge", "friend"].includes(kind)) celebrate();
  };

  function initToasts() {
    const region = document.querySelector("[data-toasts]");
    if (!region) return;
    const toasts = Array.from(region.querySelectorAll("[data-toast]"));
    if (toasts.length === 0) return;
    cheer(toasts);
    // Adding them again after the page loads makes screen readers announce them.
    toasts.forEach((toast) => toast.remove());
    window.requestAnimationFrame(() => {
      toasts.forEach((toast, index) => {
        region.appendChild(toast);
        setupToast(toast, index);
      });
    });
    if (toasts.some((toast) => ["record", "badge", "friend"].includes(toast.dataset.toast))) {
      window.setTimeout(() => celebrate(), 300);
    }
  }

  /* ---------- Record celebration: plate-coloured confetti ---------- */

  // From both sides of the screen, or bursting out of one spot.
  function celebrate(from) {
    if (reducedMotion()) return;
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d");
    if (!context) return;
    canvas.className = "confetti";
    canvas.setAttribute("aria-hidden", "true");
    document.body.appendChild(canvas);

    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    let width = 0;
    let height = 0;
    const resize = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const style = window.getComputedStyle(document.documentElement);
    const colours = ["--plate-25", "--plate-20", "--plate-15", "--plate-10", "--plate-5"].map(
      (name) => style.getPropertyValue(name).trim() || "#ffffff"
    );
    const pieces = Array.from({ length: 160 }, (_, index) => {
      const fromLeft = index % 2 === 0;
      const angle = ((fromLeft ? -62 : -118) + (Math.random() - 0.5) * 34) * (Math.PI / 180);
      const speed = 900 + Math.random() * 700; // pixels per second
      const round = Math.random() * Math.PI * 2;
      const burst = 250 + Math.random() * 850;
      return {
        x: from ? from.x : fromLeft ? -8 : width + 8,
        y: from ? from.y : height * (0.72 + Math.random() * 0.12),
        vx: from ? Math.cos(round) * burst : Math.cos(angle) * speed,
        vy: from ? Math.sin(round) * burst - 450 : Math.sin(angle) * speed,
        size: 7 + Math.random() * 7,
        colour: colours[index % colours.length],
        disc: Math.random() < 0.35,
        angle: Math.random() * Math.PI,
        spin: (Math.random() - 0.5) * 12,
        flip: Math.random() * Math.PI * 2,
        delay: from ? 0 : Math.random() * 0.25,
      };
    });

    const GRAVITY = 1500; // pixels per second squared
    const LIFE = 3.6; // seconds
    const begin = window.performance.now();
    let last = begin;

    const frame = (now) => {
      const dt = Math.min(0.034, Math.max(0, (now - last) / 1000));
      last = now;
      const elapsed = (now - begin) / 1000;
      context.clearRect(0, 0, width, height);
      context.globalAlpha = Math.min(1, Math.max(0, (LIFE - elapsed) / 0.8));
      for (const piece of pieces) {
        if (elapsed < piece.delay) continue;
        piece.vy += GRAVITY * dt;
        piece.vx *= Math.pow(0.35, dt);
        piece.vy *= Math.pow(0.55, dt);
        piece.x += piece.vx * dt;
        piece.y += piece.vy * dt;
        piece.angle += piece.spin * dt;
        piece.flip += dt * 6;
        if (piece.y > height + 40) continue;
        context.save();
        context.translate(piece.x, piece.y);
        context.rotate(piece.angle);
        context.fillStyle = piece.colour;
        if (piece.disc) {
          // A tiny plate, centre hole and all.
          const outer = piece.size * 0.42;
          const inner = piece.size * 0.14;
          context.beginPath();
          context.arc(0, 0, outer, 0, Math.PI * 2);
          context.moveTo(inner, 0);
          context.arc(0, 0, inner, 0, Math.PI * 2, true);
          context.fill();
        } else {
          context.scale(1, Math.cos(piece.flip));
          context.fillRect(-piece.size / 2, -piece.size * 0.22, piece.size, piece.size * 0.44);
        }
        context.restore();
      }
      if (elapsed < LIFE) {
        window.requestAnimationFrame(frame);
      } else {
        window.removeEventListener("resize", resize);
        canvas.remove();
      }
    };
    window.requestAnimationFrame(frame);
  }

  /* ---------- Exercise pictures ---------- */

  // An exercise's pictures: one big picture that moves between the start and
  // finish positions by itself. Pause it, pick a position, or tap the picture
  // to switch. The matching step lights up below.
  function initViewer() {
    const viewer = document.querySelector("[data-viewer]");
    if (!viewer) return;
    const frames = Array.from(viewer.querySelectorAll("[data-viewer-frame]"));
    const controls = viewer.querySelector("[data-viewer-controls]");
    if (frames.length < 2 || !controls) return;
    const playButton = controls.querySelector("[data-viewer-play]");
    const stepButtons = Array.from(controls.querySelectorAll("[data-viewer-show]"));
    const steps = Array.from(document.querySelectorAll("[data-viewer-steps] [data-step]"));
    const stage = viewer.querySelector(".viewer__stage");
    let current = 0;
    let playing = !reducedMotion();
    let timer = null;

    function show(index) {
      current = index;
      frames.forEach((frame, i) => frame.classList.toggle("is-active", i === index));
      stepButtons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
      steps.forEach((step, i) => step.classList.toggle("is-active", i === index));
    }

    function schedule() {
      window.clearTimeout(timer);
      if (!playing || document.hidden) return;
      timer = window.setTimeout(() => {
        show((current + 1) % frames.length);
        schedule();
      }, current === 0 ? 1500 : 1200);
    }

    function setPlaying(value) {
      playing = value;
      playButton.setAttribute("aria-pressed", String(value));
      schedule();
    }

    viewer.classList.add("is-live");
    controls.hidden = false;
    playButton.addEventListener("click", () => setPlaying(!playing));
    stepButtons.forEach((button, i) => {
      button.addEventListener("click", () => {
        setPlaying(false);
        show(i);
      });
    });
    stage.addEventListener("click", () => {
      setPlaying(false);
      show((current + 1) % frames.length);
    });
    document.addEventListener("visibilitychange", schedule);
    show(0);
    setPlaying(playing);
  }

  // ---------- The app: offline caching and installing ----------

  function initServiceWorker() {
    if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
    const register = () => navigator.serviceWorker.register("/sw.js").catch(() => {});
    if (document.readyState === "complete") register();
    else window.addEventListener("load", register, { once: true });
  }

  const standalone = () => ["standalone", "fullscreen", "minimal-ui"].some((mode) => window.matchMedia(`(display-mode: ${mode})`).matches) || navigator.standalone === true;

  // Android and computers offer to install it, and will wait until we ask.
  let offer = window.installOffer || null; // kept when one page turns into the next
  const offered = [];
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    offer = event;
    window.installOffer = event;
    offered.forEach((tell) => tell());
  });
  async function install() {
    if (!offer) return false;
    offer.prompt();
    const { outcome } = await offer.userChoice;
    offer = null;
    window.installOffer = null;
    return outcome === "accepted";
  }

  // On a phone's browser, ask people to use it as an app. It comes back a few hours after "Not now", and
  // never shows in the app itself.
  function initAppAsk() {
    const ask = document.querySelector("[data-app-ask]");
    if (!ask || typeof ask.showModal !== "function" || standalone()) return;
    if (!window.matchMedia("(max-width: 760px) and (pointer: coarse)").matches) return;
    const KEY = "spot-me-bro-app-ask";
    const AGAIN = 6 * 60 * 60 * 1000;
    try {
      if (Date.now() - Number(localStorage.getItem(KEY) || 0) < AGAIN) return;
    } catch (error) {
      return; // it would show on every page
    }
    const button = ask.querySelector("[data-app-ask-install]");
    const how = ask.querySelector("[data-app-ask-how]");
    const ready = () => {
      button.hidden = !offer;
      how.hidden = Boolean(offer);
    };
    offered.push(ready);
    ready();
    ask.querySelector("[data-app-ask-inside]").hidden = !/Instagram|FBAN|FBAV|TikTok|musical_ly|Snapchat|Line\//i.test(navigator.userAgent);
    button.addEventListener("click", async () => {
      if (await install()) ask.close();
    });
    const seen = () => {
      try {
        localStorage.setItem(KEY, String(Date.now()));
      } catch (error) {
        // Nothing to do.
      }
    };
    ask.addEventListener("close", seen);
    how.addEventListener("click", seen);
    const show = () => {
      const busy = document.querySelector("dialog[open], .slam, .countdown, .swipe-page, .has-drop");
      if (busy) window.setTimeout(show, 1200); // after the tour, or a new record
      else ask.showModal();
    };
    window.setTimeout(show, 900);
  }

  function initInstall() {
    const box = document.querySelector("[data-install]");
    if (!box) return;
    const status = box.querySelector("[data-install-status]");
    const button = box.querySelector("[data-install-button]");
    const installed = () => {
      button.hidden = true;
      status.textContent = "Installed. It's on your home screen now.";
      const icon = box.querySelector(".get-app__icon").getBoundingClientRect();
      celebrate({ x: icon.left + icon.width / 2, y: icon.top + icon.height / 2 });
    };
    if (standalone()) {
      status.textContent = "You're using the app right now.";
      return;
    }
    const ua = navigator.userAgent;
    const ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const platform = ios ? "ios" : /Android/.test(ua) ? "android" : "desktop";
    const yours = box.querySelector(`[data-platform="${platform}"]`);
    if (yours) {
      yours.classList.add("is-yours");
      yours.parentElement.prepend(yours);
    }
    const ready = () => { button.hidden = !offer; };
    offered.push(ready);
    ready();
    button.addEventListener("click", async () => {
      if (await install()) installed();
      else button.hidden = true;
    });
    window.addEventListener("appinstalled", () => {
      if (!button.hidden || !/^Installed/.test(status.textContent)) installed();
    });
  }

  // 3, 2, 1, Go on the way into a workout. A tap skips it.
  function initStart() {
    const link = document.querySelector("a[data-start]");
    if (!link || reducedMotion()) return;
    let screen = null;
    const clear = () => {
      if (screen) screen.remove();
      screen = null;
    };
    window.addEventListener("pageshow", clear); // coming back shouldn't find it still there
    link.addEventListener("click", (event) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.button) return;
      event.preventDefault();
      event.stopPropagation();
      if (screen) return;
      const box = link.getBoundingClientRect();
      screen = document.createElement("div");
      screen.className = "countdown";
      screen.setAttribute("role", "status");
      screen.style.setProperty("--x", `${box.left + box.width / 2}px`);
      screen.style.setProperty("--y", `${box.top + box.height / 2}px`);
      document.body.append(screen);
      let left = false;
      const go = () => {
        if (left) return;
        left = true;
        window.location.href = link.href;
      };
      screen.addEventListener("click", go);
      ["3", "2", "1", "Go"].forEach((word, at) => window.setTimeout(() => {
        if (left || !screen) return;
        const number = document.createElement("strong");
        number.textContent = word;
        screen.replaceChildren(number);
        if (navigator.vibrate) navigator.vibrate(word === "Go" ? 60 : 15);
      }, 200 + at * 520));
      window.setTimeout(go, 200 + 3 * 520 + 260);
    }, true);
  }

  // Bars race the first time you see them.
  function initRaces() {
    const races = document.querySelectorAll(".duel, .h2h-score");
    if (!races.length || reducedMotion() || !("IntersectionObserver" in window)) return;
    const watch = new IntersectionObserver((seen) => seen.forEach(({ isIntersecting, target }) => {
      if (!isIntersecting) return;
      target.classList.replace("is-waiting", "is-racing");
      watch.unobserve(target);
    }), { threshold: 0.35 });
    races.forEach((race) => {
      race.classList.add("is-waiting");
      watch.observe(race);
    });
  }

  // iPhones never say when the app's been added, so the first time it's opened gets the party popper.
  function initFirstOpen() {
    const KEY = "spot-me-bro-opened";
    if (!standalone() || !document.querySelector(".tabbar")) return;
    try {
      if (localStorage.getItem(KEY)) return;
      localStorage.setItem(KEY, "1");
    } catch (error) {
      return;
    }
    window.setTimeout(() => celebrate({ x: window.innerWidth / 2, y: window.innerHeight * 0.4 }), 600);
  }

  // A new record fills the screen for a moment. The message at the top says it too, for screen readers.
  function cheer(toasts) {
    const cards = [toasts.find((toast) => toast.dataset.toast === "record"), toasts.find((toast) => toast.dataset.toast === "badge")]
      .map((toast) => toast && (toast.dataset.toast === "record" ? slam(toast) : unlock(toast)))
      .filter(Boolean);
    const next = () => {
      const card = cards.shift();
      if (!card) return;
      let closing = false;
      const close = () => {
        if (closing) return;
        closing = true;
        card.classList.add("is-leaving");
        window.setTimeout(() => {
          card.remove();
          next();
        }, 200);
      };
      card.addEventListener("click", close);
      document.body.append(card);
      window.setTimeout(close, 2200);
      if (navigator.vibrate) navigator.vibrate([30, 60, 90]);
    };
    next();
  }

  // A new badge spins in and catches the light.
  function unlock(toast) {
    const medal = toast.querySelector(".medal");
    if (!medal) return null;
    const card = document.createElement("div");
    card.className = "slam slam--badge";
    card.setAttribute("aria-hidden", "true");
    const face = document.createElement("div");
    face.className = "slam__medal";
    face.append(medal.cloneNode(true));
    const words = document.createElement("p");
    words.className = "slam__name";
    words.textContent = toast.querySelector(".toast__message").textContent;
    card.append(face, words);
    return card;
  }

  function slam(toast) {
    const said = /^New record on (.+?): estimated max ([\d.,]+) kg/.exec(toast.textContent.trim());
    if (!said) return null;
    const card = document.createElement("div");
    card.className = "slam";
    card.setAttribute("aria-hidden", "true");
    [["slam__title", "New record"], ["slam__number", said[2]], ["slam__name", said[1]], ["slam__note", "kg estimated max"]].forEach(([name, text]) => {
      const line = document.createElement("p");
      line.className = name;
      line.textContent = text;
      card.append(line);
    });
    return card;
  }

  // ---------- Food log ----------

  function initMealAuto() {
    const select = document.querySelector("[data-meal-auto]");
    if (!select) return;
    const now = new Date();
    const hour = now.getHours() + now.getMinutes() / 60;
    select.value = hour < 10.5 ? "breakfast" : hour < 14.5 ? "lunch" : hour < 17 ? "snacks" : hour < 21.5 ? "dinner" : "snacks";
  }

  function initFoodAdd() {
    const form = document.querySelector("[data-food-add]");
    if (!form) return;
    const per100 = readJson("food-per100", {});
    const portion = form.querySelector("[data-portion]");
    const countField = form.querySelector("[data-count-field]");
    const count = form.querySelector("#count");
    const gramsField = form.querySelector("[data-grams-field]");
    const grams = form.querySelector("#grams");
    const table = document.querySelector("[data-nutrients]");
    let lastGrams = 0;

    const format = (value, decimals) => {
      if (value == null) return "\u2013";
      const places = value && Math.abs(value) < 1 && decimals === 0 ? 1 : decimals;
      return value.toLocaleString("en-AU", { minimumFractionDigits: places, maximumFractionDigits: places });
    };
    const amount = (key) => (per100[key] == null ? null : (per100[key] * lastGrams) / 100);
    const setText = (selector, text) => {
      const element = form.querySelector(selector);
      if (element) element.textContent = text;
    };

    function currentGrams() {
      if (portion.value === "grams") return Math.min(Math.max(parseNumber(grams.value) || 0, 0), 5000);
      const option = portion.selectedOptions[0];
      return (Number(option.dataset.grams) || 0) * (parseNumber(count.value) || 0);
    }

    function update() {
      const custom = portion.value === "grams";
      gramsField.hidden = !custom;
      countField.hidden = custom;
      grams.required = custom;
      lastGrams = currentGrams();
      setText("[data-total-kcal]", format(amount("kcal"), 0));
      setText("[data-total-grams]", format(lastGrams, lastGrams % 1 ? 1 : 0));
      ["protein", "carbs", "fat"].forEach((key) => setText(`[data-total="${key}"]`, format(amount(key), 1)));
      if (!table) return;
      table.querySelectorAll("[data-nutrient]").forEach((row) => {
        const value = amount(row.dataset.nutrient);
        row.querySelector("[data-amount]").textContent = format(value, Number(row.dataset.decimals));
        row.classList.toggle("is-missing", value == null);
        const daily = Number(row.dataset.dv);
        if (!daily) return;
        const share = value == null ? null : (value / daily) * 100;
        row.querySelector("[data-bar]").style.width = `${Math.min(share || 0, 100).toFixed(1)}%`;
        row.querySelector("[data-pct]").textContent = share == null ? "\u2013" : `${Math.round(share)}%`;
      });
    }

    portion.addEventListener("change", () => {
      if (portion.value === "grams") grams.value = String(Math.round(lastGrams) || 100);
      update();
    });
    count.addEventListener("input", update);
    grams.addEventListener("input", update);
    countField.querySelectorAll("[data-step]").forEach((button) => {
      button.addEventListener("click", () => {
        const up = button.dataset.step === "up";
        const current = parseNumber(count.value) || 1;
        const step = current < 1 || (current === 1 && !up) ? 0.25 : 0.5;
        const next = Math.min(50, Math.max(0.25, Math.round((current + (up ? step : -step)) * 4) / 4));
        count.value = String(next);
        replay(count, "is-bumped");
        update();
      });
    });
    update();
  }

  // On a phone, the tab bar hides while you type so it doesn't sit on top of the box.
  function initTabBar() {
    const bar = document.querySelector(".tabbar");
    if (!bar) return;
    const typing = (target) =>
      target instanceof HTMLElement &&
      (target.matches("textarea, select, [contenteditable]") ||
        (target.matches("input") && !target.matches('[type="checkbox"], [type="radio"], [type="button"], [type="submit"], [type="file"]')));
    document.addEventListener("focusin", (event) => {
      if (typing(event.target)) document.body.classList.add("is-typing");
    });
    document.addEventListener("focusout", (event) => {
      if (typing(event.target) && !typing(event.relatedTarget)) document.body.classList.remove("is-typing");
    });
  }

  // Drop sets: "Another drop" shows the next row, and closing the box empties it so nothing hidden is saved.
  function initDrops() {
    document.querySelectorAll("[data-drops]").forEach((box) => {
      const rows = [...box.querySelectorAll("[data-drop-row]")];
      const more = box.querySelector("[data-drop-more]");
      const update = () => {
        more.hidden = rows.every((row) => !row.hidden);
      };
      more.addEventListener("click", () => {
        const next = rows.find((row) => row.hidden);
        if (!next) return;
        next.hidden = false;
        if (!next.querySelector("input").value) next.querySelector("input").focus();
        update();
      });
      box.addEventListener("toggle", () => {
        if (box.open) {
          if (!rows[0].querySelector("input").value) rows[0].querySelector("input").focus();
          return;
        }
        rows.forEach((row, at) => {
          row.hidden = at > 0;
          row.querySelectorAll("input").forEach((input) => (input.value = ""));
        });
        update();
      });
      update();
    });
  }

  // A link to one part of the settings opens it.
  function initFolds() {
    const open = () => {
      const part = window.location.hash && document.getElementById(window.location.hash.slice(1));
      const fold = part && part.closest("details");
      if (fold) fold.open = true;
    };
    open();
    window.addEventListener("hashchange", open);
  }

  function init() {
    initFolds();
    initDrops();
    initTabBar();
    const pictures = initPictures();
    initCounters();
    initLogForm(pictures);
    initPasswordReveal();
    initAccountMenu();
    initConfirm();
    initToasts();
    initViewer();
    initServiceWorker();
    initInstall();
    initFirstOpen();
    initAppAsk();
    initStart();
    initRaces();
    initMealAuto();
    initFoodAdd();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  // Handy for trying the maths in the browser console.
  window.GymTracker = Object.freeze({
    loadBar,
    barCaption,
    dumbbellScale,
    dumbbellCaption,
    guessEquipment,
    estimatedMax,
    celebrate,
  });
})();
