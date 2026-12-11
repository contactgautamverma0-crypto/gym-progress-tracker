/*
  The progress chart on an exercise page, drawn with Chart.js.

  Shows one measure at a time (estimated max, heaviest set or volume) on a
  real time axis, so a two-week gap looks like a two-week gap. The history
  list below the chart has every number, so nothing depends on hovering.
*/
(() => {
  "use strict";

  const canvas = document.getElementById("progress-chart");
  const dataElement = document.getElementById("chart-data");
  if (!canvas || !dataElement || typeof window.Chart === "undefined") return;

  let data;
  try {
    data = JSON.parse(dataElement.textContent);
  } catch (error) {
    return;
  }
  const points = Array.isArray(data.points) ? data.points : [];
  if (points.length === 0) return;

  const Chart = window.Chart;
  const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const LOCALE = "en-AU";
  const DAY_MS = 86400000;
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const FONT = '"Archivo", system-ui, -apple-system, "Segoe UI", sans-serif';

  const style = window.getComputedStyle(document.documentElement);
  const token = (name, fallback) => style.getPropertyValue(name).trim() || fallback;
  const colours = {
    series: token("--series", "#4b8df8"),
    surface: token("--mat", "#1c2024"),
    grid: token("--grid", "#272d33"),
    axis: token("--axis", "#474f58"),
    text: token("--steel", "#9ca4ad"),
    ink: token("--chalk", "#edede7"),
    tooltip: token("--mat-raised", "#242a30"),
    hairline: token("--hairline", "#2d343b"),
  };

  const weightFormat = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 });
  const estimateFormat = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const wholeFormat = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
  const compactFormat = new Intl.NumberFormat(LOCALE, { notation: "compact", maximumFractionDigits: 1 });

  function withAlpha(hex, alpha) {
    const match = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex);
    if (!match) return hex;
    const [red, green, blue] = match.slice(1).map((part) => parseInt(part, 16));
    return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
  }

  // Day numbers count days since 1 January 1970, so they are read in UTC.
  function formatDay(day) {
    const date = new Date(Math.round(day) * DAY_MS);
    return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]}`;
  }

  // Ticks on Mondays for short ranges and on the 1st of the month for long ones.
  function dayTicks(min, max) {
    const span = max - min;
    const ticks = [];
    if (span <= 120) {
      const step = [1, 2, 7, 14, 28].find((size) => span / size <= 6) || 28;
      let day = Math.ceil(min);
      if (step >= 7) {
        while ((day + 3) % 7 !== 0) day += 1; // day 0 was a Thursday
      } else {
        day = Math.ceil(min / step) * step;
      }
      for (; day <= max; day += step) ticks.push(day);
      return ticks;
    }
    const every = [1, 2, 3, 6, 12].find((size) => span / 30.44 / size <= 6) || 12;
    const start = new Date(Math.ceil(min) * DAY_MS);
    const year = start.getUTCFullYear();
    let month = start.getUTCMonth() + (start.getUTCDate() === 1 ? 0 : 1);
    while (month % every !== 0) month += 1;
    for (;;) {
      const day = Date.UTC(year, month, 1) / DAY_MS;
      if (day > max) break;
      if (day >= min) ticks.push(day);
      month += every;
    }
    return ticks;
  }

  function runningRecords(values) {
    let best = null;
    return values.map((value) => {
      const isRecord = best !== null && value > best + 1e-9;
      best = best === null ? value : Math.max(best, value);
      return isRecord;
    });
  }

  const METRICS = {
    e1rm: {
      type: "line",
      name: "Estimated max",
      value: (point) => point.e1rm,
      format: (value) => `${estimateFormat.format(value)} kg`,
      detail: (point) => `Best set ${weightFormat.format(point.bestWeight)} kg × ${point.bestReps}`,
      records: () => points.map((point) => point.record),
      recordNote: "New record",
      reference: "Best",
      caption: "Your best estimated one-rep max at each workout, using the Epley formula.",
    },
    top: {
      type: "line",
      name: "Heaviest set",
      value: (point) => point.topWeight,
      format: (value) => `${weightFormat.format(value)} kg`,
      detail: (point) => `${weightFormat.format(point.topWeight)} kg × ${point.topReps}`,
      records: () => runningRecords(points.map((point) => point.topWeight)),
      recordNote: "Heaviest so far",
      reference: "Heaviest",
      caption: "The heaviest weight you lifted at each workout.",
    },
    volume: {
      type: "bar",
      name: "Volume",
      value: (point) => point.volume,
      format: (value) => `${wholeFormat.format(value)} kg`,
      detail: (point) => `${point.sets} ${point.sets === 1 ? "set" : "sets"}`,
      records: null,
      recordNote: "",
      reference: null,
      caption: "Total weight moved at each workout: weight × reps, added up over every set.",
    },
  };

  /* ---------- Small Chart.js plugins ---------- */

  // Wipes the line in from left to right, like it's being drawn.
  const reveal = {
    id: "gymReveal",
    beforeDatasetsDraw(chart) {
      const progress = chart.$gymReveal;
      if (progress === undefined || progress >= 1) return;
      const { left, top, right, bottom } = chart.chartArea;
      chart.ctx.save();
      chart.ctx.beginPath();
      chart.ctx.rect(left - 12, top - 24, (right - left + 24) * progress, bottom - top + 48);
      chart.ctx.clip();
      chart.$gymClipped = true;
    },
    afterDatasetsDraw(chart) {
      if (chart.$gymClipped) {
        chart.ctx.restore();
        chart.$gymClipped = false;
      }
    },
  };

  // A dashed line at the best value, labelled with its name and number.
  const referenceLine = {
    id: "gymReference",
    beforeDatasetsDraw(chart, _args, options) {
      if (!options || options.value === undefined || options.value === null) return;
      const { left, right, top } = chart.chartArea;
      const y = chart.scales.y.getPixelForValue(options.value);
      if (!Number.isFinite(y) || y < top - 2) return;
      const ctx = chart.ctx;
      ctx.save();
      ctx.strokeStyle = colours.text;
      ctx.lineWidth = 1.5;
      ctx.setLineDash([6, 4]);
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(right, y);
      ctx.stroke();
      ctx.setLineDash([]);
      const label = `${options.label} ${options.text}`;
      ctx.font = `600 12px ${FONT}`;
      const width = ctx.measureText(label).width;
      ctx.fillStyle = colours.surface;
      ctx.fillRect(left + 2, y - 20, width + 12, 16);
      ctx.fillStyle = colours.text;
      ctx.textBaseline = "middle";
      ctx.fillText(label, left + 8, y - 12);
      ctx.restore();
    },
  };

  // A hairline that follows the pointer to the nearest workout. Bars are
  // their own target, so they get no line.
  const crosshair = {
    id: "gymCrosshair",
    beforeDatasetsDraw(chart) {
      if (chart.config.type === "bar") return;
      const active = chart.tooltip ? chart.tooltip.getActiveElements() : [];
      if (!active.length) return;
      const x = active[0].element.x;
      const { top, bottom } = chart.chartArea;
      const ctx = chart.ctx;
      ctx.save();
      ctx.strokeStyle = colours.axis;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x, top);
      ctx.lineTo(x, bottom);
      ctx.stroke();
      ctx.restore();
    },
  };

  /* ---------- Building the chart ---------- */

  Chart.defaults.font.family = FONT;
  Chart.defaults.color = colours.text;

  let chart = null;
  let pulsed = false;
  const days = points.map((point) => point.day);
  const span = days[days.length - 1] - days[0];
  const pad = Math.max(1.5, span * 0.05);

  function lineDataset(values, records) {
    return {
      type: "line",
      data: values.map((value, index) => ({ x: days[index], y: value })),
      borderColor: colours.series,
      borderWidth: 2,
      borderCapStyle: "round",
      borderJoinStyle: "round",
      cubicInterpolationMode: "monotone",
      fill: "start",
      backgroundColor(context) {
        const area = context.chart.chartArea;
        if (!area) return "transparent";
        const gradient = context.chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
        gradient.addColorStop(0, withAlpha(colours.series, 0.2));
        gradient.addColorStop(1, withAlpha(colours.series, 0));
        return gradient;
      },
      pointStyle: (context) => (records[context.dataIndex] ? "rectRot" : "circle"),
      pointRadius: (context) => (records[context.dataIndex] ? 6 : 4),
      pointHoverRadius: (context) => (records[context.dataIndex] ? 8 : 6),
      pointBackgroundColor: colours.series,
      pointBorderColor: colours.surface,
      pointBorderWidth: 2,
      pointHoverBorderWidth: 2,
      pointHoverBackgroundColor: colours.series,
      pointHoverBorderColor: colours.surface,
      pointHitRadius: 14,
    };
  }

  function barDataset(values) {
    return {
      type: "bar",
      data: values.map((value, index) => ({ x: days[index], y: value })),
      backgroundColor: withAlpha(colours.series, 0.82),
      hoverBackgroundColor: colours.series,
      borderRadius: { topLeft: 4, topRight: 4, bottomLeft: 0, bottomRight: 0 },
      borderSkipped: false,
      maxBarThickness: 24,
      barPercentage: 0.8,
      categoryPercentage: 0.9,
    };
  }

  function yTick(value, metricKey) {
    if (metricKey === "volume") return value >= 10000 ? compactFormat.format(value) : wholeFormat.format(value);
    return weightFormat.format(value);
  }

  function build(metricKey) {
    const metric = METRICS[metricKey];
    const values = points.map(metric.value);
    const records = metric.records ? metric.records() : values.map(() => false);
    const best = Math.max(...values);
    const animateBars = metric.type === "bar" && !reducedMotion();

    if (chart) chart.destroy();
    chart = new Chart(canvas, {
      type: metric.type,
      data: { datasets: [metric.type === "bar" ? barDataset(values) : lineDataset(values, records)] },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: animateBars
          ? {
              duration: 700,
              easing: "easeOutQuart",
              delay: (context) => (context.type === "data" && context.mode === "default" ? context.dataIndex * 20 : 0),
            }
          : false,
        interaction: { mode: "nearest", axis: "x", intersect: false },
        layout: { padding: { top: 24, right: 6, left: 0, bottom: 0 } },
        scales: {
          x: {
            type: "linear",
            offset: false, // bar charts add side padding by default; ours is set with min and max
            min: days[0] - pad,
            max: days[days.length - 1] + pad,
            grid: { display: false },
            border: { color: colours.axis },
            afterBuildTicks(axis) {
              axis.ticks = dayTicks(axis.min, axis.max).map((value) => ({ value }));
            },
            ticks: {
              color: colours.text,
              font: { size: 12 },
              maxRotation: 0,
              autoSkipPadding: 18,
              callback: (value) => formatDay(value),
            },
          },
          y: {
            beginAtZero: metric.type === "bar",
            grace: metric.type === "bar" ? 0 : "12%",
            grid: { color: colours.grid, lineWidth: 1, drawTicks: false },
            border: { display: false },
            ticks: {
              color: colours.text,
              font: { size: 12 },
              padding: 10,
              maxTicksLimit: 6,
              callback: (value) => yTick(value, metricKey),
            },
          },
        },
        plugins: {
          legend: { display: false },
          gymReference: metric.reference ? { value: best, label: metric.reference, text: metric.format(best) } : false,
          tooltip: {
            backgroundColor: colours.tooltip,
            borderColor: colours.hairline,
            borderWidth: 1,
            titleColor: colours.ink,
            bodyColor: colours.text,
            titleFont: { size: 16, weight: "700" },
            bodyFont: { size: 13 },
            padding: 12,
            cornerRadius: 10,
            caretSize: 6,
            displayColors: false,
            callbacks: {
              title: (items) => (items.length ? metric.format(items[0].parsed.y) : ""),
              label: (item) => points[item.dataIndex].date,
              afterLabel: (item) => {
                const lines = [metric.detail(points[item.dataIndex])];
                if (records[item.dataIndex]) lines.push(metric.recordNote);
                return lines;
              },
            },
          },
        },
      },
      plugins: [reveal, referenceLine, crosshair],
    });

    describe(metric, values);
    if (metric.type === "line") playReveal(chart);
    else afterDrawn();
  }

  function playReveal(target) {
    if (reducedMotion()) {
      target.$gymReveal = 1;
      target.draw();
      afterDrawn();
      return;
    }
    const duration = 950;
    const start = window.performance.now();
    target.$gymReveal = 0;
    target.draw();
    const tick = (now) => {
      if (target !== chart) return; // a different tab was chosen meanwhile
      const progress = Math.min(1, (now - start) / duration);
      target.$gymReveal = 1 - Math.pow(1 - progress, 3);
      target.draw();
      if (progress < 1) window.requestAnimationFrame(tick);
      else afterDrawn();
    };
    window.requestAnimationFrame(tick);
  }

  // After logging a set, a ring pulses around the newest point.
  function afterDrawn() {
    const pulse = document.querySelector("[data-chart-pulse]");
    if (pulsed || !data.justLogged || !pulse || reducedMotion() || !chart) return;
    const elements = chart.getDatasetMeta(0).data;
    const latest = elements[elements.length - 1];
    if (!latest) return;
    pulsed = true;
    pulse.style.left = `${latest.x}px`;
    pulse.style.top = `${latest.y}px`;
    pulse.hidden = false;
    pulse.addEventListener("animationend", () => {
      pulse.hidden = true;
    });
  }

  function describe(metric, values) {
    const count = values.length;
    const first = metric.format(values[0]);
    const last = metric.format(values[count - 1]);
    const summary =
      count === 1
        ? `${metric.name} for your one workout so far: ${first}.`
        : `${metric.name} over ${count} workouts, from ${first} to ${last}.`;
    canvas.setAttribute("aria-label", `${summary} Every value is also listed in the history below.`);

    const caption = document.querySelector("[data-chart-caption]");
    if (caption) caption.textContent = metric.caption;
    const key = document.querySelector("[data-chart-key]");
    if (key) {
      key.hidden = !metric.records;
      const label = key.querySelector("span");
      if (label && metric.recordNote) label.textContent = metric.recordNote;
    }
  }

  /* ---------- Tabs ---------- */

  function initTabs() {
    const tablist = document.querySelector("[data-tabs]");
    if (!tablist) return;
    const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));
    const indicator = tablist.querySelector(".tabs__indicator");
    const panel = document.getElementById("chart-box");
    let current = tabs.find((tab) => tab.getAttribute("aria-selected") === "true") || tabs[0];

    const moveIndicator = (animate) => {
      if (!indicator || !current) return;
      if (!animate) indicator.style.transition = "none";
      indicator.style.width = `${current.offsetWidth}px`;
      indicator.style.transform = `translateX(${current.offsetLeft}px)`;
      if (!animate) {
        void indicator.offsetWidth;
        indicator.style.transition = "";
      }
    };

    const select = (tab, focus) => {
      if (tab === current) return;
      current = tab;
      tabs.forEach((other) => {
        const selected = other === tab;
        other.setAttribute("aria-selected", String(selected));
        other.tabIndex = selected ? 0 : -1;
      });
      if (focus) tab.focus();
      if (panel) panel.setAttribute("aria-labelledby", tab.id);
      moveIndicator(true);
      build(tab.dataset.metric);
    };

    tabs.forEach((tab, index) => {
      tab.addEventListener("click", () => select(tab, false));
      tab.addEventListener("keydown", (event) => {
        const moves = {
          ArrowRight: tabs[(index + 1) % tabs.length],
          ArrowLeft: tabs[(index - 1 + tabs.length) % tabs.length],
          Home: tabs[0],
          End: tabs[tabs.length - 1],
        };
        const next = moves[event.key];
        if (next) {
          event.preventDefault();
          select(next, true);
        }
      });
    });

    tablist.classList.add("is-enhanced");
    moveIndicator(false);
    window.addEventListener("resize", () => moveIndicator(false));
  }

  function start() {
    initTabs();
    build("e1rm");
  }

  const fontsReady = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
  Promise.race([fontsReady, new Promise((resolve) => window.setTimeout(resolve, 700))]).then(start);
})();
