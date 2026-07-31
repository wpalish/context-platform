const form = document.getElementById("project-form");
const submitBtn = document.getElementById("submit-btn");
const statusEl = document.getElementById("status");
const passportEl = document.getElementById("passport");
const toScenarios = document.getElementById("to-scenarios");

const SEVERITY_LABEL = { norm: "Норма", attention: "Внимание", critical: "Критично" };

const num = (n) => new Intl.NumberFormat("ru-RU").format(Math.round(n));

function setStatus(text, isError = false) {
  statusEl.hidden = !text;
  statusEl.textContent = text;
  statusEl.className = isError ? "status error" : "status";
}

/** Split "14.7 м/с" into value + unit so the unit can be de-emphasised. */
function withUnit(value, unit) {
  return `${value}<span class="unit">${unit}</span>`;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const payload = {
    name: document.getElementById("name").value.trim() || "Без названия",
    lat: parseFloat(document.getElementById("lat").value),
    lon: parseFloat(document.getElementById("lon").value),
    area_m2: parseFloat(document.getElementById("area").value),
    floors: parseInt(document.getElementById("floors").value, 10),
    budget: parseFloat(document.getElementById("budget").value),
    service_life_years: parseInt(document.getElementById("service_life").value, 10),
  };

  const invalid = Object.entries(payload).find(
    ([, v]) => typeof v === "number" && !Number.isFinite(v)
  );
  if (invalid) {
    setStatus("Проверьте числовые поля — есть незаполненные значения.", true);
    return;
  }

  submitBtn.disabled = true;
  setStatus("Создание проекта…");

  try {
    const projectResp = await fetch("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!projectResp.ok) throw new Error(`Не удалось создать проект (${projectResp.status})`);
    const project = await projectResp.json();

    setStatus("Загрузка климатических данных…");
    const passportResp = await fetch(`/api/projects/${project.id}/passport`);
    if (!passportResp.ok) {
      const err = await passportResp.json().catch(() => ({}));
      throw new Error(err.detail || `Не удалось собрать паспорт (${passportResp.status})`);
    }

    renderPassport(await passportResp.json());
    toScenarios.href = `/scenarios.html?project_id=${project.id}`;
    setStatus("");
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    submitBtn.disabled = false;
  }
});

function renderPassport(passport) {
  const p = passport.project;
  document.getElementById("passport-sub").textContent =
    `«${p.name}» · ${p.lat.toFixed(4)}, ${p.lon.toFixed(4)} · ${num(p.area_m2)} м² · ${p.floors} эт. · горизонт ${p.service_life_years} лет`;

  document.getElementById("p-zone").textContent = passport.climate_zone_estimate;
  document.getElementById("p-hdd").innerHTML = withUnit(num(passport.heating_degree_days), " °C·сут");
  document.getElementById("p-freeze").innerHTML = withUnit(passport.freeze_thaw_cycles, " циклов/год");
  document.getElementById("p-frost").innerHTML = withUnit(passport.frost_depth_m, " м");
  document.getElementById("p-wind").innerHTML = withUnit(passport.wind_load_kpa, " кПа");
  document.getElementById("p-snow").innerHTML = withUnit(passport.snow_load_kpa, " кПа");

  document.getElementById("factors").innerHTML = passport.factors
    .map(
      (f) => `
      <article class="factor" data-severity="${f.severity}">
        <span class="badge ${f.severity}">${SEVERITY_LABEL[f.severity] || f.severity}</span>
        <span class="label">${f.label}</span>
        <span class="value">${f.value}</span>
        <p class="note">${f.note}</p>
      </article>`
    )
    .join("");

  passportEl.hidden = false;
  passportEl.scrollIntoView({ behavior: "smooth", block: "start" });
}
