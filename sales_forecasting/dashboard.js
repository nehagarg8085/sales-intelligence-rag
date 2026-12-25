"use strict";
const $ = (id) => document.getElementById(id);
const sample = JSON.parse($("sample").textContent);
const numbers = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 });
const format = (n) => numbers.format(n);
const signed = (n) => (Number(n) > 0 ? "+" : "") + format(n);
const percent = (n) => (n == null ? "Undefined" : signed(n) + "%");
const dateLabel = (value, options) =>
  new Date(value + "T12:00:00Z").toLocaleDateString("en-GB", {
    ...options,
    timeZone: "UTC",
  });
const shortDay = (day) => dateLabel(day, { weekday: "short", day: "numeric" });
const $text = (id, text) => ($(id).textContent = text);
let accessKey = "",
  catalog,
  selection,
  latest,
  requestId = 0,
  askId = 0,
  activeCampaign = "all_days";
let custom = [1, 1, 1, 1, 1, 1, 1];
let prices = null;
const examplePrices = {
  regular_price: "100",
  promotion_price: "85",
  unit_cost: "55",
  campaign_cost: "1000",
};
const priceFields = {
  regular: "regular_price",
  promotion: "promotion_price",
  cost: "unit_cost",
  fixed: "campaign_cost",
};

function notice(message = "") {
  $("notice").hidden = !message;
  $text("notice", message);
}

async function send(path, body) {
  const options = { headers: {}, cache: "no-store", redirect: "error" };
  if (accessKey) options.headers["X-API-Key"] = accessKey;
  if (body) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch("./" + path, options);
  if (response.status === 401) {
    $("login").hidden = false;
    accessKey = "";
    throw Error("A valid internal access key is required.");
  }
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    if (response.status === 422 && Array.isArray(error.detail))
      throw Error("Check the selected schedule, prices and costs.");
    throw Error(
      typeof error.detail === "string"
        ? error.detail
        : "Forecast unavailable. Check the last training run.",
    );
  }
  return response.json();
}

function setChannelOptions() {
  const products = catalog.products.filter(
    (item) => item.sku === $("product").value,
  );
  $("channel").replaceChildren(
    new Option("All channels (" + products.length + ")", ""),
  );
  // Never silently total a partial set. When the aggregate is unsupported,
  // show an explicitly selected eligible channel in the dropdown.
  const firstEligible = products.find((item) => item.eligible);
  for (const item of products) {
    $("channel").add(
      new Option(
        item.channel + (item.eligible ? "" : " · unavailable"),
        item.channel,
      ),
    );
  }
  if (firstEligible && products.some((item) => !item.eligible)) {
    $("channel").value = firstEligible.channel;
  }
}

function selectCampaign(next) {
  activeCampaign = next;
  for (const button of $("switch").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", button.dataset.option === next);
  }
  $("calendar").hidden = next !== "custom";
  if (!$("calendar").hidden) {
    $("calendar").replaceChildren();
    custom.forEach((active, i) => {
      const day = new Date(catalog.first + "T12:00:00Z");
      day.setUTCDate(day.getUTCDate() + i);
      const btn = document.createElement("button");
      btn.textContent = shortDay(day.toISOString().slice(0, 10));
      btn.setAttribute("aria-pressed", Boolean(active));
      btn.onclick = () => {
        custom[i] = 1 - custom[i];
        btn.setAttribute("aria-pressed", Boolean(custom[i]));
        refresh();
      };
      $("calendar").append(btn);
    });
  }
  refresh();
}

function fillPricing() {
  for (const [id, key] of Object.entries(priceFields)) {
    $(id).value = prices ? prices[key] : "";
    $(id).readOnly = Boolean(sample);
    $(id).disabled = !prices;
  }
  $("usePricing").checked = Boolean(prices);
  $("apply").hidden = Boolean(sample) || !prices;
  $("usePricing").parentElement.hidden = Boolean(sample);
}
function markUnsaved() {
  $text("apply", "Update comparison");
  $("apply").disabled = false;
  $("export").disabled = true;
  $("askButton").disabled = true;
  $text(
    "progress",
    "The results still use the previous assumptions. Apply your edits to refresh.",
  );
}

