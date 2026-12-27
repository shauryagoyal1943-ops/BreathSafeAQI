"""Beginner-friendly Indian National AQI calculator."""

from .calculator import (
    AQICalculation,
    AQIDataError,
    calculate_aqi,
    calculate_aqi_from_subindices,
    calculate_sub_index,
    category_for_aqi,
)

__all__ = [
    "AQICalculation",
    "AQIDataError",
    "calculate_aqi",
    "calculate_aqi_from_subindices",
    "calculate_sub_index",
    "category_for_aqi",
]

