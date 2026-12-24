"""All-time installs and ratings of a VS Code extension, written as publisher.name."""
from ..model import Row
from ..net import NotFound


def fetch(s, net):
    name = s["name"]
    got = net.get("https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery",
                  headers={"Accept": "application/json;api-version=3.0-preview.1"},
                  body={"filters": [{"criteria": [{"filterType": 7, "value": name}]}], "flags": 256})
    found = got["results"][0]["extensions"]
    if not found:
        raise NotFound("not found")
    stats = {x["statisticName"]: x["value"] for x in found[0].get("statistics", [])}
    return [Row("vscode", name, metric, net.today, stats[key]) for key, metric in
            (("install", "installs_total"), ("ratingcount", "ratings"), ("averagerating", "rating")) if key in stats]
