const statusEl = document.getElementById("status");
const listEl = document.getElementById("list");

const num = (n) => new Intl.NumberFormat("ru-RU").format(Math.round(n));
const mln = (n) => (n / 1e6).toFixed(1);

async function load() {
  try {
    const resp = await fetch("/api/projects");
    if (!resp.ok) throw new Error(`Не удалось загрузить список (${resp.status})`);
    const projects = await resp.json();

    if (!projects.length) {
      statusEl.textContent = "Проектов пока нет — создайте первый.";
      statusEl.className = "status";
      return;
    }

    listEl.innerHTML = `
      <table>
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Название</th>
            <th scope="col">Координаты</th>
            <th scope="col" class="num">Площадь, м²</th>
            <th scope="col" class="num">Этажей</th>
            <th scope="col" class="num">Бюджет, млн ₽</th>
            <th scope="col" class="num">Срок, лет</th>
            <th scope="col">Расчёты</th>
          </tr>
        </thead>
        <tbody>
          ${projects
            .map(
              (p) => `
            <tr>
              <td class="num mono">${p.id}</td>
              <td><span class="row-label">${escapeHtml(p.name)}</span></td>
              <td class="mono">${p.lat.toFixed(4)}, ${p.lon.toFixed(4)}</td>
              <td class="num mono">${num(p.area_m2)}</td>
              <td class="num mono">${p.floors}</td>
              <td class="num mono">${mln(p.budget)}</td>
              <td class="num mono">${p.service_life_years}</td>
              <td>
                <a href="/scenarios.html?project_id=${p.id}">Сценарии</a> ·
                <a href="/report.html?project_id=${p.id}">Записка</a>
              </td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;

    statusEl.hidden = true;
    listEl.hidden = false;
  } catch (err) {
    statusEl.textContent = err.message;
    statusEl.className = "status error";
  }
}

/** Project names are user input and land in innerHTML. */
function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

load();
