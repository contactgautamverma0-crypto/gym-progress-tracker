/*
  The tour of the app. It shows once: the server remembers when it's been closed, however it was.
*/
(() => {
  "use strict";

  const tour = document.querySelector("[data-tour]");
  if (!tour || typeof tour.showModal !== "function") return;
  const DONE = "spot-me-bro-tour";
  const again = new URLSearchParams(window.location.search).has("tour");
  try {
    // A copy of this page from before the tour was closed can still be around for a few minutes.
    if (!again && window.sessionStorage.getItem(DONE)) return;
  } catch (error) {
    // Without storage it may show twice.
  }

  const slides = tour.querySelector("[data-tour-slides]");
  const next = tour.querySelector("[data-tour-next]");
  const dots = [...tour.querySelectorAll("[data-tour-dot]")];
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const at = () => Math.round(slides.scrollLeft / Math.max(slides.clientWidth, 1));

  function mark() {
    const now = at();
    dots.forEach((dot, index) => dot.classList.toggle("is-on", index === now));
    next.firstElementChild.textContent = now === dots.length - 1 ? "Let's go" : "Next";
  }

  slides.addEventListener("scroll", mark, { passive: true });
  next.addEventListener("click", () => {
    const now = at();
    if (now === dots.length - 1) tour.close();
    else slides.scrollTo({ left: (now + 1) * slides.clientWidth, behavior: calm ? "auto" : "smooth" });
  });
  tour.addEventListener("close", () => {
    try {
      window.sessionStorage.setItem(DONE, "1");
    } catch (error) {
      // Nothing to do.
    }
    const body = new FormData(tour.querySelector("form"));
    fetch(tour.dataset.tour, { method: "POST", body, credentials: "same-origin", keepalive: true }).catch(() => {});
    if (again) window.history.replaceState(window.history.state, "", window.location.pathname);
  });

  tour.querySelectorAll("img[data-src]").forEach((picture) => {
    picture.src = picture.dataset.src;
  });
  tour.showModal();
  next.focus({ preventScroll: true });
  mark();
})();
