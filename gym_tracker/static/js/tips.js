/*
  Tips: each is counted once it's really been on screen, as pages can load before you open them.
  "Got it" closes one for good.
*/
(() => {
  "use strict";

  document.querySelectorAll("[data-tip]").forEach((tip) => {
    const send = (closed) => {
      const body = new URLSearchParams({ csrf_token: tip.querySelector("[name=csrf_token]").value, closed: closed ? "1" : "" });
      fetch(tip.action, { method: "POST", body, credentials: "same-origin", keepalive: true }).catch(() => {});
    };
    if (window.IntersectionObserver) {
      const watch = new IntersectionObserver((entries) => {
        if (!entries.some((entry) => entry.isIntersecting) || document.hidden) return;
        watch.disconnect();
        send(false);
      }, { threshold: 0.6 });
      watch.observe(tip);
    }
    tip.addEventListener("submit", (event) => {
      event.preventDefault();
      send(true);
      tip.classList.add("is-leaving");
      window.setTimeout(() => tip.remove(), 220);
    });
  });
})();
