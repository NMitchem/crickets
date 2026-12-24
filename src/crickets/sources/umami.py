"""Daily page views and sessions from Umami. name is the website id.

Umami Cloud: give key_env or key_keychain (an API key). Self-hosted: also set url; the secret is a bearer token.
"""
import datetime as dt

from ..model import Row, days, shift
from ..net import Failed, q


def fetch(s, net):
    key = net.secret(s)
    if not key:
        raise Failed("needs key_env or key_keychain")
    if s.get("url"):
        base, headers = s["url"].rstrip("/") + "/api", {"Authorization": f"Bearer {key}"}
    else:
        base, headers = "https://api.umami.is/v1", {"x-umami-api-key": key}
    ms = lambda day: int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    got = net.get(f"{base}/websites/{q(s['name'])}/pageviews?startAt={ms(shift(net.today, -90))}&endAt={ms(shift(net.today, 1)) - 1}"
                  "&unit=day&timezone=UTC", headers=headers, private=True)
    out = []
    for field, metric in (("pageviews", "views"), ("sessions", "visitors")):
        by_day = {x["x"][:10]: x["y"] for x in got[field]}
        if by_day:          # between the first and last day it reports, a day left out had none
            out += [Row("umami", s["name"], metric, d, by_day.get(d, 0)) for d in days(min(by_day), max(by_day))]
    return out
