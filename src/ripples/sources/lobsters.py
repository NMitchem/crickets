"""Lobsters stories: by username (name), or newest links to your site (url).

Lobsters has no search by URL, so a link is only seen while it is among the newest for its domain.
"""
from ..model import Post, utc_time
from ..net import NotFound, q
from .hackernews import points_to


def fetch(s, net):
    link = s.get("url")
    path = f"domains/{q(link.split('/')[0])}" if link else f"~{q(s['name'])}/stories"
    try:
        got = net.get(f"https://lobste.rs/{path}.json")
    except NotFound:
        if link:
            return []           # nobody has linked to this domain
        raise
    return [Post("lobsters", x["title"], x.get("short_id_url") or x["comments_url"], utc_time(x["created_at"]),
                 x.get("score"), x.get("comment_count")) for x in got if not link or points_to(x.get("url"), link)]
