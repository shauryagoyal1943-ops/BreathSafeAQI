"""Client and normalizer for CPCB's data.gov.in real-time AQI resource."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
import math
import os
import re
from typing import Callable
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import time

from .calculator import POLLUTANTS
from .pipeline import _pollutant_key, normalize_concentration


RESOURCE_ID = "3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"
API_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
CATALOG_URL = "https://www.data.gov.in/resource/real-time-air-quality-index-various-locations"
CATALOG_ALTERNATE_URL = "https://data.gov.in/resource/real-time-air-quality-index-various-locations"
IST = timezone(timedelta(hours=5, minutes=30))


def parse_provider_time(value: str) -> datetime:
    """Parse the resource's date value; naive timestamps are treated as IST."""
    value = value.strip()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        parsed = None
        for pattern in ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%Y-%m-%d %H:%M:%S"):
            try:
                parsed = datetime.strptime(value, pattern)
                break
            except ValueError:
                continue
        if parsed is None:
            raise ValueError(f"unsupported last_update timestamp {value!r}")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=IST)
    return parsed.astimezone(timezone.utc)


def normalize_record(record: dict) -> dict:
    """Map one resource row into BreathSee's stored observation format."""
    state = str(record.get("state") or "").strip()
    city = str(record.get("city") or "").strip()
    station = str(record.get("station") or "").strip()
    if not (state and city and station):
        raise ValueError("record is missing state, city, or station")

    pollutant = _pollutant_key(str(record.get("pollutant_id") or ""))
    observed_at = parse_provider_time(str(record.get("last_update") or ""))
    average_value = record.get("pollutant_avg", record.get("avg_value"))
    if average_value is None or str(average_value).strip().upper() in {"", "NA", "N/A", "-"}:
        raise ValueError("record has no valid pollutant average")
    average = float(average_value)
    if not math.isfinite(average) or average < 0:
        raise ValueError("pollutant_avg must be finite and non-negative")

    # CPCB's live AQI feed publishes pollutant sub-indices in these
    # pollutant_avg fields, not raw concentrations. Keep the reported index
    # unchanged; applying concentration breakpoints again double-converts it.
    if average > 500:
        raise ValueError("reported pollutant sub-index must be between 0 and 500")
    source_unit = str(record.get("pollutant_unit") or "").strip()
    unit_assumed = False
    value, unit = average, "AQI points"
    station_key = "\x1f".join((state.casefold(), city.casefold(), station.casefold()))
    station_id = "cpcb-" + hashlib.sha256(station_key.encode("utf-8")).hexdigest()[:16]

    def optional_number(field: str):
        raw = record.get(field)
        if raw in (None, "", "-", "NA", "N/A"):
            return None
        result = float(raw)
        if not math.isfinite(result):
            return None
        return result

    return {
        "station_id": station_id,
        "state": state,
        "city": city,
        "station": station,
        "latitude": optional_number("latitude"),
        "longitude": optional_number("longitude"),
        "pollutant": pollutant,
        "observed_at": observed_at.isoformat().replace("+00:00", "Z"),
        "value": value,
        "unit": unit,
        "source_unit": source_unit or None,
        "unit_assumed": unit_assumed,
        "minimum": optional_number("pollutant_min") if "pollutant_min" in record else optional_number("min_value"),
        "maximum": optional_number("pollutant_max") if "pollutant_max" in record else optional_number("max_value"),
        "source": "data.gov.in/CPCB",
    }


def fetch_records(
    api_key: str,
    *,
    state: str | None = None,
    city: str | None = None,
    page_size: int = 500,
    opener: Callable | None = None,
) -> list[dict]:
    """Fetch all pages from the official OGD resource using its resource API."""
    if not api_key.strip():
        raise ValueError("data.gov.in API key is required")
    if page_size < 1 or page_size > 10000:
        raise ValueError("page_size must be between 1 and 10000")
    open_url = opener or urlopen
    records: list[dict] = []
    offset = 0
    total = None
    while total is None or offset < total:
        params = {"api-key": api_key, "format": "json", "offset": offset, "limit": page_size}
        if state:
            params["filters[state]"] = state
        if city:
            params["filters[city]"] = city
        request_url = API_URL + "?" + urlencode(params)
        payload = None
        for attempt in range(3):
            try:
                request = request_url if opener is not None else Request(
                    request_url,
                    headers={"User-Agent": "BreathSee/1.0", "Accept": "application/json"},
                )
                with open_url(request, timeout=20) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as exc:
                if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                    raise
                time.sleep(attempt + 1)
            except (TimeoutError, URLError):
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)
        if payload.get("status") not in {"ok", "success"}:
            raise RuntimeError(payload.get("message") or "data.gov.in returned an unsuccessful response")
        batch = payload.get("records")
        if not isinstance(batch, list):
            raise RuntimeError("data.gov.in response has no records list")
        records.extend(batch)
        total = int(payload.get("total", len(records)))
        if not batch:
            break
        offset += len(batch)
    return records


def get_api_key(*, diagnostics: list[str] | None = None) -> str:
    """Get an explicit key or extract OGD's published resource API link key.

    OGD renders the resource API URL, including its public access key, in the
    resource catalog page. An operator's own key may be supplied to avoid
    relying on the catalog's shared/public key or its rate limits.
    """
    configured = os.environ.get("BREATHSEE_DATA_GOV_API_KEY", "").strip()
    if configured:
        return configured
    for label, url in (("primary", CATALOG_URL), ("alternate", CATALOG_ALTERNATE_URL)):
        try:
            request = Request(url, headers={"User-Agent": "BreathSee/1.0"})
            with urlopen(request, timeout=20) as response:
                page = response.read().decode("utf-8", "replace")
            key = extract_published_api_key(page)
            if key:
                return key
            if diagnostics is not None:
                diagnostics.append(f"{label}: resource link not found")
        except HTTPError as exc:
            if diagnostics is not None:
                diagnostics.append(f"{label}: HTTP {exc.code}")
        except (OSError, URLError, ValueError) as exc:
            if diagnostics is not None:
                diagnostics.append(f"{label}: {type(exc).__name__}")
    return ""


def extract_published_api_key(page: str) -> str:
    """Extract the public API key embedded in OGD's own resource link."""
    match = re.search(r'field_datafile_url:"([^"]+)"', page)
    if not match:
        return ""
    source_url = match.group(1).replace(r"\u002F", "/").replace(r"\u0026", "&")
    return parse_qs(urlparse(html.unescape(source_url)).query).get("api-key", [""])[0]

