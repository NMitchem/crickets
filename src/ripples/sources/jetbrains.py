"""All-time downloads of a JetBrains plugin, by its number on the marketplace."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"]
    got = net.get(f"https://plugins.jetbrains.com/api/plugins/{q(name)}")
    return [Row("jetbrains", name, "downloads_total", net.today, got["downloads"])]
