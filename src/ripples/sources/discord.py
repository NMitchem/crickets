"""Members of a Discord server, by an invite code that doesn't expire."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"].rsplit("/", 1)[-1]
    got = net.get(f"https://discord.com/api/v10/invites/{q(name)}?with_counts=true")
    return [Row("discord", got.get("guild", {}).get("name", name), "members", net.today, got["approximate_member_count"])]
