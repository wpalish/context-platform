const params = new URLSearchParams(window.location.search);
const projectId = params.get("project_id");
const statusEl = document.getElementById("status");
const contentEl = document.getElementById("content");

const TIER_COLORS = { economy: "#e0a530", optimal: "#3d5afe", premium: "#4caf7d" };

const mln = (n) => (n / 1e6).toFixed(1);
const num = (n) => new Intl.NumberFormat("ru-RU").format(Math.round(n));

async function load() {
  if (!projectId) {
    fail("Не указан project_id. Сначала создайте проект на странице «Новый проект».");
    return;
  }
  try {
    const resp = await fetch(`/api/projects/${projectId}/scenarios`, { method: "POST" });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || `Ошибка (${resp.status})`);
    }
    render(await resp.json());
    statusEl.style.display = "none";
    contentEl.style.display = "block";
  } catch (err) {
    fail(err.message);
  }
}

function fail(message) {
  statusEl.textContent = message;
  statusEl.className = "error";
}

function render(data) {
  renderRecommendation(data);
  renderCards(data);
  document.getElementById("chart").innerHTML = buildChart(data);
  renderBreakEven(data);
  renderMatrix(data);
  document.getElementById("report-link").href = `/report.html?project_id=${data.project_id}`;
}

function renderRecommendation(data) {
  const pick = data.scenarios.find((s) => s.tier === data.recommended_tier);
  document.getElementById("recommendation").innerHTML = `
    <div class="tag">РЕКОМЕНДАЦИЯ КОНТЕКСТ</div>
    <h3 style="margin:4px 0 8px">${pick.label}</h3>
    <p style="color:var(--text-dim);margin:0">${data.recommendation_reason}</p>
  `;
}

function renderCards(data) {
  document.getElementById("scenarios").innerHTML = data.scenarios
    .map(
      (s) => `
    <div class="scenario${s.tier === data.recommended_tier ? " pick" : ""}">
      <div class="tier-tag">
        ${s.label.toUpperCase()}
        ${s.tier === data.recommended_tier ? '<span class="pick-tag">· CONTEXT PICK</span>' : ""}
      </div>
      <div class="severity ${s.fits_budget ? "norm" : "critical"}">
        ${s.fits_budget ? "В БЮДЖЕТЕ" : "ВЫШЕ БЮДЖЕТА"}
      </div>
      <div class="metric"><div class="label">Строительство</div><div class="value">${mln(s.construction_cost)} млн ₽</div></div>
      <div class="metric"><div class="label">LCC за ${s.horizon_years} лет</div><div class="value">${mln(s.lcc)} млн ₽</div></div>
      <div class="metric"><div class="label">Класс энергоэффективности</div><div class="value">${s.energy_class}</div></div>
      <table class="mini">
        <tr><td>Отопление</td><td>${num(s.annual_heating_kwh)} кВт·ч/год</td></tr>
        <tr><td>U оболочки</td><td>${s.u_value} Вт/(м²·К)</td></tr>
        <tr><td>Эксплуатация</td><td>${num(s.annual_maintenance_cost)} ₽/год</td></tr>
        <tr><td>Замены за период</td><td>${mln(s.replacement_total)} млн ₽</td></tr>
      </table>
      <ul class="explanation">${s.explanation.map((e) => `<li>${e}</li>`).join("")}</ul>
    </div>`
    )
    .join("");
}

