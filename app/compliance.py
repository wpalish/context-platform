"""Normative compliance checks.

Scope is deliberately narrow. A check is implemented only where the requirement
is a documented function of data this system actually computes. Everything that
depends on floor plans, sections or engineering surveys — fire safety, egress
widths, insolation, sanitary distances, accessibility — is reported as
NOT_EVALUATED rather than guessed, because a fabricated "соответствует" on a
life-safety requirement is worse than no answer at all.

Coefficient values reproduce the normalised thermal resistance table of
СП 50.13330 (Тепловая защита зданий). They are transcribed here for a
residential building and must be verified against the current edition before
any use beyond prototyping.
"""

from __future__ import annotations

from app.materials import DEEP_FROST_M, SHALLOW_STRIP, frost_depth_m
from app.models import ComplianceCheck

PASS = "pass"
FAIL = "fail"
NOT_EVALUATED = "not_evaluated"

SOURCE_THERMAL = "СП 50.13330 (Тепловая защита зданий)"
SOURCE_FOUNDATION = "СП 22.13330 (Основания зданий и сооружений)"
SOURCE_FIRE = "СП 1.13130 / СП 2.13130 (Пожарная безопасность)"
SOURCE_INSOLATION = "СанПиН 1.2.3685-21 (инсоляция)"
SOURCE_ACCESS = "СП 59.13330 (Доступность для МГН)"

# R_req = a * ГСОП + b, residential building.
THERMAL_COEFFS = {
    "wall": (0.00035, 1.4),
    "window": (0.00005, 0.3),
    "roof": (0.00050, 2.2),
    "floor": (0.00045, 1.9),
}


def required_resistance(element: str, gsop: float) -> float:
    """Normative minimum thermal resistance for an envelope element."""
    if element not in THERMAL_COEFFS:
        raise ValueError(f"Unknown envelope element: {element}")
    a, b = THERMAL_COEFFS[element]
    return round(a * gsop + b, 3)


def _thermal_check(
    code: str,
    title: str,
    element: str,
    actual: float,
    gsop: float,
    detail: str,
) -> ComplianceCheck:
    required = required_resistance(element, gsop)
    passed = actual >= required
    margin_pct = ((actual - required) / required) * 100 if required else 0.0

    return ComplianceCheck(
        code=code,
        title=title,
        source=SOURCE_THERMAL,
        status=PASS if passed else FAIL,
        requirement=f"R ≥ {required} м²·К/Вт при ГСОП {gsop:.0f} °C·сут",
        actual=f"R = {actual} м²·К/Вт",
        note=(
            f"{detail} Запас {margin_pct:+.0f}% к нормируемому значению."
            if passed
            else f"{detail} Недобор {abs(margin_pct):.0f}% — требуется увеличить сопротивление теплопередаче."
        ),
    )


def _foundation_check(kind: str, label: str, frost_depth: float) -> ComplianceCheck:
    """A shallow strip footing is not admissible below a deep frost line."""
    violates = kind == SHALLOW_STRIP and frost_depth >= DEEP_FROST_M
    foundation = label

    return ComplianceCheck(
        code="FND-01",
        title="Заложение фундамента относительно глубины промерзания",
        source=SOURCE_FOUNDATION,
        status=FAIL if violates else PASS,
        requirement=f"Тип фундамента должен учитывать промерзание {frost_depth:.1f} м",
        actual=foundation,
        note=(
            "Мелкозаглублённый фундамент при такой глубине промерзания недопустим без "
            "утепления грунта и дренажа."
            if violates
            else "Выбранный тип фундамента соответствует глубине промерзания площадки."
        ),
    )


def _not_evaluated(code: str, title: str, source: str, reason: str) -> ComplianceCheck:
    return ComplianceCheck(
        code=code,
        title=title,
        source=source,
        status=NOT_EVALUATED,
        requirement="—",
        actual="—",
        note=reason,
    )


def run_checks(climate: dict, thermal: dict, foundation_kind: str, foundation_label: str) -> list[ComplianceCheck]:
    """Compliance checklist for one scenario.

    Raises if ГСОП is absent: defaulting it would silently lower every thermal
    requirement and report an unchecked construction as compliant.
    """
    if climate.get("gsop") is None:
        raise ValueError("Climate summary has no ГСОП — cannot evaluate thermal requirements")
    gsop = climate["gsop"]

    checks = [
        _thermal_check(
            code="THR-01",
            title="Сопротивление теплопередаче наружных стен",
            element="wall",
            actual=thermal["r_wall"],
            gsop=gsop,
            detail=(
                f"Несущий слой R={thermal['r_structure']}, утеплитель "
                f"{thermal['insulation_name']} {thermal['insulation_mm']} мм R={thermal['r_insulation']}."
            ),
        ),
        _thermal_check(
            code="THR-02",
            title="Сопротивление теплопередаче светопрозрачных конструкций",
            element="window",
            actual=thermal["r_window"],
            gsop=gsop,
            detail=f"Принято остекление: {thermal['window_spec']}.",
        ),
        _thermal_check(
            code="THR-03",
            title="Сопротивление теплопередаче покрытия",
            element="roof",
            actual=thermal["r_roof"],
            gsop=gsop,
            detail=(
                f"Утепление покрытия: {thermal['roof_insulation_name']} "
                f"{thermal['roof_insulation_mm']} мм по несущему настилу."
            ),
        ),
        _thermal_check(
            code="THR-04",
            title="Сопротивление теплопередаче перекрытия по грунту",
            element="floor",
            actual=thermal["r_floor"],
            gsop=gsop,
            detail=f"Утепление пола: экструдированный пенополистирол {thermal['floor_insulation_mm']} мм.",
        ),
        _foundation_check(
            foundation_kind, foundation_label, frost_depth_m(climate["temp_min"])
        ),
        _not_evaluated(
            "FIR-01",
            "Эвакуационные пути и выходы",
            SOURCE_FIRE,
            "Требуются планировки этажей: ширина и протяжённость путей эвакуации из модели не выводятся.",
        ),
        _not_evaluated(
            "FIR-02",
            "Противопожарные разрывы между зданиями",
            SOURCE_FIRE,
            "Требуется генплан с соседней застройкой и степенями огнестойкости.",
        ),
        _not_evaluated(
            "SAN-01",
            "Продолжительность инсоляции помещений",
            SOURCE_INSOLATION,
            "Требуется ориентация здания, планировки и модель затенения окружающей застройкой.",
        ),
        _not_evaluated(
            "ACC-01",
            "Доступность для маломобильных групп населения",
            SOURCE_ACCESS,
            "Требуются планировки входных групп, уклоны пандусов и габариты лифтов.",
        ),
    ]
    return checks


def summarize(checks: list[ComplianceCheck]) -> dict:
    """Roll up a checklist.

    A clean run with unevaluated items is reported as `partial`, never `pass`:
    a consumer reading only the verdict must not conclude the design is
    compliant when most requirements were never examined.
    """
    passed = sum(1 for c in checks if c.status == PASS)
    failed = sum(1 for c in checks if c.status == FAIL)
    skipped = sum(1 for c in checks if c.status == NOT_EVALUATED)

    if failed:
        verdict = "fail"
    elif skipped:
        verdict = "partial"
    else:
        verdict = "pass"

    return {
        "passed": passed,
        "failed": failed,
        "not_evaluated": skipped,
        "total": len(checks),
        "verdict": verdict,
    }
