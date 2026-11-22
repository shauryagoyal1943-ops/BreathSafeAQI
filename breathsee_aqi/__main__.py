"""Read a JSON object from stdin and print an AQI result as JSON."""

import json
import sys

from .calculator import calculate_aqi


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("Input must be a JSON object")
        concentrations = payload.get("concentrations", {})
        valid_hours = payload.get("valid_hours")
        if not isinstance(concentrations, dict):
            raise ValueError("'concentrations' must be a JSON object")
        if valid_hours is not None and not isinstance(valid_hours, dict):
            raise ValueError("'valid_hours' must be a JSON object")
        print(json.dumps(calculate_aqi(concentrations, valid_hours=valid_hours).as_dict(), indent=2))
        return 0
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

