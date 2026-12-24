"""Stack Overflow questions that link to your URL."""
import html

from ..model import Post, utc_day
from ..net import RateLimited, q


def fetch(s, net):
    got = net.get(f"https://api.stackexchange.com/2.3/search/advanced?site=stackoverflow&sort=creation&pagesize=20&url={q(s['url'] + '*')}")
    if got.get("quota_remaining") == 0:
        raise RateLimited("Stack Overflow's daily quota is used up")
    return [Post("stackoverflow", html.unescape(x["title"]), x["link"], utc_day(x["creation_date"]), x.get("score"), x.get("answer_count"))
            for x in got["items"]]
