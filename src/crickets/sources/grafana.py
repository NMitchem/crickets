"""One line per day from any Prometheus or Loki query, through Grafana's /api/ds/query.

  [[project.grafana]]
  url = "https://grafana.example.com"
  datasource = "the data source uid"
  query = 'sum(increase(signups_total[1d]))'
  label = "sign-ups"
  kind = "count"              # count: each day's query result is that day's number; gauge: a level
  key_env = "GRAFANA_TOKEN"   # or key_keychain; leave out for anonymous access
"""
from ..model import Row, shift, utc_day
from ..net import Failed


def fetch(s, net):
    kind, label = s.get("kind", "gauge"), s.get("label") or s["query"][:40]
    token = net.secret(s)
    midnight = utc_day_ms(net.today)
    body = {"from": str(midnight - int(s.get("days", 90)) * 86_400_000), "to": str(midnight), "queries": [{
        "refId": "A", "datasource": {"uid": s["datasource"]}, "expr": s["query"], "range": True, "instant": False,
        "queryType": "range", "interval": "1d", "step": "1d", "intervalMs": 86_400_000, "maxDataPoints": 1000}]}
    got = net.get(s["url"].rstrip("/") + "/api/ds/query", body=body, private=bool(token),
                  headers={"Authorization": f"Bearer {token}"} if token else None)["results"]["A"]
    if got.get("error"):
        raise Failed(net.redact(f"Grafana: {got['error'][:160]}"))
    by_day = {}
    for frame in got.get("frames", []):
        fields = [f["type"] for f in frame["schema"]["fields"]]
        if "time" not in fields or "number" not in fields:
            continue
        values = frame["data"]["values"]
        for t, v in zip(values[fields.index("time")], values[fields.index("number")]):
            if v is not None and v == v:
                # the point at midnight describes the day that just ended
                day = utc_day((t - 1) / 1000)
                by_day[day] = by_day.get(day, 0) + v
    return [Row("grafana", label, f"{kind}:{label}", d, round(v, 3)) for d, v in by_day.items() if d >= shift(net.today, -400)]


def utc_day_ms(day):
    import datetime as dt
    return int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
