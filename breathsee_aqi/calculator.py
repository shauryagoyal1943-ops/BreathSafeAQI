"""Calculate Indian National Air Quality Index (IND-AQI) values.

Concentrations must already be averaged over the CPCB averaging periods:
24 hours for PM10, PM2.5, NO2, SO2, NH3 and Pb; 8 hours for CO and O3.
The module does not average raw sensor readings or perform instrument QA.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from typing import Mapping


@dataclass(frozen=True)
class Pollutant:
    name: str
    unit: str
    averaging_hours: int
    # Concentration coordinates for AQI coordinates 0, 50, 100, 200, 300, 400.
    breakpoints: tuple[float, ...]


POLLUTANTS: dict[str, Pollutant] = {
    "pm10": Pollutant("PM10", "µg/m³", 24, (0, 50, 100, 250, 350, 430)),
    "pm2_5": Pollutant("PM2.5", "µg/m³", 24, (0, 30, 60, 90, 120, 250)),
    "no2": Pollutant("NO2", "µg/m³", 24, (0, 40, 80, 180, 280, 400)),
    "o3": Pollutant("O3", "µg/m³", 8, (0, 50, 100, 168, 208, 748)),
    "co": Pollutant("CO", "mg/m³", 8, (0, 1, 2, 10, 17, 34)),
    "so2": Pollutant("SO2", "µg/m³", 24, (0, 40, 80, 380, 800, 1600)),
    "nh3": Pollutant("NH3", "µg/m³", 24, (0, 200, 400, 800, 1200, 1800)),
    "pb": Pollutant("Pb", "µg/m³", 24, (0, 0.5, 1, 2, 3, 3.5)),
}

_AQI_BREAKPOINTS = (0, 50, 100, 200, 300, 400)
_MIN_POLLUTANTS = 3
_MIN_HOURS = 16


class AQIDataError(ValueError):
    """Raised when a pollutant key or observation value is invalid."""


@dataclass(frozen=True)
class AQICalculation:
    """Result containing each usable sub-index and the aggregate, if eligible."""

    aqi: int | None
    category: str | None
    sub_indices: Mapping[str, int]
    invalid: Mapping[str, str]
    missing: tuple[str, ...]
    eligible_pollutants: tuple[str, ...]
    status: str

    def as_dict(self) -> dict:
        """Return JSON-friendly output with display pollutant names."""
        return {
            "aqi": self.aqi,
            "category": self.category,
            "sub_indices": dict(self.sub_indices),
            "invalid": dict(self.invalid),
            "missing": list(self.missing),
            "eligible_pollutants": list(self.eligible_pollutants),
            "status": self.status,
        }


def _validate_concentration(pollutant: str, value: object) -> float:
    if pollutant not in POLLUTANTS:
        raise AQIDataError(f"Unknown pollutant key: {pollutant!r}")
    if value is None:
        raise AQIDataError("Observation is missing")
    if isinstance(value, bool) or not isinstance(value, Real):
        raise AQIDataError("Observation must be a finite, non-negative number")
    concentration = float(value)
    if not math.isfinite(concentration):
        raise AQIDataError("Observation must be a finite, non-negative number")
    if concentration < 0:
        raise AQIDataError("Observation cannot be negative")
    return concentration


def calculate_sub_index(pollutant: str, concentration: Real) -> int:
    """Calculate one integer sub-index using CPCB piecewise linear interpolation.

    The high end extends the last listed segment, then clamps to the published
    0–500 AQI scale. Values are floored to an integer, matching CPCB's example
    that PM2.5=31 µg/m³ gives sub-index 51.
    """
    if pollutant not in POLLUTANTS:
        raise AQIDataError(f"Unknown pollutant key: {pollutant!r}")
    value = _validate_concentration(pollutant, concentration)
    concentrations = POLLUTANTS[pollutant].breakpoints

    for index in range(len(concentrations) - 1):
        low_c, high_c = concentrations[index : index + 2]
        if value <= high_c:
            low_i, high_i = _AQI_BREAKPOINTS[index : index + 2]
            result = low_i + (value - low_c) * (high_i - low_i) / (high_c - low_c)
            return min(500, max(0, math.floor(result + 1e-12)))

    low_c, high_c = concentrations[-2:]
    low_i, high_i = _AQI_BREAKPOINTS[-2:]
    result = high_i + (value - high_c) * (high_i - low_i) / (high_c - low_c)
    return min(500, max(0, math.floor(result + 1e-12)))


def category_for_aqi(aqi: int) -> str:
    """Map an integer Indian AQI to its CPCB category."""
    if isinstance(aqi, bool) or not isinstance(aqi, int) or not 0 <= aqi <= 500:
        raise AQIDataError("AQI must be an integer from 0 through 500")
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Satisfactory"
    if aqi <= 200:
        return "Moderate"
    if aqi <= 300:
        return "Poor"
    if aqi <= 400:
        return "Very Poor"
    return "Severe"



def calculate_aqi_from_subindices(
    reported: Mapping[str, Real | None],
) -> AQICalculation:
    """Aggregate CPCB-reported pollutant sub-indices without recalculating them.

    The CPCB/data.gov.in live feed's pollutant values are already CPCB
    sub-indices. Each valid fresh value is therefore checked against the
    0–500 index range, and the highest is returned directly.
    """
    unknown = set(reported) - set(POLLUTANTS)
    invalid: dict[str, str] = {key: "Unknown pollutant key" for key in sorted(unknown)}
    sub_indices: dict[str, int] = {}
    eligible: list[str] = []
    missing: list[str] = []

    for key in POLLUTANTS:
        if key not in reported or reported[key] is None:
            missing.append(key)
            continue
        value = reported[key]
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(float(value)):
            invalid[key] = "Reported sub-index must be a finite number from 0 through 500"
            continue
        value = float(value)
        if not 0 <= value <= 500:
            invalid[key] = "Reported sub-index must be from 0 through 500"
            continue
        sub_indices[key] = math.floor(value + 1e-12)
        eligible.append(key)

    has_particulate = any(key in eligible for key in ("pm10", "pm2_5"))
    if len(eligible) >= _MIN_POLLUTANTS and has_particulate:
        aqi = max(sub_indices[key] for key in eligible)
        return AQICalculation(
            aqi=aqi,
            category=category_for_aqi(aqi),
            sub_indices=sub_indices,
            invalid=invalid,
            missing=tuple(missing),
            eligible_pollutants=tuple(eligible),
            status="calculated",
        )

    return AQICalculation(
        aqi=None,
        category=None,
        sub_indices=sub_indices,
        invalid=invalid,
        missing=tuple(missing),
        eligible_pollutants=tuple(eligible),
        status="insufficient_data",
    )


def calculate_aqi(
    concentrations: Mapping[str, Real | None],
    *,
    valid_hours: Mapping[str, Real] | None = None,
) -> AQICalculation:
    """Calculate pollutant sub-indices and CPCB's maximum-valid-sub-index AQI.

    Missing or invalid observations do not contribute to the aggregate. A
    pollutant with fewer than 16 valid hours cannot yield a sub-index. Overall
    AQI requires at least three eligible pollutants, including PM10 or PM2.5.
    """
    unknown = set(concentrations) - set(POLLUTANTS)
    invalid: dict[str, str] = {
        key: "Unknown pollutant key" for key in sorted(unknown)
    }
    sub_indices: dict[str, int] = {}
    eligible: list[str] = []
    missing: list[str] = []

    for key in POLLUTANTS:
        if key not in concentrations or concentrations[key] is None:
            missing.append(key)
            continue
        try:
            value = _validate_concentration(key, concentrations[key])
        except AQIDataError as exc:
            invalid[key] = str(exc)
            continue

        hours = 24 if valid_hours is None else valid_hours.get(key, 24)
        if (
            isinstance(hours, bool)
            or not isinstance(hours, Real)
            or not math.isfinite(float(hours))
            or hours < _MIN_HOURS
        ):
            invalid[key] = "At least 16 valid hours are required for a sub-index"
            continue
        sub_indices[key] = calculate_sub_index(key, value)
        eligible.append(key)

    has_particulate = any(key in eligible for key in ("pm10", "pm2_5"))
    if len(eligible) >= _MIN_POLLUTANTS and has_particulate:
        aqi = max(sub_indices[key] for key in eligible)
        return AQICalculation(
            aqi=aqi,
            category=category_for_aqi(aqi),
            sub_indices=sub_indices,
            invalid=invalid,
            missing=tuple(missing),
            eligible_pollutants=tuple(eligible),
            status="calculated",
        )

    return AQICalculation(
        aqi=None,
        category=None,
        sub_indices=sub_indices,
        invalid=invalid,
        missing=tuple(missing),
        eligible_pollutants=tuple(eligible),
        status="insufficient_data",
    )

