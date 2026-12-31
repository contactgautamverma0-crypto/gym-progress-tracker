/*
  Your code: draws the QR codes, for adding you or for the website, and copies or sends the link. "Send as a
  picture" makes one for a story or a group chat. Without this script both links are there to copy by hand.
*/
(() => {
  "use strict";

  const root = document.querySelector("[data-invite]");
  if (!root) return;
  const sides = [...root.querySelectorAll("[data-invite-side]")];
  const tabs = [...root.querySelectorAll("[data-invite-tab]")];
  const copy = root.querySelector("[data-invite-copy]");
  const send = root.querySelector("[data-invite-share]");
  const picture = root.querySelector("[data-invite-picture]");
  const INK = "#0b0d10";
  const HOLE = 0.24; // how much of the middle the logo takes. That's about 6% of it, and "Q" codes still read with 25% missing.
  let now = sides[0];

  // Round dots, with the three corner squares kept whole as that's what cameras look for first.
  function drawing(words) {
    const code = window.qrcode(0, "Q");
    code.addData(words);
    code.make();
    const size = code.getModuleCount();
    const quiet = 4; // blank squares round the edge, which cameras need
    const all = size + quiet * 2;
    const corner = (row, column) => (row < 7 && (column < 7 || column >= size - 7)) || (row >= size - 7 && column < 7);
    const middle = (row, column) => Math.max(Math.abs(row - (size - 1) / 2), Math.abs(column - (size - 1) / 2)) < (size * HOLE) / 2;
    let dots = "";
    for (let row = 0; row < size; row += 1) {
      for (let column = 0; column < size; column += 1) {
        if (code.isDark(row, column) && !corner(row, column) && !middle(row, column)) {
          dots += `M${column + quiet + 0.04} ${row + quiet + 0.5}a.46.46 0 1 0 .92 0a.46.46 0 1 0-.92 0`;
        }
      }
    }
    const eyes = [[0, 0], [size - 7, 0], [0, size - 7]].map(([x, y]) => `<rect x="${x + quiet + 0.5}" y="${y + quiet + 0.5}" width="6" height="6" rx="1.7" fill="none" stroke="${INK}"/><rect x="${x + quiet + 2}" y="${y + quiet + 2}" width="3" height="3" rx=".9" fill="${INK}"/>`).join("");
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${all} ${all}"><path fill="${INK}" d="${dots}"/>${eyes}</svg>`;
  }

  if (window.qrcode) {
    root.querySelectorAll("[data-qr]").forEach((box) => {
      box.innerHTML = drawing(box.dataset.qr);
      const logo = document.createElement("img");
      logo.src = root.dataset.icon;
      logo.alt = "";
      logo.className = "invite__logo";
      box.append(logo);
    });
  }

  function show(name) {
    sides.forEach((side) => {
      side.hidden = side.dataset.inviteSide !== name;
      if (!side.hidden) now = side;
    });
    tabs.forEach((tab) => tab.setAttribute("aria-pressed", String(tab.dataset.inviteTab === name)));
  }
  root.querySelector("[data-invite-tabs]").hidden = false;
  tabs.forEach((tab) => tab.addEventListener("click", () => show(tab.dataset.inviteTab)));
  show(window.location.hash === "#website" ? "site" : "friend");

  const link = () => now.querySelector("[data-invite-link]");
  copy.hidden = false;
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(link().value);
    } catch (error) {
      link().select();
      document.execCommand("copy");
    }
    const words = copy.querySelector("span");
    words.textContent = "Copied";
    window.setTimeout(() => { words.textContent = "Copy link"; }, 2000);
  });

  if (navigator.share) {
    send.hidden = false;
    send.addEventListener("click", () => {
      navigator.share({ title: "Spot Me Bro", text: now.dataset.sent, url: link().value }).catch(() => {});
    });
  }

  // ---------- As a picture ----------

  const load = (address) => new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = reject;
    image.src = address;
  });

  async function poster(side) {
    const WIDTH = 1080;
    const HEIGHT = 1350;
    const canvas = document.createElement("canvas");
    canvas.width = WIDTH;
    canvas.height = HEIGHT;
    const pen = canvas.getContext("2d");
    const svg = drawing(side.querySelector("[data-qr]").dataset.qr).replace("<svg ", '<svg width="760" height="760" ');
    const [code, logo] = await Promise.all([
      load(`data:image/svg+xml,${encodeURIComponent(svg)}`),
      load(root.dataset.icon),
      document.fonts ? document.fonts.load('800 100px "Barlow Condensed"') : null,
      document.fonts ? document.fonts.load('600 40px "Barlow"') : null,
    ]);
    const words = (text, y, size, font, colour) => {
      pen.fillStyle = colour;
      pen.font = `${font} ${size}px ${size > 60 ? '"Barlow Condensed"' : '"Barlow"'}, sans-serif`;
      while (pen.measureText(text).width > WIDTH - 160 && size > 30) {
        size -= 4;
        pen.font = pen.font.replace(/\d+px/, `${size}px`);
      }
      pen.fillText(text, WIDTH / 2, y);
    };
    pen.textAlign = "center";
    pen.fillStyle = "#c8f53c";
    pen.fillRect(0, 0, WIDTH, HEIGHT);
    words(side.dataset.poster, 190, 150, 800, INK);
    pen.fillStyle = "#fff";
    pen.beginPath();
    if (pen.roundRect) pen.roundRect(130, 260, 820, 820, 60);
    else pen.rect(130, 260, 820, 820);
    pen.fill();
    pen.drawImage(code, 160, 290, 760, 760);
    pen.drawImage(logo, WIDTH / 2 - 72, 670 - 72, 144, 144);
    words(side.dataset.name, 1185, 84, 800, INK);
    words(side.dataset.inviteSide === "friend" ? "Scan to add me on Spot Me Bro" : "Scan for the free gym tracker", 1255, 40, 600, INK);
    return new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  }

  if (window.qrcode) {
    picture.hidden = false;
    // Made as soon as you might want it: iPhones only share a picture if it's ready when you tap.
    const made = new Map();
    const ready = (side) => {
      if (!made.has(side)) made.set(side, poster(side));
      return made.get(side);
    };
    const early = () => ready(now).catch(() => made.delete(now));
    window.setTimeout(early, 400);
    tabs.forEach((tab) => tab.addEventListener("click", early));
    picture.addEventListener("click", async () => {
      try {
        const file = new File([await ready(now)], "spot-me-bro-code.png", { type: "image/png" });
        if (navigator.canShare && navigator.canShare({ files: [file] })) {
          await navigator.share({ files: [file] });
          return;
        }
        const save = document.createElement("a");
        save.href = URL.createObjectURL(file);
        save.download = file.name;
        save.click();
        window.setTimeout(() => URL.revokeObjectURL(save.href), 10000);
      } catch (error) {
        if (error.name !== "AbortError") made.clear(); // they closed the share sheet, or it can be tried again
      }
    });
  }
})();