async function start() {
  try {
    const mode = sample ? { mode: "demo", ai: false } : await send("health");
    if (mode.mode === "azure" && !accessKey) {
      $("login").hidden = false;
      $text("mode", "Internal");
      return;
    }
    catalog = sample ? sample.catalog : await send("v1/catalog");
    $("login").hidden = true;
    $("workspace").hidden = false;
    $("custom").hidden = Boolean(sample);
    $("analyst").hidden = Boolean(sample);
    $text("mode", catalog.simulated ? "Simulated data" : "Connected forecast");
    $("mode").classList.toggle("live", !catalog.simulated);
    $text(
      "engine",
      mode.ai ? "Azure OpenAI · LangGraph" : "Local rules · LangGraph",
    );
    $text("code", catalog.currency);
    $text(
      "footer",
      (catalog.simulated ? "Synthetic data for demonstration. " : "") +
        "A forecast difference does not establish causation.",
    );
    const skuNames = Array.from(
      new Set(catalog.products.map((x) => x.sku)),
    ).sort();
    $("product").replaceChildren();
    for (const name of skuNames) $("product").add(new Option(name, name));
    if (catalog.simulated && skuNames.includes("Studio Headphones")) {
      $("product").value = "Studio Headphones";
    } else {
      const eligible = catalog.products.find((item) => item.eligible);
      if (eligible) $("product").value = eligible.sku;
    }
    setChannelOptions();
    prices = sample ? sample.pricing : catalog.simulated ? examplePrices : null;
    fillPricing();
    await refresh();
  } catch (error) {
    notice(error.message);
  }
}

// Diagram 22 | Keep every chart and export tied to one response
// flowchart TD
//   A["Change SKU or campaign"] --> B["Build a request for this release"]
//   B --> C{"Offline example?"}
//   C -->|Yes| D["Read a precomputed Python result"]
//   C -->|No| E["Ask the signed-in forecast service"]
//   D --> F["Ignore responses for old selections"]
//   E --> F
//   F --> G["Render both series and export the same values"]
// End diagram
async function refresh() {
  // A new selection always starts from the last applied prices.
  fillPricing();
  const token = ++requestId;
  askId++;
  $("askButton").disabled = false;
  $("results").hidden = true;
  $("export").disabled = true;
  $("trace").hidden = true;
  $text("sources", "");
  $text("answer", "");
  $text("progress", "Calculating the paired forecast…");
  notice();
  try {
    const channel = $("channel").value;
    const request = {
      sku: $("product").value,
      channels: channel ? [channel] : [],
      campaign: activeCampaign,
      pricing: prices,
      expected_run_id: catalog.run_id,
    };
    if (activeCampaign === "custom") {
      if (!custom.some(Boolean))
        throw Error("Select at least one offer day above.");
      request.calendar = custom.slice();
    }
    const data = sample
      ? sample.results[request.sku][channel][activeCampaign]
      : await send("v1/scenarios", request);
    if (token !== requestId) return;
    latest = data;
    selection = request;
    render(data);
    $("results").hidden = false;
    $("export").disabled = false;
    $text("apply", "Apply assumptions");
  } catch (error) {
    if (token === requestId) notice(error.message);
  } finally {
    if (token === requestId) $text("progress", "");
  }
}

