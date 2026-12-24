"""All-time downloads, dependents and favourites of a Composer package, written as vendor/package."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"]
    p = net.get(f"https://packagist.org/packages/{q(name, '/')}.json")["package"]
    return [Row("packagist", name, "downloads_total", net.today, p["downloads"]["total"]),
            Row("packagist", name, "dependents", net.today, p["dependents"]),
            Row("packagist", name, "likes", net.today, p["favers"])]
