"""Saves the price of gas at every station in Quebec, once an hour.

It is started several times an hour, because GitHub sometimes starts scheduled
jobs late or skips one. It does nothing once the current hour is saved.

Each day has one file, data/YYYY-MM-DD.json:

    {"day": "2026-12-28",
     "times": [1798434000, 1798437600],
     "stations": {
     "10 rue Guy, Montréal|H3J 1S6": {"regular": [[0, 1549], [1, 1519]]}
    }}

"times" are the moments the prices were read, in seconds since 1970. A price is
only written when it changes, as [position in "times", tenths of a cent], and is
null when the station stopped selling that fuel. data/index.json lists the days
and how many times each one has, so that apps only download what changed.
"""

import gzip
import json
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

FEED = "https://regieessencequebec.ca/stations.geojson.gz"
DATA = Path(__file__).parent / "data"
QUEBEC = ZoneInfo("America/Toronto")
KEEP_DAYS = 365
FUELS = {"Régulier": "regular", "Super": "premium", "Diesel": "diesel"}

# There are about 2,500. Far fewer means that the feed is broken.
MIN_STATIONS = 1500

ALLOWED_OUTAGE = timedelta(hours=6)


def download(attempts=3):
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(
                FEED, headers={"User-Agent": "quebec-gas-prices"}
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read()
            if body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
            return json.loads(body)
        except (OSError, ValueError) as error:
            print(f"Attempt {attempt} failed: {error}")
            if attempt == attempts:
                raise
            time.sleep(15 * attempt)


def read_feed(feed):
    """Returns when the prices are from, and each station's prices."""
    # The feed has more decimals than Python can read.
    text = re.match(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", feed["metadata"]["generated_at"]
    ).group()
    read_at = datetime.fromisoformat(text).replace(tzinfo=timezone.utc)

    stations = {}
    for feature in feed["features"]:
        properties = feature["properties"]
        # The app builds the same id. The feed has no number for each station.
        address = (properties.get("Address") or "").strip()
        postal_code = (properties.get("PostalCode") or "").strip()
        prices = {}
        for entry in properties.get("Prices") or []:
            fuel = FUELS.get(entry.get("GasType"))
            price = to_tenths(entry.get("Price"))
            if fuel and price and entry.get("IsAvailable") is True:
                prices[fuel] = price
        stations[f"{address}|{postal_code}"] = prices

    if len(stations) < MIN_STATIONS:
        raise ValueError(f"The feed only has {len(stations)} stations")
    return read_at, stations


def to_tenths(price):
    """Turns "154.9¢" into 1549."""
    digits = re.sub(r"[^0-9.,]", "", str(price or "")).replace(",", ".")
    try:
        return round(float(digits) * 10)
    except ValueError:
        return None


def add_reading(day, read_at, stations):
    """Adds the prices to a day's file, unless their hour is already there."""
    times = day["times"]
    if times:
        last = datetime.fromtimestamp(times[-1], timezone.utc)
        if read_at.replace(minute=0, second=0) <= last.replace(minute=0, second=0):
            return False
    position = len(times)
    times.append(int(read_at.timestamp()))

    known = day["stations"]
    for station in known.keys() | stations.keys():
        prices = stations.get(station, {})
        changes = known.setdefault(station, {})
        for fuel in FUELS.values():
            price = prices.get(fuel)
            before = changes[fuel][-1][1] if fuel in changes else None
            if price != before:
                changes.setdefault(fuel, []).append([position, price])
    return True


def write_day(path, day):
    """One station per line, to keep each hour's change small in Git."""
    lines = ",\n".join(
        f"{to_json(station)}:{to_json(changes)}"
        for station, changes in sorted(day["stations"].items())
        if changes
    )
    path.write_text(
        f'{{"day":{to_json(day["day"])},"times":{to_json(day["times"])},'
        f'"stations":{{\n{lines}\n}}}}\n',
        encoding="utf-8",
    )


def to_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def save(folder, read_at, stations):
    """Returns whether there was anything new."""
    folder.mkdir(exist_ok=True)
    local = read_at.astimezone(QUEBEC)
    path = folder / f"{local:%Y-%m-%d}.json"
    day = (
        json.loads(path.read_text(encoding="utf-8"))
        if path.exists()
        else {"day": f"{local:%Y-%m-%d}", "times": [], "stations": {}}
    )
    if not add_reading(day, read_at, stations):
        return False
    write_day(path, day)

    index = folder / "index.json"
    # Only today's count changes, so the other files don't have to be opened.
    known = json.loads(index.read_text(encoding="utf-8"))["days"] if index.exists() else {}
    known[path.stem] = len(day["times"])

    oldest = f"{local - timedelta(days=KEEP_DAYS - 1):%Y-%m-%d}"
    counts = {}
    for file in sorted(folder.glob("????-??-??.json")):
        if file.stem < oldest:
            file.unlink()
        else:
            counts[file.stem] = known.get(file.stem) or count_readings(file)
    index.write_text(
        json.dumps({"updatedAt": int(read_at.timestamp()), "days": counts}, indent=1) + "\n",
        encoding="utf-8",
    )
    return True


def count_readings(path):
    return len(json.loads(path.read_text(encoding="utf-8"))["times"])


def last_saved(folder):
    index = folder / "index.json"
    if not index.exists():
        return datetime.min.replace(tzinfo=timezone.utc)
    updated_at = json.loads(index.read_text(encoding="utf-8"))["updatedAt"]
    return datetime.fromtimestamp(updated_at, timezone.utc)


def collect():
    read_at, stations = read_feed(download())
    # An old feed would be saved as if the prices hadn't changed.
    if datetime.now(timezone.utc) - read_at > timedelta(hours=1):
        raise ValueError(f"The feed hasn't been updated since {read_at}")
    if save(DATA, read_at, stations):
        print(f"Saved {len(stations)} stations from {read_at}")
    else:
        print(f"This hour is already saved ({read_at})")


def main():
    try:
        collect()
    except Exception as error:
        # GitHub sends an email when a job fails. A short outage isn't worth
        # one, because the next job tries again a few minutes later.
        if datetime.now(timezone.utc) - last_saved(DATA) > ALLOWED_OUTAGE:
            raise
        print(f"::warning::{error}")


if __name__ == "__main__":
    main()
