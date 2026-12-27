/*
  The share card on Home: a small, real workout photo of your last workout, drawn the
  same way as the photo page draws them.
*/
(() => {
  "use strict";

  const script = document.currentScript;
  const canvas = document.querySelector("[data-share-preview]");
  const source = document.getElementById("photo-data");
  if (!canvas || !source || !window.SpotPhoto) return;

  const data = JSON.parse(source.textContent);
  const backdrop = new Image();
  backdrop.src = script.dataset.backdrop;
  Promise.all([backdrop.decode(), window.SpotPhoto.load({ brand: script.dataset.brand })])
    .then(() => {
      const options = {
        style: data.records.length ? "big" : "clean",
        look: "original",
        shape: "portrait",
        minutes: data.minutes,
        records: true,
        exercises: true,
        streak: true,
      };
      window.SpotPhoto.render(canvas, data, options, backdrop, 0.4);
      canvas.classList.add("is-drawn");
    })
    .catch(() => {
      // The card still works as a link; it just keeps its plain picture.
    });
})();