function svgElement(tag, attrs, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [attr, value] of Object.entries(attrs))
    node.setAttribute(attr, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function chart(days) {
  const mobile = window.innerWidth < 650;
  const width = mobile ? 354 : 684,
    height = mobile ? 232 : 252,
    margin = mobile ? 37 : 49,
    top = 18,
    base = height - 32;
  const peak = Math.max(
    1,
    ...days.flatMap((d) => [d.with_promotion, d.without_promotion]),
  );
  const magnitude = 10 ** Math.floor(Math.log10(peak / 4));
  const step = Math.max(1, Math.ceil(peak / 4 / magnitude) * magnitude);
  const factor = (base - top) / (4 * step);
  const cell = (width - margin) / 7,
    bar = cell * 0.3;
  const svg = svgElement("svg", {
    viewBox: "0 0 " + width + " " + height,
    role: "group",
    "aria-label": "Daily units with and without promotion",
  });
  const label = { fill: "#53647f", "font-size": mobile ? 10 : 12 };
  for (let j = 0; j <= 4; j++) {
    const y = base - j * step * factor;
    svg.append(
      svgElement("line", {
        x1: margin,
        y1: y,
        x2: width,
        y2: y,
        stroke: "#e0e7f0",
        "stroke-dasharray": j ? "4 4" : "none",
      }),
    );
    const value = j * step;
    const tick =
      value > 9999
        ? new Intl.NumberFormat("en", { notation: "compact" }).format(value)
        : format(value);
    svg.append(
      svgElement(
        "text",
        { x: margin - 7, y: y + 4, "text-anchor": "end", ...label },
        tick,
      ),
    );
  }
  const groups = [];
  function show(i) {
    groups.forEach((g, k) => g.classList.toggle("active", k === i));
    const d = days[i];
    $text(
      "readout",
      shortDay(d.day) +
        " · " +
        format(d.with_promotion) +
        " vs " +
        format(d.without_promotion) +
        " units · " +
        d.channels_on_offer +
        " channels on offer",
    );
  }
  days.forEach((d, i) => {
    const x = margin + cell * (i + 0.5);
    const group = svgElement("g", {
      tabindex: 0,
      role: "img",
      "aria-label":
        shortDay(d.day) +
        ", " +
        d.with_promotion +
        " with promotion, " +
        d.without_promotion +
        " without",
    });
    group.append(
      svgElement("rect", {
        class: "pairbg",
        x: x - cell * 0.47,
        y: 4,
        width: cell * 0.94,
        height: base - 3,
        rx: 6,
        fill: "transparent",
      }),
    );
    for (const [units, left, color] of [
      [d.with_promotion, x - bar - 1.5, "#2049ce"],
      [d.without_promotion, x + 1.5, "#92a7c4"],
    ]) {
      group.append(
        svgElement("rect", {
          x: left,
          y: base - units * factor,
          width: bar,
          height: units * factor,
          rx: 3,
          fill: color,
        }),
      );
    }
    group.append(
      svgElement(
        "text",
        { x, y: base + 20, "text-anchor": "middle", ...label },
        dateLabel(d.day, { weekday: "short" }),
      ),
    );
    for (const action of ["mouseenter", "focus", "click"])
      group.addEventListener(action, () => show(i));
    groups.push(group);
    svg.append(group);
  });
  $("plot").replaceChildren(svg);
  show(
    days.findIndex(
      (d) =>
        d.with_promotion === Math.max(...days.map((row) => row.with_promotion)),
    ),
  );
}

function render(data) {
  const totals = data.totals,
    money = data.contribution;
  $text(
    "period",
    dateLabel(data.first, { day: "numeric", month: "short" }) +
      " – " +
      dateLabel(data.last, { day: "numeric", month: "short", year: "numeric" }),
  );
  $text("off", format(totals.without_promotion));
  $text("on", format(totals.with_promotion));
  $text("difference", signed(totals.incremental_units));
  $text(
    "percent",
    totals.change_pct === null
      ? "No units in baseline"
      : percent(totals.change_pct) + " vs no offer",
  );
  $text("money", money ? signed(money.difference) : "—");
  $("money").className = money ? signClass(money.difference) : "";
  $text(
    "currency",
    money
      ? data.currency + " · after campaign cost"
      : "Enter price assumptions",
  );
  $text("scope", data.rows.length + " selected");
  $text(
    "release",
    "Model release · " +
      data.run_id +
      " · " +
      (sample
        ? "Precomputed Python forecasts for this offline demo."
        : "Source details are in the channel export."),
  );
  chart(data.daily);
  let message =
    totals.incremental_units === 0
      ? "Both schedules have the same projected volume."
      : "The offer projects " +
        format(Math.abs(totals.incremental_units)) +
        (totals.incremental_units > 0 ? " more" : " fewer") +
        " units.";
  if (money) {
    const delta = Number(money.difference);
    message +=
      delta === 0
        ? " Contribution is unchanged."
        : " Under these assumptions, contribution " +
          (delta < 0 ? "falls" : "rises") +
          " by " +
          data.currency +
          " " +
          format(Math.abs(delta)) +
          ".";
  }
  $text("insight", message);
  $("finance").replaceChildren();
  if (money) {
    for (const [label, key] of [
      ["No-offer contribution", "without_promotion"],
      ["Offer contribution", "with_promotion"],
    ]) {
      const row = document.createElement("div");
      row.className = "row";
      const total = document.createElement("strong");
      total.textContent = format(money[key]);
      row.append(label, total);
      $("finance").append(row);
    }
    const target = document.createElement("p");
    target.className = "fine";
    target.textContent =
      money.required_offer_units === null
        ? "No volume target is shown because the offer earns zero or less per unit after variable cost."
        : "To match the no-offer contribution, sell at least " +
          format(money.required_offer_units) +
          " units at the offer price. The forecast is " +
          format(money.units_at_offer_price) +
          " at that price. Regular-day sales are held fixed.";
    $("finance").append(target);
  }
  $text(
    "assumption",
    (sample
      ? "Fixed example prices. "
      : catalog.simulated
        ? "Illustrative prices. "
        : "") +
      "Prices affect contribution only. Demand uses an on/off promotion flag.",
  );
  $("channels").replaceChildren();
  for (const row of data.rows) {
    const tr = document.createElement("tr");
    const values = [
      row.channel,
      format(row.without_promotion),
      format(row.with_promotion),
      signed(row.incremental_units),
      percent(row.change_pct),
      row.wape_pct === null ? "—" : format(row.wape_pct) + "%",
      row.calendar.filter(Boolean).length + " / 7",
    ];
    values.forEach((value, i) => {
      const cell = document.createElement("td");
      cell.textContent = value;
      if (i === 3 || i === 4) cell.className = signClass(row.incremental_units);
      tr.append(cell);
    });
    $("channels").append(tr);
  }
}
function signClass(n) {
  return Number(n) < 0 ? "negative" : Number(n) > 0 ? "positive" : "";
}
function safeCell(value) {
  let field = String(value ?? "");
  if (typeof value === "string" && /^[\s]*[=+@-]/.test(field))
    field = "'" + field;
  return '"' + field.replaceAll('"', '""') + '"';
}
function download() {
  if (!latest) return;
  const rows = [
    [
      "data_kind",
      "run_id",
      "sku",
      "channel",
      "first",
      "campaign",
      "calendar",
      "with_promotion",
      "without_promotion",
      "incremental_units",
      "change_pct",
      "test_wape_pct",
      "source_id",
    ],
  ];
  for (const row of latest.rows)
    rows.push([
      latest.simulated ? "synthetic" : "observed",
      latest.run_id,
      latest.sku,
      row.channel,
      latest.first,
      latest.campaign,
      row.calendar.join("|"),
      row.with_promotion,
      row.without_promotion,
      row.incremental_units,
      row.change_pct,
      row.wape_pct,
      row.source_id,
    ]);
  const blob = new Blob(
    ["\ufeff" + rows.map((row) => row.map(safeCell).join(",")).join("\r\n")],
    { type: "text/csv;charset=utf-8" },
  );
  const anchor = document.createElement("a");
  anchor.href = URL.createObjectURL(blob);
  anchor.download = "promotion-comparison-" + latest.first + ".csv";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(anchor.href), 2000);
}

