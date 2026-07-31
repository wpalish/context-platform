"""The recommendation must never prefer a cheaper non-compliant design."""

from app.main import _recommend
from app.models import ComplianceSummary, Scenario


def _scenario(tier, lcc, capex, fits_budget, failed):
    return Scenario(
        tier=tier,
        label=tier,
        construction_cost=capex,
        annual_heating_cost=0,
        annual_heating_kwh=0,
        annual_maintenance_cost=0,
        replacement_total=0,
        lcc=lcc,
        u_value=0.2,
        energy_class="B",
        horizon_years=30,
        fits_budget=fits_budget,
        materials=[],
        explanation=[],
        breakdown=[],
        replacement_events=[],
        cumulative=[],
        compliance=[],
        compliance_summary=ComplianceSummary(
            passed=5 - failed, failed=failed, not_evaluated=4, total=9,
            verdict="fail" if failed else "partial",
        ),
    )


def test_cheapest_compliant_scenario_wins():
    cheap_bad = _scenario("economy", lcc=100e6, capex=80e6, fits_budget=True, failed=1)
    mid_good = _scenario("optimal", lcc=150e6, capex=110e6, fits_budget=True, failed=0)
    tier, reason = _recommend([cheap_bad, mid_good], budget=250e6, horizon=30)
    assert tier == "optimal"
    assert "нормативы" in reason


def test_non_compliant_scenario_is_never_recommended_on_price():
    cheap_bad = _scenario("economy", lcc=50e6, capex=40e6, fits_budget=True, failed=2)
    pricey_good = _scenario("premium", lcc=400e6, capex=300e6, fits_budget=True, failed=0)
    tier, _ = _recommend([cheap_bad, pricey_good], budget=500e6, horizon=30)
    assert tier == "premium"


def test_over_budget_compliant_scenario_is_flagged_not_silently_swapped():
    bad_cheap = _scenario("economy", lcc=90e6, capex=80e6, fits_budget=True, failed=1)
    good_pricey = _scenario("optimal", lcc=200e6, capex=180e6, fits_budget=False, failed=0)
    tier, reason = _recommend([bad_cheap, good_pricey], budget=100e6, horizon=30)
    assert tier == "optimal"
    assert "бюджет" in reason.lower()


def test_all_non_compliant_says_so_explicitly():
    a = _scenario("economy", lcc=90e6, capex=80e6, fits_budget=True, failed=1)
    b = _scenario("optimal", lcc=120e6, capex=100e6, fits_budget=True, failed=3)
    tier, reason = _recommend([a, b], budget=250e6, horizon=30)
    assert tier == "economy"
    assert "не проходит" in reason
    assert "доработки" in reason
