/*
  Personal records: buttons to show one body part, and only the first few lifts until you ask for the rest.
  Without this script every lift is listed.
*/
(() => {
  "use strict";

  document.querySelectorAll("[data-records]").forEach((board) => {
    const rows = [...board.querySelectorAll(".rec")];
    const filter = board.querySelector("[data-records-filter]");
    const all = board.querySelector("[data-records-all]");
    const first = Number(board.dataset.recordsFirst);
    let group = "";
    let everything = rows.length <= first + 1; // one more isn't worth a button

    function show() {
      rows.forEach((row, at) => {
        row.hidden = group ? row.dataset.group !== group : !everything && at >= first;
      });
      all.hidden = Boolean(group) || everything;
    }

    if (filter) {
      filter.hidden = false;
      filter.addEventListener("click", (event) => {
        const chip = event.target.closest(".drop__option");
        if (!chip) return;
        group = chip.value;
        filter.querySelector("[data-drop-value]").textContent = chip.textContent.trim();
        filter.querySelectorAll(".drop__option").forEach((each) => each.setAttribute("aria-pressed", String(each === chip)));
        show();
      });
    }
    all.addEventListener("click", () => {
      everything = true;
      show();
      rows[first].querySelector("summary").focus({ preventScroll: true });
    });
    show();
  });
})();
