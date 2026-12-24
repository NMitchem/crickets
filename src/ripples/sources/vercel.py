"""Daily page views and visitors from Vercel Web Analytics, through your vercel login. name is the project."""
import json

from ..model import Row


def fetch(s, net):
    name = s["name"]
    out = []
    for metric, extra in (("views", []), ("visitors", ["-a", "unique/visitor_id"])):
        r = net.run(["vercel", "metrics", "vercel.analytics_pageview.count", "--prod", "--json", "-s", "30d", "-g", "1d",
                     "--project", name, *extra], timeout=30)
        data = json.loads(r.stdout)["data"]
        rows = [Row("vercel", name, metric, x["timestamp"][:10],
                    next(v for k, v in x.items() if k.startswith("vercel_analytics"))) for x in data]
        out += sorted(rows, key=lambda x: x.date)[1:]       # the first day of the window is cut short
    return out
