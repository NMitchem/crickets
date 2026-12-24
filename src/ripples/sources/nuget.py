"""All-time downloads of a NuGet package."""
from ..model import Row
from ..net import NotFound, q


def fetch(s, net):
    name = s["name"]
    got = net.get(f"https://azuresearch-usnc.nuget.org/query?q=packageid:{q(name)}&take=1&prerelease=true")["data"]
    if not got:
        raise NotFound("not found")
    return [Row("nuget", name, "downloads_total", net.today, got[0]["totalDownloads"])]
