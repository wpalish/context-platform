const projectId = new URLSearchParams(window.location.search).get("project_id");
const statusEl = document.getElementById("status");
const reportEl = document.getElementById("report");

const mln = (n) => (n / 1e6).toFixed(1);
const num = (n) => new Intl.NumberFormat("ru-RU").format(Math.round(n));

async function load() {
  if (!projectId) {
    statusEl.textContent = "Не указан project_id.";
    statusEl.className = "error";
    return;
  }
  try {
    const resp = await fetch(`/api/projects/${projectId}/report`);
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || `Ошибка (${resp.status})`);
    }
    render(await resp.json());
    statusEl.style.display = "none";
    reportEl.style.display = "block";
  } catch (err) {
    statusEl.textContent = err.message;
    statusEl.className = "error";
  }
}

function render(report) {
  const p = report.passport;
  const project = p.project;
  const s = report.scenarios;
  const pick = s.scenarios.find((x) => x.tier === s.recommended_tier);
  const date = new Date(report.generated_at).toLocaleString("ru-RU");

  reportEl.innerHTML = `
    <h1 style="font-size:2rem">Пояснительная записка</h1>
    <p style="color:var(--text-dim)">
      Проект «${project.name}» · координаты ${project.lat.toFixed(4)}, ${project.lon.toFixed(4)} ·
      площадь ${num(project.area_m2)} м² · сформировано ${date}
    </p>

    <h2>1. Паспорт площадки</h2>
    <table>
      <tr><td>Климатическая зона (оценка)</td><td>${p.climate_zone_estimate}</td></tr>
      <tr><td>Градусо-сутки отопительного периода</td><td>${num(p.heating_degree_days)} °C·сут</td></tr>
      <tr><td>Циклы замораживания-оттаивания</td><td>${p.freeze_thaw_cycles} в год</td></tr>
      <tr><td>Расчётная глубина промерзания</td><td>${p.frost_depth_m} м</td></tr>
      <tr><td>Ветровая нагрузка (динамическое давление)</td><td>${p.wind_load_kpa} кПа</td></tr>
      <tr><td>Снеговая нагрузка (оценка)</td><td>${p.snow_load_kpa} кПа</td></tr>
    </table>

    <h2>2. Факторы среды</h2>
    <table>
      <thead><tr><th>Фактор</th><th>Значение</th><th>Статус</th><th>Примечание</th></tr></thead>
      <tbody>
        ${p.factors
          .map(
            (f) => `<tr>
              <td>${f.label}</td><td>${f.value}</td>
              <td>${{ norm: "Норма", attention: "Внимание", critical: "Критично" }[f.severity]}</td>
              <td>${f.note}</td>
            </tr>`
          )
          .join("")}
      </tbody>
    </table>

    <h2>3. Рекомендуемое решение</h2>
    <p><strong>${pick.label}</strong> — ${s.recommendation_reason}</p>
    <ul class="explanation">${pick.explanation.map((e) => `<li>${e}</li>`).join("")}</ul>

    <h2>4. Спецификация материалов (${pick.label})</h2>
    <table>
      <thead><tr><th>Элемент</th><th>Решение</th><th>Обоснование</th></tr></thead>
      <tbody>
        ${pick.materials
          .map((m) => `<tr><td>${m.element}</td><td>${m.choice}</td><td>${m.reason}</td></tr>`)
          .join("")}
      </tbody>
    </table>

    <h2>5. Сравнение сценариев</h2>
    <table>
      <thead>
        <tr><th>Показатель</th>${s.scenarios.map((x) => `<th>${x.label}</th>`).join("")}</tr>
      </thead>
      <tbody>
        <tr><td>Стоимость строительства, млн ₽</td>${s.scenarios.map((x) => `<td>${mln(x.construction_cost)}</td>`).join("")}</tr>
        <tr><td>Стоимость владения за ${s.horizon_years} лет, млн ₽</td>${s.scenarios.map((x) => `<td>${mln(x.lcc)}</td>`).join("")}</tr>
        <tr><td>Отопление, кВт·ч/год</td>${s.scenarios.map((x) => `<td>${num(x.annual_heating_kwh)}</td>`).join("")}</tr>
        <tr><td>U оболочки, Вт/(м²·К)</td>${s.scenarios.map((x) => `<td>${x.u_value}</td>`).join("")}</tr>
        <tr><td>Замены за период, млн ₽</td>${s.scenarios.map((x) => `<td>${mln(x.replacement_total)}</td>`).join("")}</tr>
        <tr><td>Класс энергоэффективности</td>${s.scenarios.map((x) => `<td>${x.energy_class}</td>`).join("")}</tr>
        <tr><td>В бюджет ${mln(s.budget)} млн ₽</td>${s.scenarios.map((x) => `<td>${x.fits_budget ? "да" : "нет"}</td>`).join("")}</tr>
      </tbody>
    </table>

    <h2>6. Окупаемость</h2>
    <ul class="explanation">${s.break_even.map((b) => `<li>${b.note}</li>`).join("")}</ul>

    <h2>7. График замен (${pick.label})</h2>
    ${
      pick.replacement_events.length
        ? `<table><thead><tr><th>Год</th><th>Компонент</th><th>Стоимость, млн ₽</th></tr></thead>
           <tbody>${pick.replacement_events
             .map((e) => `<tr><td>${e.year}</td><td>${e.component}</td><td>${mln(e.cost)}</td></tr>`)
             .join("")}</tbody></table>`
        : `<p style="color:var(--text-dim)">За рассматриваемый период замены компонентов не требуются.</p>`
    }

    <h2>8. Ограничения расчёта</h2>
    <ul class="explanation">
      <li>Климатические данные — архив Open-Meteo за 2023 год по координатам участка.</li>
      <li>Геология, сейсмика и уровень грунтовых вод в MVP не учитываются — требуется отчёт ИГИ.</li>
      <li>Стоимости материалов — модельные удельные показатели, не привязаны к региональной сметной базе.</li>
      <li>Документ носит характер поддержки принятия решений и не заменяет проект, выполненный лицензированным инженером.</li>
    </ul>
  `;
}

load();
