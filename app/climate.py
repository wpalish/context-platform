from __future__ import annotations

import httpx

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# Use the last full calendar year as a proxy for "typical" climate normals.
CLIMATE_YEAR_START = "2023-01-01"
CLIMATE_YEAR_END = "2023-12-31"

HEATING_BASE_TEMP_C = 18.0
# 1 mm of water column = 1 kg/m2 = 0.00981 kPa
MM_WATER_TO_KPA = 0.00981
# Fraction of winter precipitation retained as snow cover on a roof.
SNOW_RETENTION = 0.7
AIR_DENSITY_FACTOR = 0.625  # 0.5 * rho, rho = 1.25 kg/m3 -> Pa from (m/s)^2


def fetch_climate(lat: float, lon: float) -> dict:
    """Fetch daily climate history for one year and derive summary stats."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": CLIMATE_YEAR_START,
        "end_date": CLIMATE_YEAR_END,
        "daily": ",".join(
            [
                "temperature_2m_max",
                "temperature_2m_min",
                "temperature_2m_mean",
                "precipitation_sum",
                "windspeed_10m_max",
                "relative_humidity_2m_mean",
            ]
        ),
        "timezone": "auto",
    }
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(OPEN_METEO_ARCHIVE_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

    return summarize_daily(data.get("daily", {}))


def summarize_daily(daily: dict) -> dict:
    """Derive climate summary from Open-Meteo daily series (pure, testable)."""
    t_max = [v for v in daily.get("temperature_2m_max") or [] if v is not None]
    t_min = [v for v in daily.get("temperature_2m_min") or [] if v is not None]
    t_mean = [v for v in daily.get("temperature_2m_mean") or [] if v is not None]
    precip = [v for v in daily.get("precipitation_sum") or [] if v is not None]
    wind = [v for v in daily.get("windspeed_10m_max") or [] if v is not None]
    humidity = [v for v in daily.get("relative_humidity_2m_mean") or [] if v is not None]

    if not t_min or not t_max:
        raise RuntimeError("No climate data returned for these coordinates")

    freeze_thaw_cycles = sum(1 for lo, hi in zip(t_min, t_max) if lo < 0 < hi)

    # Heating degree days: how much heating the building needs over a year.
    heating_degree_days = sum(
        max(0.0, HEATING_BASE_TEMP_C - t) for t in t_mean
    )

    # Snow that falls on sub-zero days accumulates; used to estimate roof load.
    winter_precip_mm = sum(
        p for t, p in zip(t_mean, precip) if t < 0
    ) if t_mean and precip else 0.0

    wind_max_ms = (max(wind) / 3.6) if wind else None

    return {
        "temp_min": min(t_min),
        "temp_max": max(t_max),
        "temp_mean_annual": sum(t_mean) / len(t_mean) if t_mean else None,
        "precip_annual_mm": sum(precip) if precip else None,
        "winter_precip_mm": winter_precip_mm,
        "wind_max_ms": wind_max_ms,
        "humidity_mean_pct": sum(humidity) / len(humidity) if humidity else None,
        "freeze_thaw_cycles": freeze_thaw_cycles,
        "heating_degree_days": round(heating_degree_days, 1),
    }


def wind_load_kpa(wind_max_ms: float | None) -> float:
    """Dynamic wind pressure from peak wind speed."""
    if not wind_max_ms:
        return 0.0
    return round(AIR_DENSITY_FACTOR * wind_max_ms**2 / 1000, 3)


def snow_load_kpa(winter_precip_mm: float) -> float:
    """Estimate roof snow load from precipitation falling on sub-zero days."""
    return round(winter_precip_mm * SNOW_RETENTION * MM_WATER_TO_KPA, 2)