$("login").onsubmit = (event) => {
  event.preventDefault();
  accessKey = $("key").value;
  $("key").value = "";
  start();
};
$("product").onchange = () => {
  // A different product must never inherit another product's financial assumptions.
  prices = sample ? sample.pricing : catalog.simulated ? examplePrices : null;
  setChannelOptions();
  refresh();
};
$("channel").onchange = refresh;
$("export").onclick = download;
for (const button of $("switch").querySelectorAll("button"))
  button.onclick = () => selectCampaign(button.dataset.option);
$("prices").oninput = markUnsaved;
$("pricing").onsubmit = (event) => {
  event.preventDefault();
  if (Number($("promotion").value) > Number($("regular").value)) {
    notice("Offer price cannot exceed the regular price.");
    return;
  }
  prices = {};
  for (const [id, key] of Object.entries(priceFields))
    prices[key] = $(id).value;
  refresh();
};
$("usePricing").onchange = () => {
  if (!$("usePricing").checked) {
    prices = null;
    for (const id of Object.keys(priceFields)) $(id).disabled = true;
    $("apply").hidden = true;
    refresh();
    return;
  }
  for (const id of Object.keys(priceFields)) $(id).disabled = false;
  $("apply").hidden = false;
  markUnsaved();
};
$("ask").onsubmit = async (event) => {
  event.preventDefault();
  const token = ++askId;
  $("askButton").disabled = true;
  $("trace").hidden = true;
  $text("answer", "Checking the selected scenario…");
  try {
    const result = await send("ask", {
      question: $("question").value,
      scenario: selection,
    });
    if (token !== askId) return;
    $text("answer", result.answer);
    $text("sources", JSON.stringify(result, null, 2));
    $("trace").hidden = false;
  } catch (error) {
    if (token === askId) $text("answer", error.message);
  } finally {
    if (token === askId) $("askButton").disabled = false;
  }
};
window.addEventListener("resize", () => {
  if (latest) chart(latest.daily);
});
start();
