import pytest

from app.compliance import (
    FAIL,
    NOT_EVALUATED,
    PASS,
    required_resistance,
    run_checks,
    summarize,
)
from app.materials import (
    FOUNDATION_LABELS,
    SHALLOW_STRIP,
    foundation_kind,
    frost_depth_m,
    thermal_profile,
)

ASTANA = {
    "temp_min": -33.4,
    "temp_max": 37.0,
    "wind_max_ms": 14.7,
    "humidity_mean_pct": 65.0,
    "freeze_thaw_cycles": 77,
    "gsop": 5940.0,
}
SOCHI = {
    "temp_min": 2.0,
    "temp_max": 38.0,
    "wind_max_ms": 14.1,
    "humidity_mean_pct": 77.0,
    "freeze_thaw_cycles": 15,
    "gsop": 1300.0,
}


def _checks(climate, tier):
    thermal = thermal_profile(climate, tier)
    kind = foundation_kind(tier, frost_depth_m(climate["temp_min"]))
    return {
        c.code: c
        for c in run_checks(climate, thermal, kind, FOUNDATION_LABELS[kind])
    }


# --- normative formula ----------------------------------------------------


def test_required_resistance_grows_with_gsop():
    assert required_resistance("wall", 6000) > required_resistance("wall", 2000)


def test_wall_requirement_matches_published_value_for_cold_climate():
    # R = 0.00035 * 5940 + 1.4
    assert required_resistance("wall", 5940) == pytest.approx(3.479, abs=0.001)


def test_roof_requirement_is_stricter_than_wall():
    assert required_resistance("roof", 5940) > required_resistance("wall", 5940)


def test_unknown_element_is_rejected():
    with pytest.raises(ValueError):
        required_resistance("door", 5000)


# --- thermal checks -------------------------------------------------------


def test_wall_check_passes_for_all_tiers_in_cold_climate():
    for tier in ("economy", "optimal", "premium"):
        assert _checks(ASTANA, tier)["THR-01"].status == PASS


def test_economy_glazing_fails_thermal_requirement_in_cold_climate():
    """Double glazing does not meet the window requirement at high ГСОП."""
    assert _checks(ASTANA, "economy")["THR-02"].status == FAIL


def test_premium_glazing_passes_in_cold_climate():
    assert _checks(ASTANA, "premium")["THR-02"].status == PASS


def test_economy_glazing_passes_in_mild_climate():
    """The same construction is compliant where the requirement is lower."""
    assert _checks(SOCHI, "economy")["THR-02"].status == PASS


def test_failed_check_explains_the_shortfall():
    check = _checks(ASTANA, "economy")["THR-02"]
    assert "Недобор" in check.note
    assert "R ≥" in check.requirement


def test_passed_check_reports_margin():
    check = _checks(ASTANA, "premium")["THR-01"]
    assert "Запас" in check.note


# --- foundation -----------------------------------------------------------


def test_foundation_check_passes_when_pile_used_for_deep_frost():
    assert _checks(ASTANA, "economy")["FND-01"].status == PASS


def test_foundation_check_passes_for_shallow_footing_in_mild_climate():
    assert _checks(SOCHI, "economy")["FND-01"].status == PASS


def test_shallow_footing_under_deep_frost_is_flagged():
    """The failing branch — previously untested, so it could not be trusted."""
    thermal = thermal_profile(ASTANA, "economy")
    check = {
        c.code: c
        for c in run_checks(
            ASTANA, thermal, SHALLOW_STRIP, FOUNDATION_LABELS[SHALLOW_STRIP]
        )
    }["FND-01"]
    assert check.status == FAIL
    assert "недопустим" in check.note.lower()


def test_foundation_verdict_keys_off_kind_not_label():
    """Renaming a display label must not change a normative verdict."""
    thermal = thermal_profile(ASTANA, "economy")
    check = {
        c.code: c
        for c in run_checks(ASTANA, thermal, SHALLOW_STRIP, "Совершенно иное название")
    }["FND-01"]
    assert check.status == FAIL


# --- honesty about scope --------------------------------------------------


def test_unmodelled_requirements_are_not_evaluated_rather_than_passed():
    """A fabricated pass on life-safety requirements is worse than no answer."""
    checks = _checks(ASTANA, "optimal")
    for code in ("FIR-01", "FIR-02", "SAN-01", "ACC-01"):
        assert checks[code].status == NOT_EVALUATED, f"{code} must not claim a verdict"


def test_not_evaluated_checks_state_what_is_missing():
    checks = _checks(ASTANA, "optimal")
    assert "планировки" in checks["FIR-01"].note.lower()
    assert "генплан" in checks["FIR-02"].note.lower()


def test_every_check_cites_a_source():
    for check in _checks(ASTANA, "optimal").values():
        assert check.source and ("СП" in check.source or "СанПиН" in check.source)


# --- summary --------------------------------------------------------------


def test_summary_verdict_fails_when_any_check_fails():
    checks = list(_checks(ASTANA, "economy").values())
    summary = summarize(checks)
    assert summary["failed"] >= 1
    assert summary["verdict"] == "fail"


def test_summary_counts_add_up_to_total():
    checks = list(_checks(ASTANA, "optimal").values())
    s = summarize(checks)
    assert s["passed"] + s["failed"] + s["not_evaluated"] == s["total"]


def test_not_evaluated_does_not_count_as_passed():
    checks = list(_checks(ASTANA, "premium").values())
    s = summarize(checks)
    assert s["not_evaluated"] >= 4
    assert s["passed"] < s["total"]


def test_roof_and_floor_are_now_actually_evaluated():
    """Both were NOT_EVALUATED until the build-ups were modelled."""
    checks = _checks(ASTANA, "optimal")
    assert checks["THR-03"].status in (PASS, FAIL)
    assert checks["THR-04"].status in (PASS, FAIL)


def test_thin_floor_insulation_fails_in_cold_climate():
    """Economy floor build-up does not meet the requirement at high ГСОП."""
    assert _checks(ASTANA, "economy")["THR-04"].status == FAIL


def test_clean_run_with_gaps_is_partial_not_pass():
    """A consumer reading only the verdict must not think the design is cleared."""
    checks = list(_checks(ASTANA, "premium").values())
    s = summarize(checks)
    assert s["failed"] == 0 and s["not_evaluated"] > 0
    assert s["verdict"] == "partial"


def test_verdict_is_pass_only_when_everything_was_evaluated():
    from app.models import ComplianceCheck

    all_passed = [
        ComplianceCheck(code="X", title="t", source="СП", status=PASS,
                        requirement="r", actual="a", note="n")
    ]
    assert summarize(all_passed)["verdict"] == "pass"


# --- guards ---------------------------------------------------------------


def test_missing_gsop_raises_instead_of_defaulting():
    """Defaulting ГСОП would lower every requirement and fake a pass."""
    climate = {k: v for k, v in ASTANA.items() if k != "gsop"}
    with pytest.raises(ValueError, match="ГСОП"):
        run_checks(climate, thermal_profile(climate, "optimal"), SHALLOW_STRIP, "x")
