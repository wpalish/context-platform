import pytest

from app.climate import snow_load_kpa, summarize_daily, wind_load_kpa

DAILY = {
    "temperature_2m_max": [2.0, -1.0, 25.0, 30.0],
    "temperature_2m_min": [-5.0, -8.0, 12.0, 18.0],
    "temperature_2m_mean": [-1.5, -4.5, 18.5, 24.0],
    "precipitation_sum": [4.0, 6.0, 1.0, 0.0],
    "windspeed_10m_max": [36.0, 18.0, 25.0, 40.0],
    "relative_humidity_2m_mean": [80.0, 75.0, 55.0, 50.0],
}


def test_summarize_extracts_temperature_range():
    s = summarize_daily(DAILY)
    assert s["temp_min"] == -8.0
    assert s["temp_max"] == 30.0


def test_freeze_thaw_counts_only_days_crossing_zero():
    s = summarize_daily(DAILY)
    # Day 1 (-5..2) crosses zero; day 2 (-8..-1) stays below.
    assert s["freeze_thaw_cycles"] == 1


def test_heating_degree_days_ignores_warm_days():
    s = summarize_daily(DAILY)
    # base 18: 19.5 + 22.5 + 0 (18.5 is warmer than base) + 0
    assert s["heating_degree_days"] == pytest.approx(19.5 + 22.5, abs=0.1)


def test_winter_precipitation_counts_only_subzero_days():
    s = summarize_daily(DAILY)
    assert s["winter_precip_mm"] == pytest.approx(10.0)


def test_wind_converted_to_metres_per_second():
    s = summarize_daily(DAILY)
    assert s["wind_max_ms"] == pytest.approx(40.0 / 3.6)


def test_missing_temperature_raises():
    with pytest.raises(RuntimeError):
        summarize_daily({"temperature_2m_max": [], "temperature_2m_min": []})


def test_wind_load_grows_quadratically():
    assert wind_load_kpa(20) == pytest.approx(wind_load_kpa(10) * 4, rel=0.01)


def test_wind_load_handles_missing_data():
    assert wind_load_kpa(None) == 0.0


def test_snow_load_scales_with_winter_precipitation():
    assert snow_load_kpa(200) > snow_load_kpa(50) > 0
