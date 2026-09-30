import datetime


def IsoUtc(value: datetime.datetime) -> str:
    """ISO 8601 UTC időbélyeg `Z` végződéssel. Az időzóna nélküli érték UTC-nek számít."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    return value.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
