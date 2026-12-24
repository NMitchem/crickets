"""Daily downloads for the last year."""
from ..model import Row, shift
from ..net import q


def fetch(s, net):
    name = s["name"]
    got = net.get(f"https://api.npmjs.org/downloads/range/last-year/{q(name, '@/')}")["downloads"]
    days = sorted((d["day"], d["downloads"]) for d in got if d["day"] < net.today)
    while days and days[-1][1] == 0 and days[-1][0] >= shift(net.today, -3):
        days.pop()          # npm shows zero for days it hasn't counted yet
    while days and days[0][1] == 0:
        days.pop(0)         # before the package existed
    return [Row("npm", name, "downloads", day, n) for day, n in days]
