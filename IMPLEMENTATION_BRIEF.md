# BreathSee Phase 1 — AQI Calculation Engine

## Objective

Build a working, beginner-friendly Python module that calculates India’s
National Air Quality Index (IND-AQI) from already averaged pollutant
concentrations. Keep the calculation layer independent of a future mobile
interface so later phases can call the same documented functions.

## Reusable implementation prompt

> Implement Phase 1 of BreathSee as a beginner-friendly Python package for
> India's National Air Quality Index (IND-AQI). Before coding, verify the
> breakpoint concentration table, units, averaging periods, interpolation
> formula, and data-availability rules against authoritative CPCB materials.
> Support PM10, PM2.5, NO2, SO2, O3, CO, NH3 and Pb. Calculate pollutant
> sub-indices with piecewise linear interpolation and calculate overall AQI as
> the maximum valid sub-index. Apply CPCB's minimum of 16 valid hours per
> pollutant sub-index and require at least three eligible pollutants, including
> PM10 or PM2.5, for an overall AQI. Report valid individual sub-indices even
> when the overall pollutant-count rule is not met. Missing, null, negative,
> non-numeric, boolean and non-finite observations must never be silently
> treated as zero. Return a clear result structure with sub-indices, invalid
> observations, data sufficiency and category. Include a no-dependency JSON
> example and a standard-library test suite. Document source links, breakpoint
> table, averaging/unit assumptions, rounding and any high-end conventions.
> Keep calculation code independent of a future mobile UI and do not average
> raw sensor readings in this phase.

## Scope

- Implement the eight CPCB pollutants: PM10, PM2.5, NO2, O3, CO, SO2, NH3 and Pb.
- Record their CPCB concentration breakpoints, units and averaging periods.
- Calculate each available pollutant sub-index using CPCB's piecewise linear
  interpolation formula.
- Calculate overall AQI as the maximum eligible pollutant sub-index.
- Report individual sub-indices even when there is not enough data for an
  overall AQI.
- Handle absent, null, negative, non-numeric, boolean and non-finite values
  without silently treating them as clean air.
- Include tests, a command-line JSON example, a source-linked breakpoint table,
  and a concise explanation of assumptions.

## Assumptions and explicit decisions

1. The input concentration is already averaged to CPCB's prescribed period:
   24 hours for PM10, PM2.5, NO2, SO2, NH3 and Pb; 8 hours for CO and O3.
2. Concentrations are already expressed in the CPCB table's units (CO in
   mg/m³; all other pollutants in µg/m³).
3. CPCB's 2014 Table 3.11 is the breakpoint source for this Phase 1. The three
   CPCB documents and links are listed in `README.md`.
4. CPCB's PM2.5 example (31 µg/m³ gives 51; 45 gives 75) implies flooring the
   interpolated value to an integer. Retain floating point only during
   interpolation, then floor.
5. CPCB specifies at least 16 hours of data for a sub-index and requires at
   least three pollutants, including PM10 or PM2.5, for an overall AQI. The
   API accepts `valid_hours`; if omitted, supplied values are treated as having
   passed that check.
6. For values above the last finite anchor, extend the final segment and cap at
   500. The source labels these concentration ranges with `+` but gives no
   finite upper bound. Document this as an implementation convention.
7. CPCB's O3 severe breakpoint footnote says one-hour monitoring is for
   mathematical calculation only. Keep the published anchor, but require
   callers to supply appropriately averaged values and note the footnote.
8. Invalid and missing values do not contribute to the aggregate. A valid
   sub-index is still returned for each valid concentration even when the
   overall AQI cannot be calculated.

## Acceptance criteria

- [x] All eight CPCB pollutants and their units/averaging periods are
  represented in one inspectable table.
- [x] A single concentration maps to the proper CPCB pollutant-specific
  sub-index through piecewise linear interpolation.
- [x] Overall AQI is the highest eligible sub-index, never an average.
- [x] Overall AQI is unavailable unless at least three valid pollutants are
  present, one being PM10 or PM2.5.
- [x] A pollutant with under 16 valid hours is excluded from aggregation.
- [x] Missing or invalid observations are explicitly reported and are not
  interpreted as zero.
- [x] A beginner can run an example from JSON input and import the Python API.
- [x] Documentation links authoritative CPCB references and explains
  interpolation, rounding, high-end behavior, and limitations.
- [x] Automated tests cover known examples, each breakpoint table, aggregation,
  eligibility, missing/invalid inputs, and category boundaries.

## Test cases

| Case | Input | Expected result |
|---|---|---|
| CPCB PM2.5 published example | PM2.5 = 31 µg/m³ | Sub-index 51 |
| CPCB PM2.5 interpolation example | PM2.5 = 45 µg/m³ | Sub-index 75 |
| Breakpoint endpoint | Any pollutant at its AQI-200 anchor | Sub-index 200 |
| Maximum aggregation | PM2.5 = 90, PM10 = 50, NO2 = 40 | Overall AQI 200, Moderate |
| Too few pollutants | PM10 = 50, NO2 = 40 | Sub-indices shown; overall AQI unavailable |
| Missing particulate pollutant | NO2, SO2, CO only | Overall AQI unavailable |
| Invalid negative value | PM2.5 = -1 | PM2.5 excluded and reason reported |
| Non-finite value | PM2.5 = NaN or infinity | PM2.5 excluded and reason reported |
| Insufficient hours | Three pollutant values; PM10 has 15 valid hours | PM10 has no sub-index; overall AQI unavailable |
| Category boundaries | AQI 50/51, 100/101, 200/201, 300/301, 400/401 | CPCB category changes at each boundary |

## Implemented files

- `breathsee_aqi/calculator.py` — pure calculation and validation API.
- `breathsee_aqi/__main__.py` — JSON stdin command-line entry point.
- `tests/test_calculator.py` — standard-library automated tests.
- `samples/clean_day.json` — runnable example input.
- `README.md` — usage, source-linked breakpoint table, assumptions, and limits.

