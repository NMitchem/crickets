"""Daily visitors and page views from the Plausible Stats API (v2). name is the site's domain.

Needs key_env or key_keychain. Set url for a self-hosted Plausible.
"""
from ..model import Row, shift
from ..net import Failed


def fetch(s, net):
    key = net.secret(s)
    if not key:
        raise Failed("needs key_env or key_keychain")
    got = net.get(s.get("url", "https://plausible.io").rstrip("/") + "/api/v2/query", private=True,
                  headers={"Authorization": f"Bearer {key}"},
                  body={"site_id": s["name"], "metrics": ["pageviews", "visitors"], "date_range": [shift(net.today, -90), net.today],
                        "dimensions": ["time:day"], "include": {"time_labels": True}})
    by_day = {label: (0, 0) for label in got.get("meta", {}).get("time_labels", [])}
    by_day.update({r["dimensions"][0]: r["metrics"] for r in got["results"]})
    # leading days with nothing are likely from before the site was tracked
    seen = sorted(d for d, m in by_day.items() if any(m))
    return [Row("plausible", s["name"], metric, d, v) for d, m in by_day.items() if seen and d >= seen[0]
            for metric, v in zip(("views", "visitors"), m)]
