from app.materials import build_scenario_materials, frost_depth_m, thermal_profile

COLD = {"temp_min": -38.0, "temp_max": 32.0, "wind_max_ms": 36.0, "humidity_mean_pct": 55.0, "freeze_thaw_cycles": 70}
MODERATE = {"temp_min": -10.0, "temp_max": 30.0, "wind_max_ms": 11.0, "humidity_mean_pct": 50.0, "freeze_thaw_cycles": 40}
HUMID = {"temp_min": 2.0, "temp_max": 38.0, "wind_max_ms": 17.0, "humidity_mean_pct": 78.0, "freeze_thaw_cycles": 5}


def _choice(materials, element):
    return next(m for m in materials if m.element == element).choice


def _digits(text):
    return int("".join(c for c in text if c.isdigit()))


def test_cold_climate_uses_thick_insulation():
    materials, explanation = build_scenario_materials(COLD, "optimal")
    assert _digits(_choice(materials, "Утеплитель")) == 200
    assert any("-38" in e or "−38" in e for e in explanation)


def test_moderate_climate_uses_thinner_insulation():
    materials, _ = build_scenario_materials(MODERATE, "economy")
    assert _digits(_choice(materials, "Утеплитель")) < 150


def test_premium_tier_thicker_than_economy():
    eco, _ = build_scenario_materials(COLD, "economy")
    prem, _ = build_scenario_materials(COLD, "premium")
    assert _digits(_choice(prem, "Утеплитель")) > _digits(_choice(eco, "Утеплитель"))


def test_premium_uses_pir_not_mineral_wool():
    prem, _ = build_scenario_materials(COLD, "premium")
    assert "PIR" in _choice(prem, "Утеплитель")
    assert thermal_profile(COLD, "premium")["insulation_lambda"] < thermal_profile(COLD, "optimal")["insulation_lambda"]


def test_high_wind_triggers_facade_reinforcement():
    materials, _ = build_scenario_materials(COLD, "optimal")
    assert "усиленная подсистема" in _choice(materials, "Фасад").lower()


def test_high_wind_upgrades_economy_away_from_wet_plaster():
    materials, _ = build_scenario_materials(COLD, "economy")
    facade = _choice(materials, "Фасад")
    assert "штукатур" not in facade.lower()
    assert "вентилируемый" in facade.lower()


def test_low_wind_keeps_standard_facade():
    materials, _ = build_scenario_materials(MODERATE, "optimal")
    assert "усиленная" not in _choice(materials, "Фасад").lower()


def test_humid_climate_adds_corrosion_protection():
    materials, explanation = build_scenario_materials(HUMID, "optimal")
    assert any(m.element == "Защита от коррозии" for m in materials)
    assert any("влажност" in e.lower() for e in explanation)


def test_dry_climate_has_no_corrosion_entry():
    materials, _ = build_scenario_materials(MODERATE, "optimal")
    assert not any(m.element == "Защита от коррозии" for m in materials)


def test_tiers_produce_distinct_budget_driven_elements():
    """The comparison matrix must not collapse into identical rows."""
    picks = [build_scenario_materials(COLD, t)[0] for t in ("economy", "optimal", "premium")]
    for element in ("Окна", "Кровля", "Инженерия", "Стены"):
        choices = [_choice(m, element) for m in picks]
        assert len(set(choices)) == 3, f"{element} identical across tiers: {choices}"


def test_foundation_differentiates_when_climate_permits():
    """Deep frost legitimately forces economy up to a pile foundation; mild climate does not."""
    mild = [build_scenario_materials(HUMID, t)[0] for t in ("economy", "optimal", "premium")]
    assert len({_choice(m, "Фундамент") for m in mild}) == 3


def test_frost_depth_increases_with_cold():
    assert frost_depth_m(-38) > frost_depth_m(-20) > frost_depth_m(0)


def test_deep_frost_rules_out_shallow_foundation():
    cold, _ = build_scenario_materials(COLD, "economy")
    mild, _ = build_scenario_materials(HUMID, "economy")
    assert "МЗЛФ" not in _choice(cold, "Фундамент")
    assert "МЗЛФ" in _choice(mild, "Фундамент")


def test_heat_recovery_improves_with_tier():
    assert (
        thermal_profile(COLD, "premium")["heat_recovery"]
        > thermal_profile(COLD, "optimal")["heat_recovery"]
        > thermal_profile(COLD, "economy")["heat_recovery"]
    )
