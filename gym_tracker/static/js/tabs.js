/* Turns the sections in [data-tabs] into tabs. Without it, they're one after another. */
(() => {
  "use strict";
  document.querySelectorAll("[data-tabs]").forEach((root) => {
    const panels = [...root.querySelectorAll("[data-tab-panel]")];
    if (panels.length < 2) return;
    const list = document.createElement("div");
    list.className = "tabs";
    list.setAttribute("role", "tablist");
    list.setAttribute("aria-label", "Your profile");

    const tabs = panels.map((panel) => {
      const tab = document.createElement("button");
      tab.type = "button";
      tab.className = "tabs__tab";
      tab.id = `tab-${panel.id}`;
      tab.textContent = panel.dataset.tabPanel;
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-controls", panel.id);
      panel.setAttribute("role", "tabpanel");
      panel.setAttribute("aria-labelledby", tab.id);
      list.append(tab);
      return tab;
    });

    function pick(index, focus) {
      panels.forEach((panel, at) => {
        panel.hidden = at !== index;
        tabs[at].setAttribute("aria-selected", String(at === index));
        tabs[at].tabIndex = at === index ? 0 : -1;
      });
      if (focus) tabs[index].focus();
    }

    list.addEventListener("click", (event) => {
      const index = tabs.indexOf(event.target);
      if (index >= 0) pick(index);
    });
    list.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      pick((tabs.indexOf(document.activeElement) + step + tabs.length) % tabs.length, true);
    });

    root.prepend(list);
    const asked = panels.findIndex((panel) => `#${panel.id}` === window.location.hash);
    pick(Math.max(0, asked));
  });
})();
