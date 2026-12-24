"""All-time downloads of a gem."""
from ..model import Row
from ..net import q


def fetch(s, net):
    got = net.get(f"https://rubygems.org/api/v1/gems/{q(s['name'])}.json")
    return [Row("rubygems", s["name"], "downloads_total", net.today, got["downloads"])]
