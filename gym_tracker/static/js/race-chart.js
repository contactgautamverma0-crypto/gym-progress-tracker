/*
  The side-by-side chart on someone's page: your best estimated max and
  theirs at each workout, for one lift at a time, on a shared time axis.

  You are a solid chalk line with round points; they are a dashed blue line
  with square points, so the two never depend on colour alone. Each line is
  labelled at its end, and the bars above the chart list the best of each.
*/
(() => {
  "use strict";

  const canvas = document.getElementById("race-chart");
  const dataElement = document.getElementById("race-data");
  const select = document.querySelector("[data-race-select]");
  if (!canvas || !dataElement || typeof window.Chart === "undefined") return;

  let data;
  try {
    data = JSON.parse(dataElement.textContent);
  } catch (error) {
    return;
  }
  const lifts = Array.isArray(data.lifts) ? data.lifts : [];
  if (lifts.length === 0) return;
  const names = data.names || { mine: "You", theirs: "Them" };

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
    ink: token("--chalk", "#edede7"),
    surface: token("--mat", "#1c2024"),
    grid: token("--grid", "#272d33"),
    axis: token("--axis", "#474f58"),
    text: token("--steel", "#9ca4ad"),
    tooltip: token("--mat-raised", "#242a30"),
    hairline: token("--hairline", "#2d343b"),
  };

  const weightFormat = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 });
  const estimateFormat = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

  // Day numbers count days since 1 January 1970, so they are read in UTC.
  function formatDay(day) {
    const date = new Date(Math.round(day) * DAY_MS);
    return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]}`;
  }

  // The same tick rule as the progress chart: Mondays for short ranges, months for long ones.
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

  function shorten(text, length) {
    return text.length > length ? `${text.slice(0, length - 1)}…` : text;
  }

  /* ---------- Plugins ---------- */

  // Wipes the lines in from left to right, like the progress chart.
  const reveal = {
    id: "raceReveal",
    beforeDatasetsDraw(chart) {
      const progress = chart.$raceReveal;
      if (progress === undefined || progress >= 1) return;
      const { left, top, right, bottom } = chart.chartArea;
      chart.ctx.save();
      chart.ctx.beginPath();
      chart.ctx.rect(left - 12, top - 24, (right - left + 24) * progress, bottom - top + 48);
      chart.ctx.clip();
      chart.$raceClipped = true;
    },
    afterDatasetsDraw(chart) {
      if (chart.$raceClipped) {
        chart.ctx.restore();
        chart.$raceClipped = false;
      }
    },
  };

  // Names at the end of each line, nudged apart if they would overlap.
  const endLabels = {
    id: "raceLabels",
    afterDatasetsDraw(chart) {
      if (chart.$raceReveal !== undefined && chart.$raceReveal < 1) return;
      const ctx = chart.ctx;
      ctx.save();
      ctx.font = `650 12px ${FONT}`;
      const labels = chart.data.datasets
        .map((dataset, index) => {
          const points = chart.getDatasetMeta(index).data;
          const last = points[points.length - 1];
          if (!last) return null;
          const text = dataset.label;
          return { text, x: last.x + 10, y: last.y, width: ctx.measureText(text).width };
        })
        .filter(Boolean);
      if (labels.length === 2) {
        const [a, b] = labels;
        const overlapX = a.x < b.x + b.width && b.x < a.x + a.width;
        if (overlapX && Math.abs(a.y - b.y) < 18) {
          const middle = (a.y + b.y) / 2;
          const upper = a.y <= b.y ? a : b;
          const lower = upper === a ? b : a;
          upper.y = middle - 9;
          lower.y = middle + 9;
        }
      }
      ctx.textBaseline = "middle";
      for (const label of labels) {
        ctx.fillStyle = colours.surface;
        ctx.fillRect(label.x - 3, label.y - 8, label.width + 6, 16);
        ctx.fillStyle = colours.ink;
        ctx.fillText(label.text, label.x, label.y);
      }
      ctx.restore();
    },
  };

  /* ---------- Building the chart ---------- */

  Chart.defaults.font.family = FONT;
  Chart.defaults.color = colours.text;

  let chart = null;

  function dataset(series, label, mine) {
    const colour = mine ? colours.ink : colours.series;
    return {
      label,
      data: series.map((point) => ({ x: point.day, y: point.e1rm, point })),
      borderColor: colour,
      borderWidth: 2,
      borderDash: mine ? [] : [6, 4],
      borderCapStyle: "round",
      borderJoinStyle: "round",
      cubicInterpolationMode: "monotone",
      pointStyle: mine ? "circle" : "rect",
      pointRadius: mine ? 4 : 4.5,
      pointHoverRadius: 7,
      pointBackgroundColor: colour,
      pointBorderColor: colours.surface,
      pointBorderWidth: 2,
      pointHoverBackgroundColor: colour,
      pointHoverBorderColor: colours.surface,
      pointHitRadius: 14,
      fill: false,
    };
  }

  function describe(lift) {
    const summary = (series, who) => {
      if (series.length === 0) return "";
      const first = `${estimateFormat.format(series[0].e1rm)} kg`;
      const last = `${estimateFormat.format(series[series.length - 1].e1rm)} kg`;
      const count = `${series.length} ${series.length === 1 ? "workout" : "workouts"}`;
      return `${who} from ${first} to ${last} over ${count}.`;
    };
    canvas.setAttribute(
      "aria-label",
      `${lift.name}, best estimated max at each workout. ${summary(lift.mine, "Yours went")} ${summary(lift.theirs, `${names.theirs}'s went`)}`.trim()
    );
  }

  function build(index) {
    const lift = lifts[index] || lifts[0];
    const days = lift.mine.concat(lift.theirs).map((point) => point.day);
    const first = Math.min(...days);
    const last = Math.max(...days);
    const pad = Math.max(1.5, (last - first) * 0.05);
    const theirLabel = shorten(names.theirs, 14);

    if (chart) chart.destroy();
    const context = canvas.getContext("2d");
    context.font = `650 12px ${FONT}`;
    const labelRoom = Math.max(context.measureText(names.mine).width, context.measureText(theirLabel).width) + 18;

    chart = new Chart(canvas, {
      type: "line",
      data: { datasets: [dataset(lift.mine, names.mine, true), dataset(lift.theirs, theirLabel, false)] },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "nearest", intersect: false },
        layout: { padding: { top: 18, right: labelRoom, left: 0, bottom: 0 } },
        scales: {
          x: {
            type: "linear",
            min: first - pad,
            max: last + pad,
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
            grace: "12%",
            grid: { color: colours.grid, lineWidth: 1, drawTicks: false },
            border: { display: false },
            ticks: {
              color: colours.text,
              font: { size: 12 },
              padding: 10,
              maxTicksLimit: 6,
              callback: (value) => weightFormat.format(value),
            },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: colours.tooltip,
            borderColor: colours.hairline,
            borderWidth: 1,
            titleColor: colours.ink,
            bodyColor: colours.text,
            titleFont: { size: 15, weight: "700" },
            bodyFont: { size: 13 },
            padding: 12,
            cornerRadius: 10,
            caretSize: 6,
            displayColors: false,
            callbacks: {
              title: (items) => {
                if (!items.length) return "";
                const item = items[0];
                const who = item.datasetIndex === 0 ? names.mine : names.theirs;
                return `${who}: ${estimateFormat.format(item.parsed.y)} kg`;
              },
              label: (item) => item.raw.point.date,
              afterLabel: (item) => `Best set ${weightFormat.format(item.raw.point.weight)} kg × ${item.raw.point.reps}`,
            },
          },
        },
      },
      plugins: [reveal, endLabels],
    });

    describe(lift);
    playReveal(chart);
  }

  function playReveal(target) {
    if (reducedMotion()) {
      target.$raceReveal = 1;
      target.draw();
      return;
    }
    const duration = 950;
    const start = window.performance.now();
    target.$raceReveal = 0;
    target.draw();
    const tick = (now) => {
      if (target !== chart) return; // another lift was chosen meanwhile
      const progress = Math.min(1, (now - start) / duration);
      target.$raceReveal = 1 - Math.pow(1 - progress, 3);
      target.draw();
      if (progress < 1) window.requestAnimationFrame(tick);
    };
    window.requestAnimationFrame(tick);
  }

  function start() {
    if (select) select.addEventListener("change", () => build(Number(select.value) || 0));
    build(select ? Number(select.value) || 0 : 0);
  }

  const fontsReady = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
  Promise.race([fontsReady, new Promise((resolve) => window.setTimeout(resolve, 700))]).then(start);
})();
