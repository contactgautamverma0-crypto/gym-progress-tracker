// Marks notifications as read once they've been on screen.
(() => {
  "use strict";
  const form = document.querySelector("[data-notices-seen]");
  if (!form) return;
  const read = () => {
    if (document.hidden) return;
    document.removeEventListener("visibilitychange", read);
    // Saving also makes the service worker forget the pages it kept, so Home's count is right.
    fetch(form.action, { method: "POST", body: new FormData(form), credentials: "same-origin", keepalive: true }).catch(() => {});
  };
  document.addEventListener("visibilitychange", read);
  read();
})();
