from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from app import db
from app.climate import (
    CLIMATE_SCHEMA_VERSION,
    fetch_climate,
    snow_load_kpa,
    wind_load_kpa,
)
from app.compliance import run_checks, summarize
from app.geometry import envelope_areas
from app.lcc import calculate_scenario_cost, find_break_even
from app.materials import (
    FOUNDATION_LABELS,
    TIER_LABELS,
    TIERS,
    build_scenario_materials,
    foundation_kind,
    frost_depth_m,
    thermal_profile,
)
from app.models import (
    BreakEven,
    ClimateFactor,
    ComplianceSummary,
    Passport,
    Project,
    ProjectCreate,
    Report,
    Scenario,
    ScenariosResponse,
)

STATIC_DIR = Path(__file__).parent.parent / "static"

app = FastAPI(title="КОНТЕКСТ API")
db.init_db()


def _load_project(project_id: int) -> dict:
    row = db.get_project(project_id)
    if not row:
        raise HTTPException(status_code=404, detail="Project not found")
    return row


def _load_climate(project_id: int, lat: float, lon: float) -> dict:
    cached = db.get_cached_climate(project_id)
    # A payload written by an older schema lacks fields the compliance checks
    # depend on, so it is refetched rather than read with defaults.
    if cached and cached.get("schema_version") == CLIMATE_SCHEMA_VERSION:
        return cached
    try:
        climate = fetch_climate(lat, lon)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Climate data unavailable: {exc}") from exc
    db.save_climate(project_id, climate)
    return climate


def _estimate_climate_zone(temp_min: float) -> str:
    if temp_min <= -35:
        return "I (особо холодный, по СП 131.13330)"
    if temp_min <= -25:
        return "II (холодный)"
    if temp_min <= -15:
        return "III (умеренно-холодный)"
    return "IV (умеренный/тёплый)"


def _build_factors(climate: dict) -> list[ClimateFactor]:
    factors = [
        ClimateFactor(
            key="temperature",
            label="Температура",
            value=f"{climate['temp_min']:.0f} … {climate['temp_max']:.0f} °C",
            severity="attention" if climate["temp_min"] <= -20 else "norm",
            note=f"{climate['freeze_thaw_cycles']} циклов замораживания-оттаивания в год",
        ),
        ClimateFactor(
            key="gsop",
            label="ГСОП",
            value=f"{climate.get('gsop', 0):.0f} °C·сут",
            severity="attention" if climate.get("gsop", 0) >= 6000 else "norm",
            note=(
                f"Отопительный период {climate.get('heating_period_days', 0)} сут "
                f"при средней {climate.get('heating_period_mean_temp')}°C — "
                "определяет нормируемое сопротивление теплопередаче"
            ),
        ),
    ]
    if climate.get("wind_max_ms"):
        wind_ms = climate["wind_max_ms"]
        factors.append(
            ClimateFactor(
                key="wind",
                label="Ветровая нагрузка",
                value=f"{wind_ms:.1f} м/с",
                severity="critical" if wind_ms >= 30 else "norm",
                note=f"Динамическое давление {wind_load_kpa(wind_ms)} кПа",
            )
        )
    if climate.get("humidity_mean_pct"):
        factors.append(
            ClimateFactor(
                key="humidity",
                label="Влажность",
                value=f"{climate['humidity_mean_pct']:.0f}% ср.год",
                severity="critical" if climate["humidity_mean_pct"] >= 65 else "norm",
                note="Средняя относительная влажность за год",
            )
        )
    if climate.get("precip_annual_mm"):
        factors.append(
            ClimateFactor(
                key="precipitation",
                label="Осадки",
                value=f"{climate['precip_annual_mm']:.0f} мм/год",
                severity="norm",
                note=f"Из них {climate.get('winter_precip_mm', 0):.0f} мм при отрицательных температурах",
            )
        )
    return factors


def _build_passport(row: dict, climate: dict) -> Passport:
    return Passport(
        project=Project(**row),
        climate_zone_estimate=_estimate_climate_zone(climate["temp_min"]),
        freeze_thaw_cycles=climate["freeze_thaw_cycles"],
        heating_degree_days=climate["heating_degree_days"],
        gsop=climate.get("gsop", 0.0),
        heating_period_days=climate.get("heating_period_days", 0),
        heating_period_mean_temp=climate.get("heating_period_mean_temp"),
        frost_depth_m=frost_depth_m(climate["temp_min"]),
        wind_load_kpa=wind_load_kpa(climate.get("wind_max_ms")),
        snow_load_kpa=snow_load_kpa(climate.get("winter_precip_mm", 0.0)),
        factors=_build_factors(climate),
    )


