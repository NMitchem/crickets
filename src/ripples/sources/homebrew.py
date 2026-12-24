"""Installs of a Homebrew core formula, as Homebrew reports them: the last 30 and 365 days."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"]
    got = net.get(f"https://formulae.brew.sh/api/formula/{q(name, '@')}.json")["analytics"]["install"]
    return [Row("homebrew", name, f"installs_{span}", net.today, sum(got[span].values()))
            for span in ("30d", "365d") if got.get(span)]
