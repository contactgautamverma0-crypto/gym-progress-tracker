/*
  Workout photo: puts a workout's stats on your photo, like Strava.

  Everything happens here in the browser: the photo is drawn on a canvas with the
  stats on top, and saving or sharing hands the finished picture to your phone.
  Nothing is uploaded.
*/
(() => {
  "use strict";

  const root = document.querySelector("[data-photo-maker]");
  if (!root) return;

  const data = JSON.parse(document.getElementById("photo-data").textContent);
  const canvas = root.querySelector("[data-photo-canvas]");
  const ctx = canvas.getContext("2d");
  const errorBox = root.querySelector("[data-photo-error]");
  const minutesField = root.querySelector("[data-photo-minutes]");
  const shareButton = root.querySelector("[data-photo-share]");
  const saveButton = root.querySelector("[data-photo-save]");
  const dayForm = document.querySelector("[data-photo-day]");

  const SIZES = { portrait: [1080, 1350], story: [1080, 1920], square: [1080, 1080] };
  const LIME = "#c8f53d";
  const INK = "#0b0f14";
  const FONT = '"Archivo", system-ui, -apple-system, "Segoe UI", sans-serif';
  const PAD = 72;
  const TROPHY = [
    "M10 14.66V17a1 1 0 0 1-1 1 2 2 0 0 0-2 2v2",
    "M14 14.66V17a1 1 0 0 0 1 1 2 2 0 0 1 2 2v2",
    "M17.916 10H19.5A2.5 2.5 0 0 0 22 7.5V5a1 1 0 0 0-1-1h-3",
    "M4 22h16",
    "M6 9a6 6 0 0 0 12 0V3a1 1 0 0 0-1-1H7a1 1 0 0 0-1 1z",
    "M6.084 10H4.5A2.5 2.5 0 0 1 2 7.5V5a1 1 0 0 1 1-1h3",
  ];
  const oneDecimal = new Intl.NumberFormat("en-AU", { maximumFractionDigits: 1 });
  const whole = new Intl.NumberFormat("en-AU", { maximumFractionDigits: 0 });

  let photo = null; // an ImageBitmap or an <img>
  let pending = 0;

  // ---------- What to draw ----------

  function settings() {
    const checked = (name) => {
      const box = root.querySelector(`[data-photo-show="${name}"]`);
      return Boolean(box && box.checked && !box.disabled);
    };
    const minutes = Number.parseInt(minutesField.value, 10);
    return {
      style: (root.querySelector("[data-photo-style]:checked") || {}).value || "stats",
      shape: (root.querySelector("[data-photo-shape]:checked") || {}).value || "portrait",
      minutes: Number.isInteger(minutes) && minutes > 0 && minutes <= 600 ? minutes : null,
      records: checked("records") ? data.records : [],
      exercises: checked("exercises"),
      streak: checked("streak") ? data.streak : 0,
    };
  }

  const duration = (minutes) => {
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    return hours ? `${hours}h ${String(rest).padStart(2, "0")}m` : `${rest}m`;
  };

  function lifted() {
    if (data.volume >= 100000) return { value: oneDecimal.format(data.volume / 1000), unit: "t" };
    return { value: (data.volume >= 1000 ? whole : oneDecimal).format(data.volume), unit: "kg" };
  }

  // The numbers along the bottom, in the order they read best.
  function stats(options) {
    const list = [];
    if (options.minutes) list.push({ label: "Time", value: duration(options.minutes) });
    const total = lifted();
    list.push({ label: "Lifted", value: total.value, unit: total.unit });
    list.push({ label: "Sets", value: String(data.sets) });
    if (options.streak) list.push({ label: "Streak", value: String(options.streak), unit: "days" });
    else if (options.records.length) list.push({ label: "Records", value: String(options.records.length) });
    return list.slice(0, 4);
  }

  // ---------- Drawing helpers ----------

  function font(weight, size, stretch = "normal") {
    ctx.font = `${weight} ${size}px ${FONT}`;
    if ("fontStretch" in ctx) ctx.fontStretch = stretch;
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
  }

  function spaced(px) {
    if ("letterSpacing" in ctx) ctx.letterSpacing = `${px}px`;
  }

  // The biggest size up to `size` at which a stat's number and unit fit `width`.
  function fitStat(stat, size, unitSize, width) {
    for (let next = size; next > size * 0.5; next -= 2) {
      font(850, next, "condensed");
      let used = ctx.measureText(stat.value).width;
      if (stat.unit) {
        font(700, unitSize * (next / size));
        used += ctx.measureText(` ${stat.unit}`).width;
      }
      if (used <= width) return next;
    }
    return size * 0.5;
  }

  function shadow(on) {
    ctx.shadowColor = on ? "rgba(0, 0, 0, 0.5)" : "transparent";
    ctx.shadowBlur = on ? 14 : 0;
    ctx.shadowOffsetY = on ? 2 : 0;
  }

  function roundRect(x, y, w, h, r) {
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(x, y, w, h, r);
    else ctx.rect(x, y, w, h);
  }

  // Wraps text to at most `lines` lines, ending with an ellipsis if it doesn't fit.
  function wrap(text, width, lines) {
    const words = text.split(/\s+/);
    const out = [];
    let line = "";
    for (const word of words) {
      const next = line ? `${line} ${word}` : word;
      if (ctx.measureText(next).width <= width || !line) {
        line = next;
      } else {
        out.push(line);
        line = word;
      }
    }
    if (line) out.push(line);
    if (out.length > lines) {
      const kept = out.slice(0, lines);
      let last = kept[lines - 1];
      while (last && ctx.measureText(`${last}…`).width > width) last = last.replace(/\s*\S+$/, "");
      kept[lines - 1] = `${last || kept[lines - 1]}…`;
      return kept;
    }
    return out;
  }

  // The app's barbell mark and name, the "watermark".
  function brand(x, y, scale = 2.2, color = "rgba(255, 255, 255, 0.92)") {
    const parts = [
      [1, 10.5, 46, 3, "#a7aeb6"],
      [7, 2, 5, 20, "#d93a3f"],
      [13, 5, 4, 14, "#2f6ae0"],
      [31, 5, 4, 14, "#2f6ae0"],
      [36, 2, 5, 20, "#d93a3f"],
    ];
    ctx.save();
    shadow(false);
    for (const [px, py, pw, ph, fill] of parts) {
      ctx.fillStyle = fill;
      roundRect(x + px * scale, y + py * scale, pw * scale, ph * scale, 1.5 * scale);
      ctx.fill();
    }
    ctx.restore();
    font(800, 13 * scale, "condensed");
    spaced(2.5);
    ctx.fillStyle = color;
    ctx.textBaseline = "middle";
    ctx.fillText("GYM PROGRESS", x + 54 * scale, y + 12 * scale);
    ctx.textBaseline = "alphabetic";
  }

  function trophy(x, y, size, color) {
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(size / 24, size / 24);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.2;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    for (const d of TROPHY) ctx.stroke(new Path2D(d));
    ctx.restore();
  }

  // A lime pill for a personal record. Returns its height.
  function recordPill(record, x, y, maxWidth, size = 30) {
    font(800, size, "semi-condensed");
    const label = "PR";
    const text = `${record.name} ${record.best}`;
    const labelWidth = ctx.measureText(label).width;
    font(650, size, "semi-condensed");
    let shown = text;
    while (shown.length > 4 && ctx.measureText(shown).width > maxWidth - labelWidth - size * 3.2) {
      shown = `${shown.slice(0, -2).trimEnd()}…`;
    }
    const width = size * 1.1 + labelWidth + size * 0.6 + ctx.measureText(shown).width + size * 1.4;
    const height = size * 1.9;
    shadow(false);
    ctx.fillStyle = LIME;
    roundRect(x, y, width, height, height / 2);
    ctx.fill();
    trophy(x + size * 0.55, y + (height - size * 0.95) / 2, size * 0.95, INK);
    ctx.fillStyle = INK;
    ctx.textBaseline = "middle";
    font(800, size, "semi-condensed");
    ctx.fillText(label, x + size * 1.75, y + height / 2 + 1);
    font(650, size, "semi-condensed");
    ctx.fillText(shown, x + size * 1.75 + labelWidth + size * 0.5, y + height / 2 + 1);
    ctx.textBaseline = "alphabetic";
    return height;
  }

  // ---------- Backgrounds ----------

  function background(w, h, options) {
    if (photo) {
      const iw = photo.width;
      const ih = photo.height;
      const scale = Math.max(w / iw, h / ih);
      const dw = iw * scale;
      const dh = ih * scale;
      ctx.drawImage(photo, (w - dw) / 2, (h - dh) / 2, dw, dh);
      // Darken where the words go, so they read on any photo.
      if (options.style !== "corner") {
        const fade = ctx.createLinearGradient(0, h * 0.38, 0, h);
        fade.addColorStop(0, "rgba(5, 8, 11, 0)");
        fade.addColorStop(1, "rgba(5, 8, 11, 0.82)");
        ctx.fillStyle = fade;
        ctx.fillRect(0, 0, w, h);
      }
      const top = ctx.createLinearGradient(0, 0, 0, 240);
      top.addColorStop(0, "rgba(5, 8, 11, 0.6)");
      top.addColorStop(1, "rgba(5, 8, 11, 0)");
      ctx.fillStyle = top;
      ctx.fillRect(0, 0, w, 220);
      return;
    }
    // No photo yet: the app's rubber floor, so it still makes a stats card.
    ctx.fillStyle = "#141a22";
    ctx.fillRect(0, 0, w, h);
    const flecks = ["rgba(217, 58, 63, 0.35)", "rgba(47, 106, 224, 0.35)", "rgba(238, 188, 47, 0.28)", "rgba(37, 163, 92, 0.28)", "rgba(242, 245, 248, 0.16)"];
    let seed = 7;
    const random = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    for (let i = 0; i < (w * h) / 5200; i += 1) {
      ctx.fillStyle = flecks[i % flecks.length];
      ctx.beginPath();
      ctx.arc(random() * w, random() * h, 2 + random() * 2, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // ---------- Styles ----------

  function title(options) {
    return options.exercises && data.title ? data.title : "Workout";
  }

  function drawStats(w, h, options) {
    brand(PAD, PAD);
    const list = stats(options);
    const records = options.records.slice(0, 2);
    const width = w - PAD * 2;

    font(800, 58, "semi-condensed");
    const titleLines = wrap(title(options), width, 2);
    const rows = [];
    rows.push({ height: 44, draw: (y) => {
      font(700, 30);
      spaced(4);
      ctx.fillStyle = "rgba(255, 255, 255, 0.78)";
      ctx.fillText(data.date.toUpperCase(), PAD, y + 32);
    } });
    rows.push({ height: titleLines.length * 66 + 6, draw: (y) => {
      font(800, 58, "semi-condensed");
      ctx.fillStyle = "#ffffff";
      titleLines.forEach((line, index) => ctx.fillText(line, PAD, y + 56 + index * 66));
    } });
    records.forEach((record) => {
      rows.push({ height: 74, draw: (y) => recordPill(record, PAD, y + 8, width) });
    });
    if (options.records.length > 2) {
      rows.push({ height: 44, draw: (y) => {
        font(650, 28);
        ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
        ctx.fillText(`+ ${options.records.length - 2} more ${options.records.length - 2 === 1 ? "record" : "records"}`, PAD, y + 32);
      } });
    }
    rows.push({ height: 150, draw: (y) => {
      const column = width / list.length;
      list.forEach((stat, index) => {
        const x = PAD + column * index;
        font(700, 26);
        spaced(3);
        ctx.fillStyle = "rgba(255, 255, 255, 0.72)";
        ctx.fillText(stat.label.toUpperCase(), x, y + 52);
        const size = fitStat(stat, 76, 30, column - 18);
        font(850, size, "condensed");
        ctx.fillStyle = "#ffffff";
        ctx.fillText(stat.value, x, y + 132);
        if (stat.unit) {
          const valueWidth = ctx.measureText(stat.value).width;
          font(700, 30 * (size / 76));
          ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
          ctx.fillText(` ${stat.unit}`, x + valueWidth, y + 132);
        }
      });
    } });

    const total = rows.reduce((sum, row) => sum + row.height, 0);
    let y = h - PAD - total;
    shadow(Boolean(photo));
    for (const row of rows) {
      row.draw(y);
      y += row.height;
    }
    shadow(false);
  }

  function drawBig(w, h, options) {
    brand(PAD, PAD);
    const total = lifted();
    const records = options.records.slice(0, 2);
    const width = w - PAD * 2;
    const extras = [];
    if (options.minutes) extras.push(duration(options.minutes));
    extras.push(`${data.sets} ${data.sets === 1 ? "set" : "sets"}`);
    if (options.streak) extras.push(`${options.streak}-day streak`);

    let y = h - PAD;
    shadow(Boolean(photo));
    font(700, 32);
    spaced(3);
    ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
    ctx.fillText(extras.join("  ·  ").toUpperCase(), PAD, y);
    y -= 64;
    font(800, 40, "semi-condensed");
    spaced(2);
    ctx.fillStyle = LIME;
    ctx.fillText(`${total.unit === "t" ? "TONNES" : "KG"} LIFTED`, PAD, y);
    y -= 72;
    font(850, 250, "condensed");
    spaced(-4);
    for (let size = 250; size > 120 && ctx.measureText(total.value).width > width; size -= 10) font(850, size, "condensed");
    ctx.fillStyle = "#ffffff";
    ctx.fillText(total.value, PAD - 6, y);
    y -= 205;
    font(800, 50, "semi-condensed");
    const lines = wrap(title(options), width, 2);
    lines.reverse().forEach((line) => {
      y -= 8;
      ctx.fillText(line, PAD, y);
      y -= 58;
    });
    font(700, 30);
    spaced(4);
    ctx.fillStyle = "rgba(255, 255, 255, 0.78)";
    ctx.fillText(data.date.toUpperCase(), PAD, y);
    shadow(false);
    y -= 36;
    for (const record of records.reverse()) {
      y -= 74;
      recordPill(record, PAD, y, width);
      y -= 8;
    }
  }

  function drawCorner(w, h, options) {
    const x = 56;
    const y = 56;
    const cardWidth = Math.min(560, w - 112);
    const inner = cardWidth - 72;
    const list = stats(options);
    font(800, 42, "semi-condensed");
    const lines = wrap(title(options), inner, 2);
    const records = options.records.slice(0, 1);
    const grid = Math.ceil(list.length / 2);
    const height = 36 + 50 + 44 + lines.length * 50 + 18 + grid * 112 + (records.length ? 74 : 0) + 30;

    shadow(false);
    ctx.fillStyle = "rgba(11, 15, 20, 0.76)";
    roundRect(x, y, cardWidth, height, 32);
    ctx.fill();
    ctx.strokeStyle = "rgba(255, 255, 255, 0.12)";
    ctx.lineWidth = 2;
    ctx.stroke();

    let cy = y + 36;
    brand(x + 36, cy, 1.7);
    cy += 50;
    font(700, 26);
    spaced(3);
    ctx.fillStyle = "rgba(255, 255, 255, 0.72)";
    ctx.fillText(data.date.toUpperCase(), x + 36, cy + 28);
    cy += 44;
    font(800, 42, "semi-condensed");
    ctx.fillStyle = "#ffffff";
    lines.forEach((line, index) => ctx.fillText(line, x + 36, cy + 40 + index * 50));
    cy += lines.length * 50 + 18;
    list.forEach((stat, index) => {
      const sx = x + 36 + (index % 2) * (inner / 2);
      const sy = cy + Math.floor(index / 2) * 112;
      font(700, 22);
      spaced(3);
      ctx.fillStyle = "rgba(255, 255, 255, 0.68)";
      ctx.fillText(stat.label.toUpperCase(), sx, sy + 30);
      const size = fitStat(stat, 60, 24, inner / 2 - 14);
      font(850, size, "condensed");
      ctx.fillStyle = "#ffffff";
      ctx.fillText(stat.value, sx, sy + 92);
      if (stat.unit) {
        const valueWidth = ctx.measureText(stat.value).width;
        font(700, 24 * (size / 60));
        ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
        ctx.fillText(` ${stat.unit}`, sx + valueWidth, sy + 92);
      }
    });
    cy += grid * 112;
    if (records.length) recordPill(records[0], x + 36, cy + 6, inner, 26);
  }

  // ---------- Putting it together ----------

  function draw() {
    pending = 0;
    const options = settings();
    const [w, h] = SIZES[options.shape] || SIZES.portrait;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    ctx.save();
    ctx.clearRect(0, 0, w, h);
    background(w, h, options);
    if (options.style === "big") drawBig(w, h, options);
    else if (options.style === "corner") drawCorner(w, h, options);
    else drawStats(w, h, options);
    ctx.restore();
  }

  function redraw() {
    if (!pending) pending = window.requestAnimationFrame(draw);
  }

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

  root.querySelectorAll("[data-photo-input]").forEach((input) => {
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      input.value = "";
      if (!file) return;
      showError("");
      try {
        photo = await readPhoto(file);
        redraw();
      } catch (error) {
        showError("That photo couldn't be opened. Try another one, or a JPEG or PNG.");
      }
    });
  });

  root.addEventListener("change", (event) => {
    if (event.target.matches("[data-photo-style], [data-photo-shape], [data-photo-show]")) redraw();
  });
  minutesField.addEventListener("input", redraw);

  // Choosing another workout opens it straight away.
  if (dayForm) {
    const go = dayForm.querySelector('button[type="submit"]');
    if (go) go.hidden = true;
    dayForm.querySelector("select").addEventListener("change", () => dayForm.submit());
  }

  // ---------- Saving and sharing ----------

  const fileName = () => `workout-${(new URLSearchParams(window.location.search).get("day") || "photo").replace(/[^0-9a-z-]/gi, "")}.jpg`;

  function picture() {
    draw();
    return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
  }

  saveButton.addEventListener("click", async () => {
    const blob = await picture();
    if (!blob) return showError("Your browser couldn't make the picture.");
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName();
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 10000);
  });

  try {
    const probe = new File([new Blob(["x"], { type: "image/jpeg" })], "probe.jpg", { type: "image/jpeg" });
    if (navigator.canShare && navigator.share && navigator.canShare({ files: [probe] })) {
      shareButton.hidden = false;
    } else {
      saveButton.classList.replace("button--secondary", "button--primary");
    }
  } catch (error) {
    // No sharing here; saving still works.
    saveButton.classList.replace("button--secondary", "button--primary");
  }

  shareButton.addEventListener("click", async () => {
    const blob = await picture();
    if (!blob) return;
    const file = new File([blob], fileName(), { type: "image/jpeg" });
    try {
      await navigator.share({ files: [file], title: "My workout", text: `${data.title} · ${data.date}` });
    } catch (error) {
      if (error && error.name !== "AbortError") showError("Sharing didn't work. Try Save photo instead.");
    }
  });

  // Draw once the app's font is ready, so the first picture looks right.
  const ready = document.fonts && document.fonts.load
    ? Promise.all([document.fonts.load(`850 80px ${FONT}`), document.fonts.load(`700 30px ${FONT}`)]).catch(() => null)
    : Promise.resolve();
  draw();
  ready.then(redraw);
})();
