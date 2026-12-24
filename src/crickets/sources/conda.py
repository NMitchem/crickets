"""All-time downloads of a conda package, written as channel/package (conda-forge if no channel)."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"] if "/" in s["name"] else "conda-forge/" + s["name"]
    got = net.get(f"https://api.anaconda.org/package/{q(name, '/')}")
    return [Row("conda", s["name"], "downloads_total", net.today, sum(f["ndownloads"] for f in got["files"]))]
