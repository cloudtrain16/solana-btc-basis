"use strict";
const venues = ["Orca", "Meteora", "ZeroFi"];
const colors = { Orca: "#27745d", Meteora: "#a54b37", ZeroFi: "#4e6aae" };
const names = {
  corroborated: "Corroborated",
  unconfirmed: "Unconfirmed",
  inside: "Inside band",
  insufficient: "Insufficient data",
};
const el = (id) => document.getElementById(id);
const stamp = (sec) =>
  new Date(sec * 1000).toISOString().slice(0, 16).replace("T", " ");
const signed = (n) => (n > 0 ? "+" : "") + n.toFixed(1);
let report;

function classify(row, threshold) {
  const values = Object.values(row.basis);
  if (!row.reference || values.length < 2) return "insufficient";
  const above = values.filter((v) => v >= threshold).length;
  const below = values.filter((v) => v <= -threshold).length;
  if (Math.max(above, below) >= 2) return "corroborated";
  return above + below ? "unconfirmed" : "inside";
}

function draw(rows, threshold) {
  const svgNS = "http://www.w3.org/2000/svg";
  const small = window.matchMedia("(max-width:700px)").matches;
  const w = small ? 595 : 1000,
    h = small ? 270 : 235,
    left = 46,
    right = w - 26,
    top = 18,
    bottom = h - 31;
  const vals = rows.flatMap((r) => Object.values(r.basis).map(Math.abs));
  const extent = Math.max(
    10,
    Math.ceil((Math.max(threshold, ...vals) * 1.05) / 10) * 10,
  );
  const x = (i) => left + ((right - left) * i) / Math.max(1, rows.length - 1);
  const y = (v) => bottom - ((v + extent) / (2 * extent)) * (bottom - top);
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("viewBox", "0 0 " + w + " " + h);
  function element(tag, attrs, value) {
    const node = document.createElementNS(svgNS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    if (value !== undefined) node.textContent = value;
    svg.appendChild(node);
    return node;
  }
  element("rect", {
    x: left,
    y: y(threshold),
    width: right - left,
    height: y(-threshold) - y(threshold),
    fill: "#edf0e3",
  });
  for (const v of [-extent, -threshold, 0, threshold, extent].filter(
    (v, i, a) => a.indexOf(v) === i,
  )) {
    element("line", {
      x1: left,
      x2: right,
      y1: y(v),
      y2: y(v),
      stroke: v === 0 ? "#738679" : "#cbd2c8",
      "stroke-dasharray": Math.abs(v) === threshold ? "4 3" : "none",
    });
    element(
      "text",
      {
        x: left - 5,
        y: y(v) + 4,
        "text-anchor": "end",
        "font-size": 12,
        fill: "#526458",
      },
      v,
    );
  }
  for (const i of [0, Math.floor(rows.length / 2), rows.length - 1]) {
    element(
      "text",
      {
        x: x(i),
        y: h - 8,
        "text-anchor":
          i === 0 ? "start" : i === rows.length - 1 ? "end" : "middle",
        "font-size": 13,
        fill: "#526458",
      },
      stamp(rows[i].end).slice(5, 16),
    );
  }
  for (const name of venues) {
    rows.forEach((r, i) => {
      const v = r.basis[name];
      if (v === undefined) return;
      const dot = element("circle", {
        cx: x(i),
        cy: y(v),
        r: small ? 2.45 : 2.7,
        fill: colors[name],
        opacity: 0.78,
      });
      const t = document.createElementNS(svgNS, "title");
      t.textContent = stamp(r.end) + " UTC · " + name + " " + signed(v) + " bp";
      dot.appendChild(t);
    });
  }
  el("chart").replaceChildren(svg);
}

function render() {
  const threshold = Number(el("threshold").value),
    rows = report.rows;
  const counts = {
    corroborated: 0,
    unconfirmed: 0,
    inside: 0,
    insufficient: 0,
  };
  for (const row of rows) counts[classify(row, threshold)]++;
  for (const [name, value] of Object.entries(counts))
    el(name).textContent = value;
  const flagged = counts.corroborated + counts.unconfirmed,
    comparable = rows.length - counts.insufficient;
  if (flagged) {
    const share = Math.round((100 * counts.corroborated) / flagged);
    const duration = flagged === 1 ? "hour" : "hours";
    el("finding").textContent =
      `A pool closed at least ${threshold} bp from the reference in ${flagged} ${duration}. ` +
      `A second DEX crossed on the same side in ${counts.corroborated} of ${flagged} (${share}%). ` +
      `${comparable} of ${rows.length} hours had enough data to compare.`;
  } else {
    el("finding").textContent =
      `Across ${comparable} comparable hours, no close reached the ${threshold} bp threshold.`;
  }
  draw(rows, threshold);
  const table = el("evidence");
  table.replaceChildren();
  const interesting = el("filter").value === "flagged";
  for (const row of rows.slice().reverse()) {
    const outcome = classify(row, threshold);
    if (interesting && outcome !== "unconfirmed" && outcome !== "corroborated")
      continue;
    const tr = table.insertRow();
    [
      stamp(row.end),
      ...venues.map((n) =>
        row.basis[n] === undefined ? "—" : signed(row.basis[n]),
      ),
      names[outcome],
    ].forEach((v) => (tr.insertCell().textContent = v));
  }
  if (!table.rows.length) {
    const td = table.insertRow().insertCell();
    td.colSpan = 5;
    td.textContent = "No qualifying hours at this threshold.";
  }
}

async function load() {
  const response = await fetch("snapshot.json", { cache: "no-cache" });
  if (!response.ok) throw Error("The snapshot could not be loaded.");
  report = await response.json();
  const rows = report.rows;
  el("window").textContent =
    stamp(rows[0].end - 3600) + " → " + stamp(rows.at(-1).end);
  el("asof").textContent =
    "Snapshot fetched " + stamp(report.captured) + " UTC";
  let extreme;
  for (const row of rows) {
    if (Object.keys(row.basis).length < 2) continue;
    for (const [venue, value] of Object.entries(row.basis)) {
      if (!extreme || Math.abs(value) > Math.abs(extreme.value))
        extreme = { row, venue, value };
    }
  }
  if (extreme) {
    const peers = Object.entries(extreme.row.basis).filter(
      ([venue]) => venue !== extreme.venue,
    );
    el("outlier").textContent =
      "Largest comparable print: " +
      extreme.venue +
      " " +
      signed(extreme.value) +
      " bp at " +
      stamp(extreme.row.end) +
      " UTC. Other closes in that hour: " +
      peers.map(([venue, v]) => venue + " " + signed(v) + " bp").join(", ") +
      ".";
  }
  for (const [i, name] of venues.entries()) {
    const entry = document.createElement("span"),
      swatch = document.createElement("i");
    swatch.style.backgroundColor = colors[name];
    const observed = rows.filter((row) => row.basis[name] !== undefined).length;
    entry.append(swatch, name + " " + observed + "/" + rows.length + "h");
    entry.title = "Hours with a trade close and valid global reference";
    el("legend").append(entry);
    const link = document.createElement("a");
    link.textContent = name;
    link.href =
      "https://www.geckoterminal.com/solana/pools/" +
      report.pools[name].address;
    if (i) el("poollinks").append(" · ");
    el("poollinks").append(link);
  }
  const url = new URL(window.location.href);
  for (const [id, param] of [
    ["threshold", "bp"],
    ["filter", "view"],
  ]) {
    const field = el(id),
      value = url.searchParams.get(param);
    if ([...field.options].some((o) => o.value === value)) field.value = value;
    field.addEventListener("change", () => {
      const current = new URL(window.location.href);
      current.searchParams.set(param, field.value);
      history.replaceState(null, "", current);
      render();
    });
  }
  window.matchMedia("(max-width:700px)").addEventListener("change", render);
  render();
}
load().catch((error) => {
  el("error").textContent =
    error.message + " Serve the report over HTTP, or open the hosted demo.";
  el("window").textContent = "Unavailable";
});
