from __future__ import annotations

from app.models import MaterialSpec

TIERS = ["economy", "optimal", "premium"]
TIER_LABELS = {"economy": "Эконом", "optimal": "Оптимальный", "premium": "Премиум"}

LAMBDA_MINERAL_WOOL = 0.04
LAMBDA_PIR = 0.023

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


def _window_spec(temp_min: float, tier: str) -> str:
    """Glazing scales with both climate severity and tier budget."""
    cold = temp_min <= -25
    if tier == "premium":
        return "Триплекс + тройной стеклопакет Low-E, заполнение аргоном" if cold else "Триплекс + тройной стеклопакет Low-E"
    if tier == "optimal":
        return "Тройной стеклопакет Low-E, аргон" if cold else "Двухкамерный стеклопакет Low-E, аргон"
    return "Двухкамерный стеклопакет Low-E" if cold else "Двухкамерный стеклопакет"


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


def _foundation_spec(tier: str, frost_depth_m: float) -> str:
    deep = frost_depth_m >= 1.5
    if tier == "economy":
        return "Свайно-ростверковый" if deep else "Мелкозаглублённый ленточный (МЗЛФ)"
    if tier == "optimal":
        return "Свайно-ростверковый"
    return "Монолитная плита + сваи"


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
    """Thermal inputs the LCC model needs, derived from climate and tier."""
    insulation_mm = _insulation_thickness_mm(climate["temp_min"], tier)
    _, lam = _insulation_material(tier)
    return {
        "insulation_mm": insulation_mm,
        "insulation_lambda": lam,
        "heat_recovery": TIER_HEAT_RECOVERY[tier],
    }


def build_scenario_materials(climate: dict, tier: str) -> tuple[list[MaterialSpec], list[str]]:
    temp_min = climate["temp_min"]
    wind_max_ms = climate.get("wind_max_ms")
    humidity = climate.get("humidity_mean_pct")

    insulation_mm = _insulation_thickness_mm(temp_min, tier)
    insulation_name, insulation_lambda = _insulation_material(tier)
    r_insulation = (insulation_mm / 1000) / insulation_lambda
    wall = _wall_material(tier)
    window = _window_spec(temp_min, tier)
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
            reason="Подбор по минимальной температуре и целевому классу энергоэффективности",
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
