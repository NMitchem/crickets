"""All-time and recent (90-day) downloads of a Hex package."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"]
    got = net.get(f"https://hex.pm/api/packages/{q(name)}").get("downloads", {})
    return [Row("hex", name, metric, net.today, got[key])
            for key, metric in (("all", "downloads_total"), ("recent", "downloads_90d")) if key in got]