function buildChart(data) {
  const W = 820, H = 380, PAD = { l: 70, r: 24, t: 20, b: 44 };
  const years = data.horizon_years;
  const maxValue = Math.max(...data.scenarios.flatMap((s) => s.cumulative.map((p) => p.value)));
  const yTop = Math.ceil(maxValue / 25e6) * 25e6;

  const px = (year) => PAD.l + (year / years) * (W - PAD.l - PAD.r);
  const py = (value) => H - PAD.b - (value / yTop) * (H - PAD.t - PAD.b);

  const yTicks = [];
  for (let v = 0; v <= yTop; v += 25e6) {
    yTicks.push(`
      <line x1="${PAD.l}" y1="${py(v)}" x2="${W - PAD.r}" y2="${py(v)}" stroke="#262930" stroke-width="1"/>
      <text x="${PAD.l - 10}" y="${py(v) + 4}" text-anchor="end" fill="#8a8d94" font-size="11" font-family="monospace">${v / 1e6}</text>
    `);
  }

  const xStep = years <= 30 ? 5 : 10;
  const xTicks = [];
  for (let y = 0; y <= years; y += xStep) {
    xTicks.push(`
      <text x="${px(y)}" y="${H - PAD.b + 20}" text-anchor="middle" fill="#8a8d94" font-size="11" font-family="monospace">${y}</text>
    `);
  }

  const lines = data.scenarios
    .map((s) => {
      const points = s.cumulative.map((p) => `${px(p.year)},${py(p.value)}`).join(" ");
      return `<polyline points="${points}" fill="none" stroke="${TIER_COLORS[s.tier]}" stroke-width="2"/>`;
    })
    .join("");

  const markers = data.break_even
    .filter((b) => b.year)
    .map((b, i) => {
      // Flip the label to the left of the line when it would overflow the plot.
      const nearRightEdge = px(b.year) > W - 160;
      const anchor = nearRightEdge ? "end" : "start";
      const dx = nearRightEdge ? -6 : 6;
      // Stagger labels vertically so adjacent crossings do not overlap.
      const y = PAD.t + 14 + (i % 2) * 16;
      return `
      <line x1="${px(b.year)}" y1="${PAD.t}" x2="${px(b.year)}" y2="${H - PAD.b}"
            stroke="#f2f2f0" stroke-width="1" stroke-dasharray="4 4" opacity="0.5"/>
      <text x="${px(b.year) + dx}" y="${y}" text-anchor="${anchor}"
            fill="#f2f2f0" font-size="11" font-family="monospace">break-even · год ${b.year}</text>`;
    })
    .join("");

  const legend = data.scenarios
    .map(
      (s, i) => `
      <rect x="${PAD.l + i * 200}" y="${H - 12}" width="14" height="3" fill="${TIER_COLORS[s.tier]}"/>
      <text x="${PAD.l + i * 200 + 20}" y="${H - 7}" fill="#8a8d94" font-size="11" font-family="monospace">${s.label}</text>`
    )
    .join("");

  return `
    <svg viewBox="0 0 ${W} ${H}" width="100%" role="img"
         aria-label="Накопительная стоимость владения по сценариям за ${years} лет">
      ${yTicks.join("")}${xTicks.join("")}${markers}${lines}${legend}
      <text x="${PAD.l - 10}" y="${PAD.t - 6}" text-anchor="end" fill="#8a8d94" font-size="10" font-family="monospace">млн ₽</text>
      <text x="${W - PAD.r}" y="${H - PAD.b + 20}" text-anchor="end" fill="#8a8d94" font-size="10" font-family="monospace">год</text>
    </svg>`;
}

function renderBreakEven(data) {
  document.getElementById("break-even").innerHTML = data.break_even
    .map((b) => `<li>${b.note}</li>`)
    .join("");
}

function renderMatrix(data) {
  const elements = [];
  data.scenarios.forEach((s) =>
    s.materials.forEach((m) => {
      if (!elements.includes(m.element)) elements.push(m.element);
    })
  );

  const rows = elements
    .map((el) => {
      const cells = data.scenarios
        .map((s) => {
          const match = s.materials.find((m) => m.element === el);
          return `<td>${match ? match.choice : "—"}</td>`;
        })
        .join("");
      return `<tr><td><strong>${el}</strong></td>${cells}</tr>`;
    })
    .join("");

  document.getElementById("matrix").innerHTML = `
    <table>
      <thead><tr><th>Элемент</th>${data.scenarios
        .map((s) => `<th${s.tier === data.recommended_tier ? ' style="color:var(--accent)"' : ""}>${s.label}</th>`)
        .join("")}</tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

load();
