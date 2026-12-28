/* RetailIQ Food Analytics & ML Recommendation Dashboard */

const state = {
  products: [],
  customers: [],
  cart: ["FD-BAK-01"], // Default: Whole Wheat Bread -> shows Butter/Jam/Eggs!
};

const fmtINR = (v) =>
  "₹" + Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });

async function apiGet(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
}

async function apiPost(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
}

// ---------- Navigation Tabs ----------
function switchTab(tabId) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabId);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabId}`);
  });
  // Trigger Plotly resize so charts fill visible containers properly
  setTimeout(() => window.dispatchEvent(new Event("resize")), 60);
}

document.getElementById("navTabs").addEventListener("click", (e) => {
  const btn = e.target.closest(".tab-btn");
  if (btn) switchTab(btn.dataset.tab);
});

// ---------- 1. OVERVIEW & SALES ----------
async function loadOverview() {
  const year = document.getElementById("overviewYear").value;
  const category = document.getElementById("overviewCategory").value;
  const qs = new URLSearchParams();
  if (year) qs.set("year", year);
  if (category && category !== "ALL") qs.set("category", category);

  const data = await apiGet(`/api/analytics/overview?${qs.toString()}`);
  const k = data.kpis;

  document.getElementById("kpiRevenue").textContent = fmtINR(k.total_revenue);
  document.getElementById("kpiMargin").textContent = `Gross Margin: ${k.profit_margin_pct}% (${fmtINR(k.gross_profit)})`;
  document.getElementById("kpiOrders").textContent = Number(k.total_orders).toLocaleString("en-IN");
  document.getElementById("kpiUnits").textContent = `${Number(k.total_units).toLocaleString("en-IN")} food units sold`;
  document.getElementById("kpiBasket").textContent = fmtINR(k.avg_basket_value);
  document.getElementById("kpiItemsPerOrder").textContent = `Avg ${k.avg_items_per_order} items / basket`;
  document.getElementById("kpiCustomers").textContent = k.active_customers;
  document.getElementById("kpiCatalog").textContent = `${k.total_products} food SKUs tracked`;
  if (k.best_seller) {
    document.getElementById("kpiBestName").textContent = k.best_seller.product_name;
    document.getElementById("kpiBestRev").textContent = `${fmtINR(k.best_seller.revenue)} (${k.best_seller.units_sold} units)`;
  }

  // Monthly Revenue & Orders chart
  const periods = data.monthly.map((m) => m.period);
  const revenues = data.monthly.map((m) => m.revenue);
  const orders = data.monthly.map((m) => m.orders);

  Plotly.newPlot(
    "chartMonthlySales",
    [
      {
        x: periods,
        y: revenues,
        type: "scatter",
        mode: "lines+markers",
        name: "Revenue (₹)",
        line: { color: "#0f766e", width: 3 },
        fill: "tozeroy",
        fillcolor: "rgba(15, 118, 110, 0.12)",
      },
      {
        x: periods,
        y: orders,
        type: "bar",
        name: "Orders",
        yaxis: "y2",
        marker: { color: "rgba(16, 185, 129, 0.35)" },
      },
    ],
    {
      margin: { t: 15, r: 50, b: 45, l: 60 },
      yaxis: { title: "Revenue (₹)" },
      yaxis2: { title: "Orders", overlaying: "y", side: "right", showgrid: false },
      legend: { orientation: "h", y: 1.12 },
    },
    { responsive: true }
  );

  // Category Donut Chart
  Plotly.newPlot(
    "chartCategoryShare",
    [
      {
        labels: data.categories.map((c) => c.category),
        values: data.categories.map((c) => c.revenue),
        type: "pie",
        hole: 0.48,
        textinfo: "label+percent",
        marker: {
          colors: ["#0f766e", "#10b981", "#3b82f6", "#f59e0b", "#8b5cf6", "#ef4444"],
        },
      },
    ],
    {
      margin: { t: 15, r: 15, b: 15, l: 15 },
      showlegend: false,
    },
    { responsive: true }
  );

  // Best-Selling Food Products Bar Chart
  const top = [...data.best_sellers].reverse();
  Plotly.newPlot(
    "chartBestSellers",
    [
      {
        y: top.map((p) => p.product_name),
        x: top.map((p) => p.revenue),
        type: "bar",
        orientation: "h",
        marker: { color: "#059669" },
        text: top.map((p) => `${fmtINR(p.revenue)} (${p.units_sold} units)`),
        textposition: "outside",
      },
    ],
    {
      margin: { t: 10, r: 110, b: 40, l: 190 },
      xaxis: { title: "Total Revenue (₹)" },
    },
    { responsive: true }
  );
}

// ---------- 2. ML RECOMMENDATIONS ----------
function renderCartChips() {
  const container = document.getElementById("cartChips");
  if (!state.cart.length) {
    container.innerHTML = `<span class="muted">Cart is empty — add a food item above.</span>`;
    return;
  }
  const prodMap = Object.fromEntries(state.products.map((p) => [p.product_id, p]));
  container.innerHTML = state.cart
    .map((pid) => {
      const p = prodMap[pid];
      const label = p ? `${p.product_name} (${fmtINR(p.price)})` : pid;
      return `<span class="chip">${label}<button data-remove="${pid}" title="Remove">×</button></span>`;
    })
    .join("");
}

async function runMarketBasket() {
  renderCartChips();
  const listEl = document.getElementById("basketRecList");
  const metaEl = document.getElementById("basketMeta");
  if (!state.cart.length) {
    metaEl.textContent = "";
    listEl.innerHTML = `<p class="muted">Add at least one food item to compute "Frequently Bought Together" rules.</p>`;
    return;
  }
  const res = await apiPost("/api/recommendations/basket", {
    product_ids: state.cart,
    top_n: 6,
  });
  metaEl.textContent = `Analyzed ${res.total_baskets.toLocaleString()} orders • Found ${res.matching_baskets} matching baskets (${res.match_mode === "exact_cart" ? "Exact Cart Match" : "Overlap Match"})`;

  if (!res.recommendations.length) {
    listEl.innerHTML = `<p class="muted">No strong co-purchases found for this combination.</p>`;
    return;
  }

  listEl.innerHTML = res.recommendations
    .map(
      (r) => `
      <div class="rec-item">
        <div class="rec-info">
          <strong>${r.product_name} <span class="muted">(${r.category} • ${fmtINR(r.price)})</span></strong>
          <div class="rec-reason">${r.reason}</div>
        </div>
        <div class="rec-metrics">
          <span class="metric-badge">Conf ${r.confidence_pct}%</span>
          <span class="metric-badge lift">Lift ${r.lift}x</span>
          <button class="btn-mini" data-add-basket="${r.product_id}">+ Cart</button>
        </div>
      </div>`
    )
    .join("");
}

async function runCustomerRecommendations() {
  const cid = document.getElementById("customerSelect").value;
  const method = document.getElementById("recMethodSelect").value;
  if (!cid) return;

  const data = await apiGet(`/api/recommendations/customer/${cid}?method=${method}&top_n=6`);
  const c = data.customer;

  document.getElementById("customerProfileBox").innerHTML = `
    <strong>${c.customer_name}</strong> (${c.customer_id}) •
    <span class="pill">${c.segment}</span> • ${c.city} • Loyalty: <strong>${c.loyalty_tier}</strong>
  `;

  document.getElementById("customerHistoryChips").innerHTML = data.purchase_history
    .map((h) => `<span class="chip chip-neutral">${h.product_name} (${h.units_bought}×)</span>`)
    .join("");

  document.getElementById("customerRecList").innerHTML = data.recommendations
    .map(
      (r) => `
      <div class="rec-item">
        <div class="rec-info">
          <strong>${r.product_name} <span class="muted">(${r.category} • ${fmtINR(r.price)})</span></strong>
          <div class="rec-reason">${r.reason}</div>
        </div>
        <div class="rec-metrics">
          <span class="metric-badge blue">Match ${r.match_score_pct}%</span>
          <span class="metric-badge">Collab ${r.collaborative_pct}%</span>
          <span class="metric-badge lift">Content ${r.content_pct}%</span>
        </div>
      </div>`
    )
    .join("");
}

async function loadAssociationRules() {
  const data = await apiGet("/api/recommendations/rules?limit=25");
  const rules = data.rules || [];

  Plotly.newPlot(
    "chartRulesScatter",
    [
      {
        x: rules.map((r) => r.support_pct),
        y: rules.map((r) => r.confidence_pct),
        text: rules.map(
          (r) => `${r.antecedent_name} → ${r.consequent_name}<br>Lift: ${r.lift}x | Orders: ${r.pair_orders}`
        ),
        mode: "markers",
        type: "scatter",
        marker: {
          size: rules.map((r) => Math.max(10, Math.min(28, r.lift * 5))),
          color: rules.map((r) => r.lift),
          colorscale: "Viridis",
          showscale: true,
          colorbar: { title: "Lift" },
        },
      },
    ],
    {
      margin: { t: 15, r: 20, b: 45, l: 55 },
      xaxis: { title: "Support (% of All Orders)" },
      yaxis: { title: "Confidence (%)" },
    },
    { responsive: true }
  );

  document.getElementById("rulesTableBody").innerHTML = rules
    .slice(0, 15)
    .map(
      (r) => `
      <tr>
        <td><strong>${r.antecedent_name}</strong></td>
        <td>${r.consequent_name}</td>
        <td><span class="metric-badge">${r.confidence_pct}%</span></td>
        <td><span class="metric-badge lift">${r.lift}x</span></td>
        <td>${r.support_pct}%</td>
      </tr>`
    )
    .join("");
}

// ---------- 3. SALES FORECASTING ----------
async function runForecast() {
  const category = document.getElementById("forecastCategory").value;
  const productId = document.getElementById("forecastProduct").value;
  const modelKey = document.getElementById("forecastModel").value;
  const horizon = Number(document.getElementById("forecastHorizon").value);

  const data = await apiPost("/api/forecast/predict", {
    category: productId ? null : category,
    product_id: productId || null,
    model_key: modelKey,
    horizon_months: horizon,
  });

  document.getElementById("fcProjected").textContent = fmtINR(data.projected_total_revenue);
  document.getElementById("fcTarget").textContent = `Next ${data.horizon_months} mos • ${data.model_name}`;
  document.getElementById("fcMae").textContent = fmtINR(data.metrics.mae);
  document.getElementById("fcRmse").textContent = fmtINR(data.metrics.rmse);
  document.getElementById("fcR2").textContent = data.metrics.r2_score;

  const histX = data.historical.map((h) => h.period);
  const histY = data.historical.map((h) => h.actual_revenue);
  const fcX = data.forecast.map((f) => f.period);
  const fcY = data.forecast.map((f) => f.predicted_revenue);
  const fcUpper = data.forecast.map((f) => f.upper_bound);
  const fcLower = data.forecast.map((f) => f.lower_bound);

  Plotly.newPlot(
    "chartForecast",
    [
      {
        x: histX,
        y: histY,
        type: "scatter",
        mode: "lines+markers",
        name: "Actual Monthly Revenue",
        line: { color: "#0f766e", width: 2.5 },
      },
      {
        x: [histX[histX.length - 1], ...fcX],
        y: [histY[histY.length - 1], ...fcY],
        type: "scatter",
        mode: "lines+markers",
        name: "ML Forecast",
        line: { color: "#f59e0b", width: 3, dash: "dash" },
      },
      {
        x: [...fcX, ...[...fcX].reverse()],
        y: [...fcUpper, ...[...fcLower].reverse()],
        fill: "toself",
        fillcolor: "rgba(245, 158, 11, 0.16)",
        line: { color: "transparent" },
        name: "Uncertainty Band",
        hoverinfo: "skip",
      },
    ],
    {
      margin: { t: 15, r: 20, b: 45, l: 60 },
      yaxis: { title: "Revenue (₹)" },
      legend: { orientation: "h", y: 1.12 },
    },
    { responsive: true }
  );

  document.getElementById("modelCompareBody").innerHTML = data.model_comparison
    .map(
      (m) => `
      <tr style="${m.model_key === modelKey ? "background:#e6f6f0;font-weight:700;" : ""}">
        <td>${m.display_name}</td>
        <td>${fmtINR(m.mae)}</td>
        <td>${fmtINR(m.rmse)}</td>
        <td>${m.r2_score}</td>
      </tr>`
    )
    .join("");
}

// ---------- 4. CUSTOMER BEHAVIOR ----------
async function loadCustomerBehavior() {
  const data = await apiGet("/api/analytics/customers");

  Plotly.newPlot(
    "chartSegments",
    [
      {
        x: data.segments.map((s) => s.segment),
        y: data.segments.map((s) => s.total_revenue),
        type: "bar",
        name: "Total Revenue (₹)",
        marker: { color: "#0f766e" },
      },
      {
        x: data.segments.map((s) => s.segment),
        y: data.segments.map((s) => s.avg_basket_value),
        type: "scatter",
        mode: "lines+markers",
        yaxis: "y2",
        name: "Avg Basket (₹)",
        line: { color: "#f59e0b", width: 3 },
      },
    ],
    {
      margin: { t: 15, r: 55, b: 45, l: 60 },
      yaxis: { title: "Revenue (₹)" },
      yaxis2: { title: "Avg Basket (₹)", overlaying: "y", side: "right", showgrid: false },
      legend: { orientation: "h", y: 1.12 },
    },
    { responsive: true }
  );

  Plotly.newPlot(
    "chartDayOfWeek",
    [
      {
        x: data.day_of_week.map((d) => d.day_of_week),
        y: data.day_of_week.map((d) => d.orders),
        type: "bar",
        marker: { color: "#10b981" },
      },
    ],
    {
      margin: { t: 15, r: 20, b: 45, l: 50 },
      yaxis: { title: "Orders" },
    },
    { responsive: true }
  );

  Plotly.newPlot(
    "chartBasketDist",
    [
      {
        x: data.basket_distribution.map((b) => b.basket_bucket),
        y: data.basket_distribution.map((b) => b.order_count),
        type: "bar",
        marker: { color: "#3b82f6" },
        text: data.basket_distribution.map((b) => `Avg ${fmtINR(b.avg_spend)}`),
        textposition: "outside",
      },
    ],
    {
      margin: { t: 25, r: 20, b: 45, l: 50 },
      yaxis: { title: "Number of Orders" },
    },
    { responsive: true }
  );

  document.getElementById("topCustomersBody").innerHTML = data.top_customers
    .map(
      (c) => `
      <tr>
        <td><strong>${c.customer_name}</strong><br><small class="muted">${c.city} • ${c.loyalty_tier}</small></td>
        <td>${c.segment}</td>
        <td>${c.orders}</td>
        <td><strong>${fmtINR(c.lifetime_spend)}</strong></td>
        <td><button class="btn-mini" data-recommend-cust="${c.customer_id}">Recommend</button></td>
      </tr>`
    )
    .join("");
}

// ---------- 5. FOOD CATALOG ----------
async function loadCatalog() {
  const cat = document.getElementById("catalogCategory").value;
  const dietary = document.getElementById("catalogDietary").value;
  const search = document.getElementById("catalogSearch").value.trim();

  const qs = new URLSearchParams();
  if (cat && cat !== "ALL") qs.set("category", cat);
  if (dietary) qs.set("dietary", dietary);
  if (search) qs.set("search", search);

  const data = await apiGet(`/api/products?${qs.toString()}`);
  document.getElementById("catalogTableBody").innerHTML = data.products
    .map((p) => {
      const tags = (p.dietary_tags || "")
        .split(",")
        .filter(Boolean)
        .map((t) => `<span class="tag-badge">${t}</span>`)
        .join("");
      return `
        <tr>
          <td><strong>${p.product_name}</strong><br><small class="muted">${p.product_id}</small></td>
          <td>${p.category}</td>
          <td>${p.brand} <small class="muted">(${p.unit_size})</small></td>
          <td><strong>${fmtINR(p.price)}</strong></td>
          <td>${tags}</td>
          <td>${p.total_units_sold}</td>
          <td>${fmtINR(p.total_revenue)}</td>
          <td><button class="btn-mini" data-basket-jump="${p.product_id}">Bought With</button></td>
        </tr>`;
    })
    .join("");
}

// ---------- Event Listeners & Bootstrap ----------
function wireEvents() {
  document.getElementById("overviewYear").addEventListener("change", loadOverview);
  document.getElementById("overviewCategory").addEventListener("change", loadOverview);

  document.getElementById("btnAddToCart").addEventListener("click", () => {
    const pid = document.getElementById("basketProductSelect").value;
    if (pid && !state.cart.includes(pid)) {
      state.cart.push(pid);
      runMarketBasket();
    }
  });

  document.getElementById("btnClearCart").addEventListener("click", () => {
    state.cart = [];
    runMarketBasket();
  });

  document.querySelectorAll(".chip-btn[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.cart = btn.dataset.preset.split(",");
      runMarketBasket();
    });
  });

  document.getElementById("cartChips").addEventListener("click", (e) => {
    const rm = e.target.closest("button[data-remove]");
    if (rm) {
      state.cart = state.cart.filter((id) => id !== rm.dataset.remove);
      runMarketBasket();
    }
  });

  document.getElementById("basketRecList").addEventListener("click", (e) => {
    const addBtn = e.target.closest("button[data-add-basket]");
    if (addBtn) {
      const pid = addBtn.dataset.addBasket;
      if (!state.cart.includes(pid)) {
        state.cart.push(pid);
        runMarketBasket();
      }
    }
  });

  document.getElementById("customerSelect").addEventListener("change", runCustomerRecommendations);
  document.getElementById("recMethodSelect").addEventListener("change", runCustomerRecommendations);
  document.getElementById("btnRunForecast").addEventListener("click", runForecast);

  document.getElementById("topCustomersBody").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-recommend-cust]");
    if (btn) {
      document.getElementById("customerSelect").value = btn.dataset.recommendCust;
      switchTab("recommendations");
      runCustomerRecommendations();
    }
  });

  document.getElementById("catalogTableBody").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-basket-jump]");
    if (btn) {
      state.cart = [btn.dataset.basketJump];
      switchTab("recommendations");
      runMarketBasket();
    }
  });

  document.getElementById("catalogCategory").addEventListener("change", loadCatalog);
  document.getElementById("catalogDietary").addEventListener("change", loadCatalog);
  document.getElementById("catalogSearch").addEventListener("input", loadCatalog);
}

async function initApp() {
  const [prodRes, custRes] = await Promise.all([
    apiGet("/api/products"),
    apiGet("/api/customers?limit=60"),
  ]);
  state.products = prodRes.products;
  state.customers = custRes.customers;

  const categories = [...new Set(state.products.map((p) => p.category))].sort();
  ["overviewCategory", "forecastCategory", "catalogCategory"].forEach((id) => {
    const el = document.getElementById(id);
    categories.forEach((cat) => {
      const opt = document.createElement("option");
      opt.value = cat;
      opt.textContent = cat;
      el.appendChild(opt);
    });
  });

  const basketSel = document.getElementById("basketProductSelect");
  const fcProdSel = document.getElementById("forecastProduct");
  state.products.forEach((p) => {
    const opt1 = document.createElement("option");
    opt1.value = p.product_id;
    opt1.textContent = `${p.product_name} (${p.category} — ${fmtINR(p.price)})`;
    basketSel.appendChild(opt1);

    const opt2 = document.createElement("option");
    opt2.value = p.product_id;
    opt2.textContent = `${p.product_name} (${p.category})`;
    fcProdSel.appendChild(opt2);
  });

  const custSel = document.getElementById("customerSelect");
  state.customers.forEach((c) => {
    const opt = document.createElement("option");
    opt.value = c.customer_id;
    opt.textContent = `${c.customer_name} — ${c.segment} (${c.total_orders} orders)`;
    custSel.appendChild(opt);
  });

  wireEvents();
  await Promise.all([
    loadOverview(),
    runMarketBasket(),
    runCustomerRecommendations(),
    loadAssociationRules(),
    runForecast(),
    loadCustomerBehavior(),
    loadCatalog(),
  ]);
}

initApp().catch((err) => {
  console.error("RetailIQ initialization failed:", err);
  const banner = document.createElement("div");
  banner.style.cssText =
    "background:#fee2e2;color:#991b1b;padding:12px 20px;border-radius:10px;margin-bottom:16px;font-weight:600;border:1px solid #fecaca;";
  banner.textContent = `Unable to load RetailIQ API data (${err.message}). Check /api/health on your deployment.`;
  document.querySelector("main.container")?.prepend(banner);
});
