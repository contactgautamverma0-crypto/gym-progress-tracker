/*
  "What do you want to do?": the list shortens to what matches as you type. Without this it's just the list.
*/
(() => {
  "use strict";

  const root = document.querySelector("[data-find]");
  if (!root) return;
  const box = root.querySelector("[data-find-box]");
  const list = root.querySelector("ul");
  const rows = [...list.children];
  const none = root.querySelector("[data-find-none]");
  const SMALL = new Set(["a", "an", "the", "my", "to", "how", "do", "i", "it", "is", "can", "where", "want", "me", "in", "on"]);
  box.hidden = false;
  box.addEventListener("input", () => {
    const typed = box.value.toLowerCase().split(/[^a-z0-9]+/).filter((word) => word.length > 1 && !SMALL.has(word));
    const scored = rows.map((row) => {
      const words = row.dataset.words.split(" ");
      return { row, score: typed.filter((each) => words.some((word) => word.startsWith(each))).length };
    });
    const best = Math.max(0, ...scored.map(({ score }) => score));
    scored.sort((a, b) => b.score - a.score || rows.indexOf(a.row) - rows.indexOf(b.row));
    scored.forEach(({ row, score }) => {
      row.hidden = typed.length > 0 && (score === 0 || score < best - 1);
      list.append(row);
    });
    none.hidden = !(typed.length && best === 0);
  });
})();
