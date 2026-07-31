const projectId = new URLSearchParams(window.location.search).get("project_id");
const statusEl = document.getElementById("status");
const reportEl = document.getElementById("report");

const mln = (n) => (n / 1e6).toFixed(1);
const num = (n) => new Intl.NumberFormat("ru-RU").format(Math.round(n));
const SEVERITY_LABEL = { norm: "Норма", attention: "Внимание", critical: "Критично" };
const CHECK_STATUS = { pass: "Соответствует", fail: "Нарушение", not_evaluated: "Не оценено" };

/** Project names are user input and land in innerHTML. */
function esc(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

document.getElementById("print-btn").addEventListener("click", () => window.print());

async function load() {
  if (!projectId) {
    fail("Не указан project_id.");
    return;
  }
  try {
    const resp = await fetch(`/api/projects/${projectId}/report`);
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || `Не удалось сформировать записку (${resp.status})`);
    }
    render(await resp.json());
    statusEl.hidden = true;
    reportEl.hidden = false;
  } catch (err) {
    fail(err.message);
  }
}

function fail(message) {
  statusEl.textContent = message;
  statusEl.className = "status error no-print";
}

function render(report) {
  const p = report.passport;
  const project = p.project;
  const s = report.scenarios;
  const pick = s.scenarios.find((x) => x.tier === s.recommended_tier);
  const date = new Date(report.generated_at).toLocaleString("ru-RU");

  reportEl.innerHTML = `
    <p class="eyebrow">Пояснительная записка</p>
    <h1>${esc(project.name)}</h1>
    <p class="meta">
      ${project.lat.toFixed(4)}, ${project.lon.toFixed(4)} ·
      ${num(project.area_m2)} м² · ${project.floors} эт. ·
      бюджет ${mln(project.budget)} млн ₽ ·
      горизонт ${project.service_life_years} лет ·
      сформировано ${date}
    </p>

    <h2>1. Паспорт площадки</h2>
    <div class="table-scroll">
      <table>
        <tbody>
          <tr><td>Климатическая зона (оценка)</td><td class="num mono">${p.climate_zone_estimate}</td></tr>
          <tr><td>ГСОП (СП 50.13330)</td><td class="num mono">${num(p.gsop)} °C·сут</td></tr>
          <tr><td>Отопительный период</td><td class="num mono">${p.heating_period_days} сут при ${p.heating_period_mean_temp}°C</td></tr>
          <tr><td>Циклы замораживания-оттаивания</td><td class="num mono">${p.freeze_thaw_cycles} в год</td></tr>
          <tr><td>Расчётная глубина промерзания</td><td class="num mono">${p.frost_depth_m} м</td></tr>
          <tr><td>Ветровая нагрузка (динамическое давление)</td><td class="num mono">${p.wind_load_kpa} кПа</td></tr>
          <tr><td>Снеговая нагрузка (оценка)</td><td class="num mono">${p.snow_load_kpa} кПа</td></tr>
        </tbody>
      </table>
    </div>

    <h2>2. Факторы среды</h2>
    <div class="table-scroll">
      <table>
        <thead><tr><th scope="col">Фактор</th><th scope="col">Значение</th><th scope="col">Статус</th><th scope="col">Примечание</th></tr></thead>
        <tbody>
          ${p.factors
            .map(
              (f) => `<tr>
                <td>${f.label}</td>
                <td class="mono">${f.value}</td>
                <td>${SEVERITY_LABEL[f.severity] || f.severity}</td>
                <td>${f.note}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>

    <h2>3. Рекомендуемое решение</h2>
    <p><strong>${pick.label}.</strong> ${s.recommendation_reason}</p>
    <ul class="explanation">${pick.explanation.map((e) => `<li>${e}</li>`).join("")}</ul>

    <h2>4. Спецификация материалов — ${pick.label}</h2>
    <div class="table-scroll">
      <table>
        <thead><tr><th scope="col">Элемент</th><th scope="col">Решение</th><th scope="col">Обоснование</th></tr></thead>
        <tbody>
          ${pick.materials
            .map(
              (m) =>
                `<tr><td><span class="row-label">${m.element}</span></td><td>${m.choice}</td><td>${m.reason}</td></tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>

    <h2>5. Сравнение сценариев</h2>
    <div class="table-scroll">
      <table>
        <thead>
          <tr><th scope="col">Показатель</th>${s.scenarios
            .map((x) => `<th scope="col" class="num${x.tier === s.recommended_tier ? " is-pick" : ""}">${x.label}</th>`)
            .join("")}</tr>
        </thead>
        <tbody>
          ${row("Стоимость строительства, млн ₽", s.scenarios.map((x) => mln(x.construction_cost)))}
          ${row(`Стоимость владения за ${s.horizon_years} лет, млн ₽`, s.scenarios.map((x) => mln(x.lcc)))}
          ${row("Отопление, кВт·ч/год", s.scenarios.map((x) => num(x.annual_heating_kwh)))}
          ${row("U оболочки, Вт/(м²·К)", s.scenarios.map((x) => x.u_value))}
          ${row("Замены за период, млн ₽", s.scenarios.map((x) => mln(x.replacement_total)))}
          ${row("Класс энергоэффективности", s.scenarios.map((x) => x.energy_class))}
          ${row(`В бюджет ${mln(s.budget)} млн ₽`, s.scenarios.map((x) => (x.fits_budget ? "да" : "нет")))}
        </tbody>
      </table>
    </div>

    <h2>6. Проверка нормативов — ${pick.label}</h2>
    <p>
      Соответствует: ${pick.compliance_summary.passed} ·
      нарушений: ${pick.compliance_summary.failed} ·
      не оценено: ${pick.compliance_summary.not_evaluated} из ${pick.compliance_summary.total}.
    </p>
    <div class="table-scroll">
      <table>
        <thead><tr><th scope="col">Код</th><th scope="col">Проверка</th><th scope="col">Статус</th><th scope="col">Требование</th><th scope="col">Фактически</th><th scope="col">Основание</th></tr></thead>
        <tbody>
          ${pick.compliance
            .map(
              (c) => `<tr>
                <td class="mono">${c.code}</td>
                <td><span class="row-label">${c.title}</span></td>
                <td>${CHECK_STATUS[c.status] || c.status}</td>
                <td class="mono">${c.requirement}</td>
                <td class="mono">${c.actual}</td>
                <td>${c.source}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>
    <p class="disclaimer">
      Пункты со статусом «не оценено» не проверялись: для них требуются планировки,
      генплан или отчёт инженерных изысканий. Их нельзя считать выполненными.
      Ссылки на своды правил подлежат сверке с действующей редакцией.
    </p>

    <h2>7. Окупаемость</h2>
    <ul class="explanation">${s.break_even.map((b) => `<li>${b.note}</li>`).join("")}</ul>

    <h2>8. График замен — ${pick.label}</h2>
    ${
      pick.replacement_events.length
        ? `<div class="table-scroll"><table>
             <thead><tr><th scope="col" class="num">Год</th><th scope="col">Компонент</th><th scope="col" class="num">Стоимость, млн ₽</th></tr></thead>
             <tbody>${pick.replacement_events
               .map((e) => `<tr><td class="num mono">${e.year}</td><td>${e.component}</td><td class="num mono">${mln(e.cost)}</td></tr>`)
               .join("")}</tbody>
           </table></div>`
        : `<p>За рассматриваемый период замены компонентов не требуются.</p>`
    }

    <h2>9. Ограничения расчёта</h2>
    <ul class="explanation">
      <li>Климатические данные — суточный архив Open-Meteo за 2023 год по координатам участка, не многолетние нормы.</li>
      <li>Геология, сейсмика и уровень грунтовых вод не учитываются — требуется отчёт инженерно-геологических изысканий.</li>
      <li>Снеговая нагрузка оценена по осадкам в дни с отрицательной температурой; это не расчётное значение по СП 20.13330.</li>
      <li>Удельные стоимости модельные, без привязки к региональной сметной базе.</li>
      <li>Документ поддерживает принятие решений и не заменяет проект, выполненный лицензированным инженером.</li>
    </ul>
  `;
}

function row(label, values) {
  return `<tr><td><span class="row-label">${label}</span></td>${values
    .map((v) => `<td class="num mono">${v}</td>`)
    .join("")}</tr>`;
}

load();
