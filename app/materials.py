from __future__ import annotations

from app.models import MaterialSpec

TIERS = ["economy", "optimal", "premium"]
TIER_LABELS = {"economy": "Эконом", "optimal": "Оптимальный", "premium": "Премиум"}

LAMBDA_MINERAL_WOOL = 0.04
LAMBDA_PIR = 0.023
LAMBDA_XPS = 0.032

# Roof and floor requirements are stricter than walls, so their build-ups are
# specified separately rather than inheriting the wall insulation thickness.
TIER_ROOF_INSULATION_MM = {"economy": 200, "optimal": 250, "premium": 200}
TIER_FLOOR_INSULATION_MM = {"economy": 100, "optimal": 150, "premium": 200}
# Structural deck resistance (reinforced concrete slab plus screed).
DECK_R = 0.15

# Combined internal/external surface film resistance, m²·K/W.
SURFACE_RESISTANCE = 0.15
# Thermal resistance of the loadbearing layer itself: aerated concrete
# insulates, monolithic reinforced concrete effectively does not.
TIER_STRUCTURE_R = {"economy": 3.33, "optimal": 0.10, "premium": 0.10}

WIND_REINFORCEMENT_MS = 30.0
HUMIDITY_CORROSION_PCT = 65.0

# Ventilation heat recovery efficiency by tier.
TIER_HEAT_RECOVERY = {"economy": 0.0, "optimal": 0.65, "premium": 0.82}


def _insulation_thickness_mm(temp_min: float, tier: str) -> int:
    if temp_min <= -25:
        base = 200
    elif temp_min <= -15:
        base = 150
    else:
        base = 100
    bonus = {"economy": -20, "optimal": 0, "premium": 40}[tier]
    return max(50, base + bonus)


def _insulation_material(tier: str) -> tuple[str, float]:
    if tier == "premium":
        return "PIR-плита", LAMBDA_PIR
    return "Минеральная вата", LAMBDA_MINERAL_WOOL


def _wall_material(tier: str) -> str:
    return {
        "economy": "Газобетон D500",
        "optimal": "Монолитный железобетон",
        "premium": "Монолитный железобетон + натуральный камень на подсистеме",
    }[tier]


def _window(temp_min: float, tier: str) -> tuple[str, float]:
    """Glazing scales with both climate severity and tier budget.

    Returns the specification and its reduced thermal resistance in m²·K/W.

    These R values feed a normative verdict, so their provenance matters: they
    are typical manufacturer-declared figures for the given glazing unit, not
    values certified for a specific product. A real deployment must take them
    from the supplier's declaration for the window actually specified.
    """
    cold = temp_min <= -25
    if tier == "premium":
        return (
            ("Триплекс + тройной стеклопакет Low-E, заполнение аргоном", 0.85)
            if cold
            else ("Триплекс + тройной стеклопакет Low-E", 0.80)
        )
    if tier == "optimal":
        return (
            ("Тройной стеклопакет Low-E, аргон", 0.75)
            if cold
            else ("Двухкамерный стеклопакет Low-E, аргон", 0.60)
        )
    return (
        ("Двухкамерный стеклопакет Low-E", 0.55)
        if cold
        else ("Двухкамерный стеклопакет", 0.45)
    )


def _facade_spec(tier: str, reinforced: bool) -> str:
    base = {
        "economy": "Штукатурный фасад по утеплителю",
        "optimal": "Вентилируемый фасад, керамогранит",
        "premium": "Вентилируемый фасад, натуральный камень",
    }[tier]
    if reinforced:
        # A wet-plaster facade is not viable under high wind loads.
        if tier == "economy":
            return "Вентилируемый фасад, HPL-панели (усиленная подсистема)"
        return f"{base} (усиленная подсистема)"
    return base


def _roof_spec(tier: str) -> str:
    return {
        "economy": "Металлочерепица",
        "optimal": "ПВХ-мембрана",
        "premium": "Фальцевая кровля, медь",
    }[tier]


def _engineering_spec(tier: str) -> str:
    return {
        "economy": "Радиаторное отопление, естественная вентиляция",
        "optimal": "Радиаторное отопление + приточно-вытяжная установка с рекуперацией ε=0.65",
        "premium": "Тёплые полы + рекуперация ε=0.82 + тепловой насос",
    }[tier]


SHALLOW_STRIP = "shallow_strip"
PILE_RAFT = "pile_raft"
SLAB_PILE = "slab_pile"

FOUNDATION_LABELS = {
    SHALLOW_STRIP: "Мелкозаглублённый ленточный (МЗЛФ)",
    PILE_RAFT: "Свайно-ростверковый",
    SLAB_PILE: "Монолитная плита + сваи",
}

DEEP_FROST_M = 1.5


def foundation_kind(tier: str, frost_depth: float) -> str:
    """Structural kind rather than a label.

    Compliance keys off this value, so renaming a display string must not be
    able to change a normative verdict.
    """
    if tier == "premium":
        return SLAB_PILE
    if tier == "optimal" or frost_depth >= DEEP_FROST_M:
        return PILE_RAFT
    return SHALLOW_STRIP


def _foundation_spec(tier: str, frost_depth_m: float) -> str:
    return FOUNDATION_LABELS[foundation_kind(tier, frost_depth_m)]


def frost_depth_m(temp_min: float) -> float:
    """Rough frost penetration estimate from design winter temperature."""
    if temp_min <= -35:
        return 2.4
    if temp_min <= -25:
        return 1.8
    if temp_min <= -15:
        return 1.4
    if temp_min <= -5:
        return 0.9
    return 0.5


