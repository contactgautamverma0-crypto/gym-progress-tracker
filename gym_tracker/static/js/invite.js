// The invite page: draws the QR code, and copies or sends the link.
(() => {
  "use strict";

  const box = document.querySelector("[data-qr]");
  if (box && window.qrcode) {
    const code = window.qrcode(0, "M");
    code.addData(box.dataset.qr);
    code.make();
    const size = code.getModuleCount();
    const quiet = 3; // blank squares round the edge, which cameras need
    let dots = "";
    for (let row = 0; row < size; row += 1) {
      for (let column = 0; column < size; column += 1) {
        if (code.isDark(row, column)) dots += `M${column + quiet} ${row + quiet}h1v1h-1z`;
      }
    }
    const space = "http://www.w3.org/2000/svg";
    const drawing = document.createElementNS(space, "svg");
    drawing.setAttribute("viewBox", `0 0 ${size + quiet * 2} ${size + quiet * 2}`);
    drawing.setAttribute("shape-rendering", "crispEdges");
    const path = document.createElementNS(space, "path");
    path.setAttribute("d", dots);
    drawing.append(path);
    box.replaceChildren(drawing);
  }

  const field = document.querySelector("[data-invite-link]");
  const copy = document.querySelector("[data-invite-copy]");
  const send = document.querySelector("[data-invite-share]");
  if (!field) return;

  copy?.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(field.value);
    } catch (error) {
      field.select();
      document.execCommand("copy");
    }
    const words = copy.querySelector("span");
    const before = words.textContent;
    words.textContent = "Copied";
    window.setTimeout(() => { words.textContent = before; }, 2000);
  });

  if (send && navigator.share) {
    send.hidden = false;
    send.addEventListener("click", () => {
      navigator.share({ title: "Spot Me Bro", text: "Train with me on Spot Me Bro", url: field.value }).catch(() => {});
    });
  }
})();
