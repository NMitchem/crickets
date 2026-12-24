"""Your dev.to articles, by username. Views aren't public, so only reactions and comments."""
from ..model import Post, utc_time
from ..net import q


def fetch(s, net):
    got = net.get(f"https://dev.to/api/articles?username={q(s['name'])}&per_page=30")
    return [Post("devto", x["title"], x["url"], utc_time(x["published_timestamp"].replace("Z", "+00:00")),
                 x.get("public_reactions_count"), x.get("comments_count")) for x in got]
