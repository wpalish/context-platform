const params = new URLSearchParams(window.location.search);
const projectId = params.get("project_id");
const statusEl = document.getElementById("status");
const contentEl = document.getElementById("content");

// Chart colours live in CSS classes (var() is not valid in SVG presentation
// attributes), so the chart re-themes with the page without any JS.

const mln = (n) => (n / 1e6).toFixed(1);
const num = (n) => new Intl.NumberFormat("ru-RU").format(Math.round(n));

async function load() {
  if (!projectId) {
    fail("Не указан project_id. Начните с формы «Новый проект».");
    return;
  }
  try {
    const resp = await fetch(`/api/projects/${projectId}/scenarios`, { method: "POST" });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || `Ошибка расчёта (${resp.status})`);
    }
    render(await resp.json());
    statusEl.hidden = true;
    contentEl.hidden = false;
  } catch (err) {
    fail(err.message);
  }
}

function fail(message) {
  statusEl.textContent = message;
  statusEl.className = "status error";
}

function render(data) {
  document.getElementById("project-sub").textContent =
    `Горизонт ${data.horizon_years} лет · бюджет ${mln(data.budget)} млн ₽`;

  renderRecommendation(data);
  renderCards(data);
  renderCompliance(data);
  document.getElementById("chart").innerHTML = buildChart(data);
  document.getElementById("break-even").innerHTML = data.break_even
    .map((b) => `<li>${b.note}</li>`)
    .join("");
  renderMatrix(data);
  document.getElementById("report-link").href = `/report.html?project_id=${data.project_id}`;
}

function renderRecommendation(data) {
  const pick = data.scenarios.find((s) => s.tier === data.recommended_tier);
  document.getElementById("recommendation").innerHTML = `
    <span class="badge accent">Рекомендация</span>
    <h3>${pick.label}</h3>
    <p>${data.recommendation_reason}</p>
  `;
}

function renderCards(data) {
  document.getElementById("scenarios").innerHTML = data.scenarios
    .map(
      (s) => `
    <article class="scenario${s.tier === data.recommended_tier ? " pick" : ""}">
      <header class="tier-tag">
        ${s.label.toUpperCase()}${s.tier === data.recommended_tier ? ' <span class="pick-tag">· выбор системы</span>' : ""}
      </header>

      <div class="badge-row">
        <span class="badge ${s.fits_budget ? "norm" : "critical"}">
          ${s.fits_budget ? "В бюджете" : "Выше бюджета"}
        </span>
        <span class="badge ${s.compliance_summary.failed ? "critical" : "norm"}">
          ${
            s.compliance_summary.failed
              ? `Нарушений: ${s.compliance_summary.failed}`
              : "Нормы пройдены"
          }
        </span>
      </div>

      <div class="metric lead-metric">
        <span class="label">Стоимость владения · ${s.horizon_years} лет</span>
        <span class="value">${mln(s.lcc)}<span class="unit">млн ₽</span></span>
      </div>

      <div class="metric">
        <span class="label">Строительство</span>
        <span class="value">${mln(s.construction_cost)}<span class="unit">млн ₽</span></span>
      </div>

      <table class="mini">
        <tbody>
          <tr><td>Класс энергоэффективности</td><td>${s.energy_class}</td></tr>
          <tr><td>Отопление</td><td>${num(s.annual_heating_kwh)} кВт·ч/год</td></tr>
          <tr><td>U оболочки</td><td>${s.u_value} Вт/(м²·К)</td></tr>
          <tr><td>Обслуживание</td><td>${num(s.annual_maintenance_cost)} ₽/год</td></tr>
          <tr><td>Замены за период</td><td>${mln(s.replacement_total)} млн ₽</td></tr>
        </tbody>
      </table>

      <ul class="explanation">${s.explanation.map((e) => `<li>${e}</li>`).join("")}</ul>
    </article>`
    )
    .join("");
}

const CHECK_STATUS = {
  pass: { label: "Соответствует", badge: "norm" },
  fail: { label: "Нарушение", badge: "critical" },
  not_evaluated: { label: "Не оценено", badge: "muted" },
};

function renderCompliance(data) {
  const pick = data.scenarios.find((s) => s.tier === data.recommended_tier);
  const s = pick.compliance_summary;

  document.getElementById("compliance-sub").textContent =
    `Сценарий «${pick.label}» · ${s.passed} соответствует · ${s.failed} нарушений · ${s.not_evaluated} не оценено`;

  // Failures first: an engineer needs the blockers, not an alphabetical list.
  const order = { fail: 0, pass: 1, not_evaluated: 2 };
  const sorted = [...pick.compliance].sort((a, b) => order[a.status] - order[b.status]);

  document.getElementById("compliance").innerHTML = sorted
    .map((c) => {
      const meta = CHECK_STATUS[c.status] || CHECK_STATUS.not_evaluated;
      return `
      <article class="check" data-status="${c.status}">
        <div class="check-head">
          <span class="check-code">${c.code}</span>
          <span class="badge ${meta.badge}">${meta.label}</span>
        </div>
        <h3 class="check-title">${c.title}</h3>
        <dl class="check-body">
          <div><dt>Требование</dt><dd>${c.requirement}</dd></div>
          <div><dt>Фактически</dt><dd>${c.actual}</dd></div>
        </dl>
        <p class="check-note">${c.note}</p>
        <p class="check-source">${c.source}</p>
      </article>`;
    })
    .join("");

  document.getElementById("compliance-note").textContent =
    "Проверяются только требования, выводимые из рассчитанных данных. Пункты со статусом " +
    "«не оценено» требуют планировок, генплана или отчёта изысканий — они не проверены и не " +
    "могут считаться выполненными. Ссылки на своды правил приведены для ориентира и подлежат " +
    "сверке с действующей редакцией.";
}

