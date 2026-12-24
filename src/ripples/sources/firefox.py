"""Weekly downloads, daily users and ratings of a Firefox add-on, by its slug."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"]
    got = net.get(f"https://addons.mozilla.org/api/v5/addons/addon/{q(name)}/")
    return [Row("firefox", name, "downloads_7d", net.today, got["weekly_downloads"]),
            Row("firefox", name, "users", net.today, got["average_daily_users"]),
            Row("firefox", name, "ratings", net.today, got["ratings"]["count"])]
