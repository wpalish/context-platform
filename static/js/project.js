const submitBtn = document.getElementById("submit-btn");
const statusEl = document.getElementById("status");
const passportEl = document.getElementById("passport");
const toScenarios = document.getElementById("to-scenarios");

const SEVERITY_LABEL = { norm: "НОРМА", attention: "ВНИМАНИЕ", critical: "КРИТИЧНО" };

function setStatus(text, isError = false) {
  statusEl.style.display = text ? "block" : "none";
  statusEl.textContent = text;
  statusEl.className = isError ? "error" : "loading";
}

submitBtn.addEventListener("click", async () => {
  const payload = {
    name: document.getElementById("name").value,
    lat: parseFloat(document.getElementById("lat").value),
    lon: parseFloat(document.getElementById("lon").value),
    area_m2: parseFloat(document.getElementById("area").value),
    budget: parseFloat(document.getElementById("budget").value),
    service_life_years: parseInt(document.getElementById("service_life").value, 10),
  };

  submitBtn.disabled = true;
  setStatus("Создание проекта…");

  try {
    const projectResp = await fetch("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!projectResp.ok) throw new Error(`Ошибка создания проекта (${projectResp.status})`);
    const project = await projectResp.json();

    setStatus("Загрузка климатических данных…");
    const passportResp = await fetch(`/api/projects/${project.id}/passport`);
    if (!passportResp.ok) {
      const err = await passportResp.json().catch(() => ({}));
      throw new Error(err.detail || `Ошибка загрузки паспорта (${passportResp.status})`);
    }
    const passport = await passportResp.json();

    renderPassport(passport);
    toScenarios.href = `/scenarios.html?project_id=${project.id}`;
    setStatus("");
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    submitBtn.disabled = false;
  }
});

function renderPassport(passport) {
  document.getElementById("p-zone").textContent = passport.climate_zone_estimate;
  document.getElementById("p-hdd").textContent = `${Math.round(passport.heating_degree_days)} °C·сут`;
  document.getElementById("p-freeze").textContent = `${passport.freeze_thaw_cycles} циклов/год`;
  document.getElementById("p-frost").textContent = `${passport.frost_depth_m} м`;
  document.getElementById("p-wind").textContent = `${passport.wind_load_kpa} кПа`;
  document.getElementById("p-snow").textContent = `${passport.snow_load_kpa} кПа`;

  const factorsEl = document.getElementById("factors");
  factorsEl.innerHTML = "";
  passport.factors.forEach((f) => {
    const div = document.createElement("div");
    div.className = "factor";
    div.innerHTML = `
      <div class="severity ${f.severity}">${SEVERITY_LABEL[f.severity] || f.severity}</div>
      <div class="label">${f.label}</div>
      <div class="value">${f.value}</div>
      <div class="note">${f.note}</div>
    `;
    factorsEl.appendChild(div);
  });

  passportEl.style.display = "block";
  passportEl.scrollIntoView({ behavior: "smooth" });
}