def _build_scenarios(row: dict, climate: dict) -> ScenariosResponse:
    horizon = row["service_life_years"]
    budget = row["budget"]
    areas = envelope_areas(row["area_m2"], row["floors"])
    scenarios: list[Scenario] = []

    for tier in TIERS:
        materials, explanation = build_scenario_materials(climate, tier)
        thermal = thermal_profile(climate, tier)
        cost = calculate_scenario_cost(
            tier=tier,
            area_m2=row["area_m2"],
            horizon_years=horizon,
            areas=areas,
            thermal=thermal,
            hdd=climate["heating_degree_days"],
        )
        fits_budget = cost["construction_cost"] <= budget

        kind = foundation_kind(tier, frost_depth_m(climate["temp_min"]))
        checks = run_checks(climate, thermal, kind, FOUNDATION_LABELS[kind])
        explanation.append(
            f"Годовое потребление на отопление — {cost['annual_heating_kwh']:,.0f} кВт·ч "
            f"(U={cost['u_value']} Вт/(м²·К))".replace(",", " ")
        )
        scenarios.append(
            Scenario(
                tier=tier,
                label=TIER_LABELS[tier],
                horizon_years=horizon,
                fits_budget=fits_budget,
                materials=materials,
                explanation=explanation,
                compliance=checks,
                compliance_summary=ComplianceSummary(**summarize(checks)),
                **{
                    k: cost[k]
                    for k in (
                        "construction_cost",
                        "annual_heating_cost",
                        "annual_heating_kwh",
                        "annual_maintenance_cost",
                        "replacement_total",
                        "lcc",
                        "u_value",
                        "energy_class",
                        "breakdown",
                        "replacement_events",
                        "cumulative",
                    )
                },
            )
        )

    recommended, reason = _recommend(scenarios, budget, horizon)
    return ScenariosResponse(
        project_id=row["id"],
        horizon_years=horizon,
        budget=budget,
        recommended_tier=recommended,
        recommendation_reason=reason,
        scenarios=scenarios,
        break_even=_break_even_pairs(scenarios, horizon),
    )


def _recommend(scenarios: list[Scenario], budget: float, horizon: int) -> tuple[str, str]:
    """Cheapest to own among scenarios that are both compliant and affordable.

    Compliance filters before cost: recommending a design that violates a
    thermal requirement because it is cheap would invert the point of the tool.
    """
    compliant = [s for s in scenarios if s.compliance_summary.failed == 0]
    affordable = [s for s in compliant if s.fits_budget]

    if affordable:
        best = min(affordable, key=lambda s: s.lcc)
        return best.tier, (
            f"Наименьшая стоимость владения за {horizon} лет ({best.lcc / 1e6:.0f} млн ₽) "
            f"среди сценариев, которые проходят проверенные нормативы и укладываются "
            f"в бюджет {budget / 1e6:.0f} млн ₽."
        )

    if compliant:
        best = min(compliant, key=lambda s: s.lcc)
        cheapest = min(compliant, key=lambda s: s.construction_cost)
        return best.tier, (
            f"Ни один нормативно проходящий сценарий не укладывается в бюджет "
            f"{budget / 1e6:.0f} млн ₽ — минимум {cheapest.construction_cost / 1e6:.0f} млн ₽ "
            f"на строительство. Бюджет требует пересмотра."
        )

    best = min(scenarios, key=lambda s: s.lcc)
    return best.tier, (
        "Ни один сценарий не проходит проверенные нормативы — показан вариант с наименьшей "
        "стоимостью владения, но его конструкции требуют доработки до нормативных требований."
    )


def _break_even_pairs(scenarios: list[Scenario], horizon: int) -> list[BreakEven]:
    """Compare each pricier scenario against the cheapest one to build."""
    ordered = sorted(scenarios, key=lambda s: s.construction_cost)
    base = ordered[0]
    pairs = []
    for other in ordered[1:]:
        base_series = [p.model_dump() for p in base.cumulative]
        other_series = [p.model_dump() for p in other.cumulative]
        year = find_break_even(base_series, other_series)
        pairs.append(
            BreakEven(
                cheaper_tier=base.tier,
                pricier_tier=other.tier,
                year=year,
                note=(
                    f"«{other.label}» окупается относительно «{base.label}» на {year}-й год."
                    if year
                    else f"«{other.label}» не окупается относительно «{base.label}» за {horizon} лет — "
                    f"разница в стоимости строительства не компенсируется экономией на эксплуатации."
                ),
            )
        )
    return pairs


@app.post("/api/projects", response_model=Project)
def create_project(payload: ProjectCreate) -> Project:
    project_id = db.insert_project(payload.model_dump())
    return Project(id=project_id, **payload.model_dump())


@app.get("/api/projects", response_model=list[Project])
def get_projects() -> list[Project]:
    return [Project(**row) for row in db.list_projects()]


@app.get("/api/projects/{project_id}/passport", response_model=Passport)
def get_passport(project_id: int) -> Passport:
    row = _load_project(project_id)
    climate = _load_climate(project_id, row["lat"], row["lon"])
    return _build_passport(row, climate)


@app.post("/api/projects/{project_id}/scenarios", response_model=ScenariosResponse)
def generate_scenarios(project_id: int) -> ScenariosResponse:
    row = _load_project(project_id)
    climate = _load_climate(project_id, row["lat"], row["lon"])
    return _build_scenarios(row, climate)


@app.get("/api/projects/{project_id}/report", response_model=Report)
def get_report(project_id: int) -> Report:
    row = _load_project(project_id)
    climate = _load_climate(project_id, row["lat"], row["lon"])
    return Report(
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        passport=_build_passport(row, climate),
        scenarios=_build_scenarios(row, climate),
    )


class RevalidatingStaticFiles(StaticFiles):
    """Assets are not fingerprinted, so a filename alone cannot signal a change.

    Without this a browser keeps running the previously cached script after a
    deploy — the page loads, no error appears, and the behaviour is silently
    stale. Revalidation costs one conditional request per asset.
    """

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response


app.mount("/", RevalidatingStaticFiles(directory=STATIC_DIR, html=True), name="static")
