"use strict";

// Draws one plot of a result: up to three series of [x, y] points, as dots or as a line.
// Names and labels come from the chef's file, so they are only ever set as text.

const SVG = "http://www.w3.org/2000/svg";
const PLOT_HEIGHT = 260;
const MARGIN = { top: 10, right: 16, bottom: 26, left: 66 };
const TICKS = 5;
const PADDING = 0.04;
const KEY_STEP = { ArrowLeft: -1, ArrowRight: 1 };

function svg(tag, attributes, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function tickStep(span) {
  const raw = span / TICKS;
  const power = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].find((factor) => factor * power >= raw) * power;
}

function tickLabel(value, step) {
  const decimals = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
  if (decimals > 6 || Math.abs(value) >= 1e6) return value.toExponential(2);
  return value.toFixed(decimals).replace("-", "−");
}

const shown = (value) => String(value).replace("-", "−");

function axis(values, from, to) {
  let [low, high] = [Math.min(...values), Math.max(...values)];
  const pad = (high - low) * PADDING || Math.abs(high) * PADDING || 1;
  [low, high] = [low - pad, high + pad];
  const step = tickStep(high - low);
  const ticks = [];
  for (let n = Math.ceil(low / step); n * step <= high; n += 1) ticks.push(n * step);
  return { ticks, step, at: (value) => from + ((value - low) / (high - low)) * (to - from) };
}

// A null point breaks the line, so one series can hold many bands.
function linePath(points, x, y) {
  let pen = "M";
  return points.map((point) => {
    const part = point ? `${pen}${x.at(point[0]).toFixed(1)} ${y.at(point[1]).toFixed(1)}` : "";
    pen = point ? "L" : "M";
    return part;
  }).join("");
}

function drawAxes(canvas, x, y, width) {
  const bottom = PLOT_HEIGHT - MARGIN.bottom;
  for (const tick of y.ticks) {
    const at = y.at(tick);
    canvas.append(
      svg("line", { class: "grid", x1: MARGIN.left, x2: width - MARGIN.right, y1: at, y2: at }),
      svg("text", { x: MARGIN.left - 8, y: at + 4, "text-anchor": "end" }, tickLabel(tick, y.step)));
  }
  for (const tick of x.ticks) {
    canvas.append(svg("text", { x: x.at(tick), y: bottom + 18, "text-anchor": "middle" }, tickLabel(tick, x.step)));
  }
}

function drawSeries(canvas, series, index, x, y) {
  if (series.style === "line") {
    canvas.append(svg("path", { class: `line series-${index + 1}`, d: linePath(series.points, x, y) }));
    return;
  }
  for (const point of series.points.filter(Boolean)) {
    canvas.append(svg("circle", { class: `dot series-${index + 1}`, cx: x.at(point[0]), cy: y.at(point[1]), r: 5 }));
  }
}

// Each series' point closest to the pointer: first along x, then along y.
function nearest(series, x, y, left, top) {
  let best = null;
  for (const point of series.points) {
    if (!point) continue;
    const distance = [Math.abs(x.at(point[0]) - left), Math.abs(y.at(point[1]) - top)];
    if (!best || distance[0] < best.distance[0] - 0.01 ||
        (Math.abs(distance[0] - best.distance[0]) <= 0.01 && distance[1] < best.distance[1])) best = { point, distance };
  }
  return best;
}

function readout(plot, found) {
  return found.map(({ point }, index) =>
    el("div", {}, el("i", { class: `key series-${index + 1}` }), el("strong", {}, shown(point[1])),
      ` ${plot.series[index].name} at ${shown(point[0])}`));
}

function addHover(frame, canvas, plot, x, y, width) {
  const cross = svg("line", { class: "cross", y1: MARGIN.top, y2: PLOT_HEIGHT - MARGIN.bottom, visibility: "hidden" });
  const tip = el("div", { class: "tip", hidden: "" });
  const hide = () => {
    tip.hidden = true;
    cross.setAttribute("visibility", "hidden");
  };
  const show = (left, top) => {
    const found = plot.series.map((series) => nearest(series, x, y, left, top)).filter(Boolean);
    if (found.length < plot.series.length) return;
    const at = x.at(found.reduce((a, b) => (a.distance[0] <= b.distance[0] ? a : b)).point[0]);
    cross.setAttribute("x1", at);
    cross.setAttribute("x2", at);
    cross.setAttribute("visibility", "visible");
    tip.replaceChildren(...readout(plot, found));
    tip.hidden = false;
    tip.style.left = `${at < width / 2 ? at + 12 : Math.max(0, at - tip.offsetWidth - 12)}px`;
  };
  const stops = plot.series[0].points.filter(Boolean);
  let stop = -1;
  canvas.append(cross);
  canvas.addEventListener("pointermove", (event) => {
    const box = canvas.getBoundingClientRect();
    show(event.clientX - box.left, event.clientY - box.top);
  });
  canvas.addEventListener("pointerleave", hide);
  canvas.addEventListener("blur", hide);
  canvas.addEventListener("keydown", (event) => {
    if (!KEY_STEP[event.key]) return;
    event.preventDefault();
    stop = Math.min(Math.max(stop + KEY_STEP[event.key], 0), stops.length - 1);
    show(x.at(stops[stop][0]), y.at(stops[stop][1]));
  });
  frame.append(tip);
}

function drawPlot(frame, plot) {
  const width = Math.max(frame.clientWidth, 260);
  const points = plot.series.flatMap((series) => series.points.filter(Boolean));
  if (!points.length) return;
  const x = axis(points.map((point) => point[0]), MARGIN.left, width - MARGIN.right);
  const y = axis(points.map((point) => point[1]), PLOT_HEIGHT - MARGIN.bottom, MARGIN.top);
  const canvas = svg("svg", { width, height: PLOT_HEIGHT, role: "img", tabindex: 0, "aria-label": `${plot.title}: ${plot.y} against ${plot.x}` });
  drawAxes(canvas, x, y, width);
  // Lines first, so the dots of the data stay on top of a fit.
  const order = [...plot.series.keys()].sort((a, b) => (plot.series[b].style === "line") - (plot.series[a].style === "line"));
  for (const index of order) drawSeries(canvas, plot.series[index], index, x, y);
  frame.replaceChildren(canvas);
  addHover(frame, canvas, plot, x, y, width);
}

function plotTable(plot) {
  const rows = plot.series.flatMap((series) => series.points.filter(Boolean).map((point) =>
    el("tr", {}, [series.name, ...point.map(shown)].map((cell) => el("td", {}, cell)))));
  const head = el("tr", {}, ["Series", plot.x, plot.y].map((name) => el("th", {}, name)));
  return el("div", { class: "table tall" }, el("table", {}, head, rows));
}

function chart(plot, key) {
  const frame = el("div", { class: "frame" });
  let width = 0;
  new ResizeObserver(() => {
    if (frame.clientWidth === width) return;
    width = frame.clientWidth;
    drawPlot(frame, plot);
  }).observe(frame);
  const legend = plot.series.map((series, index) =>
    el("span", {}, el("i", { class: `key series-${index + 1} ${series.style ?? "points"}` }), series.name));
  return el("figure", {},
    el("figcaption", {}, plot.title),
    plot.series.length > 1 ? el("div", { class: "legend" }, legend) : null,
    el("div", { class: "soft small" }, plot.y),
    frame,
    el("div", { class: "soft small across" }, plot.x),
    fold(key, "Data of this plot", () => plotTable(plot)));
}
