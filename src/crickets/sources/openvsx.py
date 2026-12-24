"""All-time downloads and reviews of an Open VSX extension, written as publisher.name."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"]
    got = net.get("https://open-vsx.org/api/" + q(name.replace(".", "/", 1), "/"))
    return [Row("openvsx", name, metric, net.today, got[key]) for key, metric in
            (("downloadCount", "downloads_total"), ("reviewCount", "ratings"), ("averageRating", "rating")) if key in got]
