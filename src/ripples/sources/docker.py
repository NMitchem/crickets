"""All-time pulls and stars of a Docker Hub image, written as user/image."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"] if "/" in s["name"] else "library/" + s["name"]
    got = net.get(f"https://hub.docker.com/v2/repositories/{q(name, '/')}/")
    return [Row("docker", s["name"], "pulls_total", net.today, got["pull_count"]),
            Row("docker", s["name"], "likes", net.today, got["star_count"])]
