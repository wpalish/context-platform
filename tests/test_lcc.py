import pytest

from app.lcc import (
    annual_heating_kwh,
    calculate_scenario_cost,
    construction_cost,
    envelope_u_value,
    find_break_even,
    transmission_heat_loss_coefficient,
    replacement_events,
)

ASTANA_HDD = 6000.0
AREA = 1840.0


from app.geometry import envelope_areas
from app.materials import thermal_profile

FLOORS = 4
AREAS = envelope_areas(AREA, FLOORS)
ASTANA_CLIMATE = {"temp_min": -33.4, "wind_max_ms": 14.7, "humidity_mean_pct": 65.0}


def _thermal(tier):
    return thermal_profile(ASTANA_CLIMATE, tier)


def _cost(tier, years=30, hdd=ASTANA_HDD):
    return calculate_scenario_cost(tier, AREA, years, AREAS, _thermal(tier), hdd)


def test_premium_construction_cost_higher_than_economy():
    assert construction_cost("premium", AREA) > construction_cost("optimal", AREA) > construction_cost("economy", AREA)


def test_higher_resistance_lowers_u_value():
    assert envelope_u_value(8.0) < envelope_u_value(3.0)


def test_zero_resistance_is_rejected():
    with pytest.raises(ValueError):
        envelope_u_value(0)


def test_heat_recovery_reduces_heating_demand():
    thermal = _thermal("optimal")
    without = annual_heating_kwh(AREAS, thermal, ASTANA_HDD, heat_recovery=0.0)
    with_recovery = annual_heating_kwh(AREAS, thermal, ASTANA_HDD, heat_recovery=0.82)
    assert with_recovery < without


def test_colder_climate_needs_more_heating():
    thermal = _thermal("optimal")
    mild = annual_heating_kwh(AREAS, thermal, 2000, 0.0)
    harsh = annual_heating_kwh(AREAS, thermal, 6000, 0.0)
    assert harsh > mild * 2.5


def test_glazing_dominates_transmission_losses_in_economy_tier():
    """Windows are an order of magnitude less resistant than the wall around
    them, so they must not be averaged into a single envelope U."""
    thermal = _thermal("economy")
    window_au = AREAS["window_m2"] / thermal["r_window"]
    wall_au = AREAS["wall_m2"] / thermal["r_wall"]
    assert window_au > wall_au


def test_transmission_coefficient_rejects_non_positive_resistance():
    thermal = dict(_thermal("optimal"))
    thermal["r_roof"] = 0
    with pytest.raises(ValueError, match="r_roof"):
        transmission_heat_loss_coefficient(AREAS, thermal)


def test_premium_has_lowest_running_costs():
    eco = _cost("economy")
    prem = _cost("premium")
    assert prem["annual_heating_cost"] < eco["annual_heating_cost"]
    assert prem["annual_maintenance_cost"] < eco["annual_maintenance_cost"]
    assert prem["energy_class"] == "A+"


def test_economy_needs_more_replacements_within_horizon():
    eco = replacement_events("economy", AREA, 30)
    prem = replacement_events("premium", AREA, 30)
    assert len(eco) > len(prem)


def test_replacement_exactly_at_horizon_is_excluded():
    """A component dying in the final year is not a cost the owner incurs."""
    events = replacement_events("economy", AREA, 15)
    assert all(e["year"] < 15 for e in events)


def test_cumulative_series_is_monotonic_and_starts_at_capex():
    result = _cost("optimal")
    series = result["cumulative"]
    assert series[0]["value"] == result["construction_cost"]
    assert series[-1]["year"] == 30
    assert result["lcc"] == series[-1]["value"]
    values = [p["value"] for p in series]
    assert values == sorted(values)


def test_lcc_exceeds_construction_cost():
    result = _cost("optimal")
    assert result["lcc"] > result["construction_cost"]


def test_cost_scales_linearly_with_area():
    assert construction_cost("optimal", 2000) == construction_cost("optimal", 1000) * 2


def test_longer_horizon_raises_lcc():
    short = _cost("optimal", years=10)
    long = _cost("optimal", years=50)
    assert long["lcc"] > short["lcc"]


def test_break_even_detects_crossing():
    cheap = [{"year": y, "value": 100 + 10 * y} for y in range(0, 31)]
    pricey = [{"year": y, "value": 200 + 2 * y} for y in range(0, 31)]
    assert find_break_even(cheap, pricey) == 13


def test_break_even_returns_none_when_curves_never_cross():
    cheap = [{"year": y, "value": 100 + y} for y in range(0, 31)]
    pricey = [{"year": y, "value": 500 + y} for y in range(0, 31)]
    assert find_break_even(cheap, pricey) is None


def test_transient_crossing_is_not_break_even():
    """A replacement spike that briefly lifts A above B is not payback."""
    cheap = [{"year": y, "value": 100 + y} for y in range(0, 31)]
    cheap[10]["value"] = 900  # one-off replacement spike
    pricey = [{"year": y, "value": 500 + y} for y in range(0, 31)]
    assert find_break_even(cheap, pricey) is None


def test_break_even_returns_start_of_sustained_crossing():
    cheap = [{"year": y, "value": 100 + 40 * y} for y in range(0, 11)]
    pricey = [{"year": y, "value": 400 + 5 * y} for y in range(0, 11)]
    year = find_break_even(cheap, pricey)
    assert year is not None
    assert all(cheap[y]["value"] >= pricey[y]["value"] for y in range(year, 11))
    assert cheap[year - 1]["value"] < pricey[year - 1]["value"]


def test_break_even_requires_cheaper_start():
    a = [{"year": y, "value": 500} for y in range(0, 5)]
    b = [{"year": y, "value": 100} for y in range(0, 5)]
    assert find_break_even(a, b) is None