function buildChart(data) {
  const W = 900;
  const H = 400;
  const PAD = { l: 56, r: 132, t: 28, b: 40 };
  const years = data.horizon_years;

  const maxValue = Math.max(...data.scenarios.flatMap((s) => s.cumulative.map((p) => p.value)));
  const stepMln = maxValue / 1e6 > 400 ? 100 : 50;
  const yTop = Math.ceil(maxValue / (stepMln * 1e6)) * stepMln * 1e6;

  const px = (year) => PAD.l + (year / years) * (W - PAD.l - PAD.r);
  const py = (value) => H - PAD.b - (value / yTop) * (H - PAD.t - PAD.b);

  let grid = "";
  for (let v = 0; v <= yTop; v += stepMln * 1e6) {
    grid += `
      <line class="chart-grid" x1="${PAD.l}" y1="${py(v)}" x2="${W - PAD.r}" y2="${py(v)}"/>
      <text class="chart-tick" x="${PAD.l - 12}" y="${py(v) + 4}" text-anchor="end">${v / 1e6}</text>`;
  }

  const xStep = years <= 30 ? 5 : 10;
  let xAxis = `<line class="chart-axis" x1="${PAD.l}" y1="${py(0)}" x2="${W - PAD.r}" y2="${py(0)}"/>`;
  for (let y = 0; y <= years; y += xStep) {
    xAxis += `
      <line class="chart-axis" x1="${px(y)}" y1="${py(0)}" x2="${px(y)}" y2="${py(0) + 5}"/>
      <text class="chart-tick" x="${px(y)}" y="${py(0) + 20}" text-anchor="middle">${y}</text>`;
  }

  const markers = data.break_even
    .filter((b) => b.year)
    .map(
      (b, i) => `
      <line class="chart-marker" x1="${px(b.year)}" y1="${PAD.t}" x2="${px(b.year)}" y2="${py(0)}"/>
      <text class="chart-marker-label" x="${px(b.year) - 6}" y="${PAD.t + 12 + i * 15}"
            text-anchor="end">окупаемость · ${b.year}</text>`
    )
    .join("");

  // Direct labels at the end of each line beat a detached legend.
  const endLabels = [];
  const usedY = [];
  const lines = data.scenarios
    .map((s) => {
      const points = s.cumulative.map((p) => `${px(p.year)},${py(p.value)}`).join(" ");
      const last = s.cumulative[s.cumulative.length - 1];

      // Each label is two lines tall, so keep a full block of clearance.
      const LABEL_BLOCK = 30;
      let labelY = py(last.value);
      while (usedY.some((y) => Math.abs(y - labelY) < LABEL_BLOCK)) labelY += LABEL_BLOCK;
      usedY.push(labelY);

      endLabels.push(`
        <text class="chart-series-label chart-series--${s.tier}" x="${W - PAD.r + 12}" y="${labelY + 4}">${s.label}</text>
        <text class="chart-value-label" x="${W - PAD.r + 12}" y="${labelY + 18}">${mln(last.value)} млн ₽</text>`);

      return `<polyline class="chart-line chart-series--${s.tier}" points="${points}"/>`;
    })
    .join("");

  const summary = data.scenarios
    .map((s) => `${s.label}: ${mln(s.lcc)} млн ₽ за ${years} лет`)
    .join("; ");

  return `
    <svg viewBox="0 0 ${W} ${H}" width="100%" role="img"
         aria-label="Накопленные затраты по сценариям за ${years} лет. ${summary}">
      <text class="chart-value-label" x="${PAD.l - 12}" y="${PAD.t - 10}" text-anchor="end">млн ₽</text>
      ${grid}${xAxis}${markers}${lines}${endLabels.join("")}
      <text class="chart-value-label" x="${W - PAD.r}" y="${py(0) + 20}" text-anchor="end">год</text>
    </svg>`;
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
      return `<tr><td><span class="row-label">${el}</span></td>${cells}</tr>`;
    })
    .join("");

  document.getElementById("matrix").innerHTML = `
    <table>
      <caption class="sr-only">Сравнение конструктивных решений по сценариям</caption>
      <thead>
        <tr>
          <th scope="col">Элемент</th>
          ${data.scenarios
            .map(
              (s) =>
                `<th scope="col"${s.tier === data.recommended_tier ? ' class="is-pick"' : ""}>${s.label}</th>`
            )
            .join("")}
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>`;
}

load();
