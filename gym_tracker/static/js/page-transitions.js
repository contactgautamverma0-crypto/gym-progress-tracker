/*
  Page-to-page transitions are a nice extra in browsers that support them.
  If one is skipped (for example, you click away mid-animation) the browser
  rejects a promise nobody is waiting on, which shows up as a console error.
  This marks those promises as handled. It loads in <head> so it is ready
  before the first frame.
*/
(() => {
  "use strict";
  const quiet = (event) => {
    const transition = event.viewTransition;
    if (!transition) return;
    for (const promise of [transition.ready, transition.finished, transition.updateCallbackDone]) {
      if (promise && typeof promise.catch === "function") promise.catch(() => {});
    }
  };
  window.addEventListener("pageswap", quiet);
  window.addEventListener("pagereveal", quiet);
})();
