"""Daily downloads for the last 90 days, and the all-time total."""
from ..model import Row, days
from ..net import q


def fetch(s, net):
    name = s["name"]
    base = f"https://crates.io/api/v1/crates/{q(name)}"
    got = net.get(base + "/downloads")
    by_day = {}
    for d in got["version_downloads"] + got.get("meta", {}).get("extra_downloads", []):
        by_day[d["date"]] = by_day.get(d["date"], 0) + d["downloads"]
    rows = []
    if by_day:          # inside the range it reports, a day it leaves out had no downloads
        rows = [Row("crates", name, "downloads", d, by_day.get(d, 0)) for d in days(min(by_day), max(by_day)) if d < net.today]
    total = net.get(base + "?include=")["crate"]["downloads"]
    return rows + [Row("crates", name, "downloads_total", net.today, total)]
