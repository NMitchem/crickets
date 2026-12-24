"""Daily downloads for the last 180 days, leaving out known mirrors. From pypistats.org."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"].lower()
    got = net.get(f"https://pypistats.org/api/packages/{q(name)}/overall?mirrors=false")["data"]
    return [Row("pypi", name, "downloads", d["date"], d["downloads"]) for d in got
            if d["category"] == "without_mirrors" and d["date"] < net.today]