def _needs_wind_reinforcement(wind_max_ms: float | None) -> bool:
    return bool(wind_max_ms and wind_max_ms >= WIND_REINFORCEMENT_MS)


def _corrosion_class(humidity_mean_pct: float | None) -> str | None:
    if humidity_mean_pct and humidity_mean_pct >= HUMIDITY_CORROSION_PCT:
        return "XA2/XS1 (агрессивная влажная/солевая среда)"
    return None


def thermal_profile(climate: dict, tier: str) -> dict:
    """Thermal properties of the envelope, consumed by both LCC and compliance."""
    insulation_mm = _insulation_thickness_mm(climate["temp_min"], tier)
    insulation_name, lam = _insulation_material(tier)
    r_insulation = (insulation_mm / 1000) / lam
    r_structure = TIER_STRUCTURE_R[tier]
    window_spec, r_window = _window(climate["temp_min"], tier)

    roof_mm = TIER_ROOF_INSULATION_MM[tier]
    roof_lambda = LAMBDA_PIR if tier == "premium" else LAMBDA_MINERAL_WOOL
    r_roof = (roof_mm / 1000) / roof_lambda + DECK_R + SURFACE_RESISTANCE

    floor_mm = TIER_FLOOR_INSULATION_MM[tier]
    r_floor = (floor_mm / 1000) / LAMBDA_XPS + DECK_R + SURFACE_RESISTANCE

    return {
        "insulation_mm": insulation_mm,
        "insulation_name": insulation_name,
        "insulation_lambda": lam,
        "heat_recovery": TIER_HEAT_RECOVERY[tier],
        "r_structure": round(r_structure, 3),
        "r_insulation": round(r_insulation, 3),
        "r_wall": round(r_structure + r_insulation + SURFACE_RESISTANCE, 3),
        "r_window": r_window,
        "window_spec": window_spec,
        "roof_insulation_mm": roof_mm,
        "roof_insulation_name": "PIR-плита" if tier == "premium" else "Минеральная вата",
        "r_roof": round(r_roof, 3),
        "floor_insulation_mm": floor_mm,
        "r_floor": round(r_floor, 3),
    }


def build_scenario_materials(climate: dict, tier: str) -> tuple[list[MaterialSpec], list[str]]:
    temp_min = climate["temp_min"]
    wind_max_ms = climate.get("wind_max_ms")
    humidity = climate.get("humidity_mean_pct")

    insulation_mm = _insulation_thickness_mm(temp_min, tier)
    insulation_name, insulation_lambda = _insulation_material(tier)
    r_insulation = (insulation_mm / 1000) / insulation_lambda
    wall = _wall_material(tier)
    window, r_window = _window(temp_min, tier)
    reinforced = _needs_wind_reinforcement(wind_max_ms)
    corrosion = _corrosion_class(humidity)
    frost = frost_depth_m(temp_min)

    materials = [
        MaterialSpec(
            element="Фундамент",
            choice=_foundation_spec(tier, frost),
            reason=f"Расчётная глубина промерзания {frost:.1f} м при t_min={temp_min:.1f}°C",
        ),
        MaterialSpec(
            element="Стены",
            choice=wall,
            reason=f"Несущая конструкция под климатическую зону с минимумом {temp_min:.1f}°C",
        ),
        MaterialSpec(
            element="Утеплитель",
            choice=f"{insulation_name} {insulation_mm} мм",
            reason=f"Сопротивление теплопередаче слоя R={r_insulation:.1f} м²·К/Вт (λ={insulation_lambda})",
        ),
        MaterialSpec(
            element="Окна",
            choice=window,
            reason=f"Приведённое сопротивление теплопередаче R={r_window} м²·К/Вт при t_min={temp_min:.1f}°C",
        ),
        MaterialSpec(
            element="Фасад",
            choice=_facade_spec(tier, reinforced),
            reason=(
                f"Пиковая скорость ветра {wind_max_ms:.1f} м/с — требуется усиленное крепление"
                if reinforced
                else "Ветровая нагрузка в пределах стандартного крепления"
            ),
        ),
        MaterialSpec(
            element="Кровля",
            choice=_roof_spec(tier),
            reason=f"{climate.get('freeze_thaw_cycles', 0)} циклов замораживания-оттаивания в год определяют требования к морозостойкости покрытия",
        ),
        MaterialSpec(
            element="Инженерия",
            choice=_engineering_spec(tier),
            reason="Рекуперация напрямую снижает вентиляционные теплопотери — основную статью в холодном климате",
        ),
    ]
    if corrosion:
        materials.append(
            MaterialSpec(
                element="Защита от коррозии",
                choice=corrosion,
                reason=f"Средняя влажность {humidity:.0f}% — агрессивная среда, нужна дополнительная защита",
            )
        )

    explanation = [
        f"Температура зимой достигает {temp_min:.1f}°C.",
        f"Поэтому расчётный слой утеплителя — {insulation_mm} мм ({insulation_name}, R={r_insulation:.1f} м²·К/Вт).",
        f"{wall} обеспечивает несущие и теплотехнические характеристики.",
        f"Глубина промерзания {frost:.1f} м определяет тип фундамента: {_foundation_spec(tier, frost).lower()}.",
    ]
    if reinforced:
        explanation.append(f"Ветровая нагрузка (пик {wind_max_ms:.1f} м/с) требует усиленной подсистемы фасада.")
    if corrosion:
        explanation.append(f"Влажность {humidity:.0f}% — требуется защита класса {corrosion}.")

    return materials, explanation
