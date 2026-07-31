from __future__ import annotations

from dataclasses import dataclass

ENERGY_PRICE_RUB_PER_KWH = 3.0
AIR_CHANGES_PER_HOUR = 0.5
VENT_HEAT_CAPACITY = 0.34  # Wh/(m3*K) for air

TIER_ENERGY_CLASS = {"economy": "C", "optimal": "B", "premium": "A+"}
# Annual upkeep per m2 of floor area — cheaper envelopes need more attention.
TIER_MAINTENANCE_RUB_M2_YEAR = {"economy": 550.0, "optimal": 380.0, "premium": 300.0}


@dataclass(frozen=True)
class Component:
    key: str
    label: str
    cost_per_m2: float
    life_years: int


TIER_COMPONENTS: dict[str, list[Component]] = {
    "economy": [
        Component("structure", "Несущие конструкции", 18_000, 50),
        Component("insulation", "Утеплитель", 1_200, 30),
        Component("facade", "Фасад", 3_500, 15),
        Component("windows", "Окна", 4_500, 20),
        Component("roof", "Кровля", 2_500, 25),
        Component("engineering", "Инженерные системы", 6_000, 20),
        Component("finishing", "Отделка", 9_000, 25),
    ],
    "optimal": [
        Component("structure", "Несущие конструкции", 26_000, 75),
        Component("insulation", "Утеплитель", 1_800, 40),
        Component("facade", "Фасад", 6_000, 30),
        Component("windows", "Окна", 7_000, 30),
        Component("roof", "Кровля", 3_500, 25),
        Component("engineering", "Инженерные системы", 9_500, 25),
        Component("finishing", "Отделка", 8_000, 25),
    ],
    "premium": [
        Component("structure", "Несущие конструкции", 28_000, 100),
        Component("insulation", "Утеплитель", 3_500, 50),
        Component("facade", "Фасад", 18_000, 60),
        Component("windows", "Окна", 12_000, 40),
        Component("roof", "Кровля", 9_000, 75),
        Component("engineering", "Инженерные системы", 16_000, 30),
        Component("finishing", "Отделка", 12_000, 30),
    ],
}


def envelope_u_value(r_wall: float) -> float:
    """Heat transfer coefficient of the wall build-up, W/(m²·K)."""
    if r_wall <= 0:
        raise ValueError("Wall thermal resistance must be positive")
    return 1 / r_wall


def transmission_heat_loss_coefficient(areas: dict, thermal: dict) -> float:
    """Σ(A·U) over the envelope, W/K.

    Elements are summed separately because glazing is roughly an order of
    magnitude less resistant than the wall it sits in; averaging them into a
    single wall U understates losses badly.
    """
    pairs = (
        ("wall_m2", "r_wall"),
        ("window_m2", "r_window"),
        ("roof_m2", "r_roof"),
        ("floor_m2", "r_floor"),
    )
    total = 0.0
    for area_key, r_key in pairs:
        r_value = thermal[r_key]
        if r_value <= 0:
            raise ValueError(f"{r_key} must be positive")
        total += areas[area_key] / r_value
    return total


def annual_heating_kwh(areas: dict, thermal: dict, hdd: float, heat_recovery: float) -> float:
    """Transmission losses through the envelope plus ventilation losses."""
    q_transmission = transmission_heat_loss_coefficient(areas, thermal) * hdd * 24 / 1000

    q_ventilation = (
        VENT_HEAT_CAPACITY
        * AIR_CHANGES_PER_HOUR
        * areas["volume_m3"]
        * hdd
        * 24
        / 1000
        * (1 - heat_recovery)
    )
    return q_transmission + q_ventilation


def construction_cost(tier: str, area_m2: float) -> float:
    return sum(c.cost_per_m2 for c in TIER_COMPONENTS[tier]) * area_m2


def replacement_events(tier: str, area_m2: float, horizon_years: int) -> list[dict]:
    """Component replacements that fall strictly inside the analysis horizon."""
    events = []
    for comp in TIER_COMPONENTS[tier]:
        year = comp.life_years
        while year < horizon_years:
            events.append(
                {
                    "year": year,
                    "component": comp.label,
                    "cost": comp.cost_per_m2 * area_m2,
                }
            )
            year += comp.life_years
    return sorted(events, key=lambda e: e["year"])


def calculate_scenario_cost(
    tier: str,
    area_m2: float,
    horizon_years: int,
    areas: dict,
    thermal: dict,
    hdd: float,
) -> dict:
    u_value = envelope_u_value(thermal["r_wall"])
    heating_kwh = annual_heating_kwh(areas, thermal, hdd, thermal["heat_recovery"])
    annual_heating_cost = heating_kwh * ENERGY_PRICE_RUB_PER_KWH
    annual_maintenance_cost = TIER_MAINTENANCE_RUB_M2_YEAR[tier] * area_m2

    capex = construction_cost(tier, area_m2)
    events = replacement_events(tier, area_m2, horizon_years)
    replacement_total = sum(e["cost"] for e in events)

    cumulative = []
    running = capex
    cumulative.append({"year": 0, "value": round(running)})
    for year in range(1, horizon_years + 1):
        running += annual_heating_cost + annual_maintenance_cost
        running += sum(e["cost"] for e in events if e["year"] == year)
        cumulative.append({"year": year, "value": round(running)})

    return {
        "construction_cost": round(capex),
        "annual_heating_cost": round(annual_heating_cost),
        "annual_heating_kwh": round(heating_kwh),
        "annual_maintenance_cost": round(annual_maintenance_cost),
        "replacement_total": round(replacement_total),
        "replacement_events": events,
        "lcc": round(running),
        "u_value": round(u_value, 3),
        "energy_class": TIER_ENERGY_CLASS[tier],
        "cumulative": cumulative,
        "breakdown": [
            {
                "key": c.key,
                "label": c.label,
                "cost": round(c.cost_per_m2 * area_m2),
                "life_years": c.life_years,
            }
            for c in TIER_COMPONENTS[tier]
        ],
    }


def find_break_even(series_a: list[dict], series_b: list[dict]) -> int | None:
    """Year from which the pricier option B stays cheaper than A for the rest of the horizon.

    Replacement cycles make both curves step upward in lumps, so the curves can
    cross back and forth. Only a crossing that holds until the end of the horizon
    counts as payback — a transient one would overstate the case for B.
    """
    if not series_a or not series_b or series_a[0]["value"] >= series_b[0]["value"]:
        return None

    crossing = None
    for point_a, point_b in reversed(list(zip(series_a, series_b))):
        if point_a["value"] >= point_b["value"]:
            crossing = point_a["year"]
        else:
            break
    return crossing
