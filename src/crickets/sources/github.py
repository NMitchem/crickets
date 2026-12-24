"""Stars over time, views, clones, referrers, popular pages, release downloads and forks, through your gh login.

GitHub keeps traffic for 14 days, and only shows it to people with push access.
"""
import json

from ..model import Row, days, shift, utc_day
from ..net import Failed, NotFound, RateLimited, q


def api(net, path, *args):
    r = net.run(["gh", "api", path, *args], check=False)
    if r.returncode:
        err = (r.stderr or "").strip()
        if "HTTP 404" in err:
            raise NotFound("not found")
        if "gh auth login" in err or "GH_TOKEN" in err:
            raise Failed("gh isn't signed in; run: gh auth login")
        if "rate limit" in err.lower():
            raise RateLimited("GitHub's rate limit is used up; try again later")
        raise Failed(net.redact(err.splitlines()[-1][:160] if err else "gh failed"))
    return json.loads(r.stdout)


def stars(net, repo, count, created):
    """New stars per day, read from the newest pages of the stargazer list (500 stars at most)."""
    last = max(1, (count + 99) // 100)
    first = max(1, last - 4)
    got = []
    for page in range(first, last + 1):
        got += [utc_day(x["starred_at"]) for x in
                api(net, f"repos/{repo}/stargazers?per_page=100&page={page}", "-H", "Accept: application/vnd.github.star+json")]
    if first > 1:
        start = shift(min(got), 1)      # the oldest day read may be only partly there
    else:
        start = created
    start = max(start, shift(net.today, -365))
    by_day = {d: 0 for d in days(start, net.today)}
    for d in got:
        if d in by_day:
            by_day[d] += 1
    return [Row("github", repo, "new_stars", d, n) for d, n in by_day.items()]


def fetch(s, net):
    repo = q(s["name"], "/")
    info = api(net, f"repos/{repo}")
    rows = [Row("github", repo, "stars", net.today, info["stargazers_count"]),
            Row("github", repo, "forks", net.today, info["forks_count"])]

    def part(what, fn):
        try:
            rows.extend(fn())
        except RateLimited:
            raise
        except (Failed, KeyError, ValueError) as e:
            why = "needs push access" if "HTTP 403" in str(e) else str(e)
            if isinstance(e, NotFound) and what == "star history":
                why = "GitHub only lists who starred a repository to people with access to it"
            net.note(f"github {repo}: no {what} ({why})")

    def traffic(kind, total, uniques):
        got = api(net, f"repos/{repo}/traffic/{kind}")[kind]
        by_day = {x["timestamp"][:10]: (x["count"], x["uniques"]) for x in got}
        # a day left out of the 14 had none; yesterday and today may simply not be counted yet
        end = max([shift(net.today, -2), *by_day])
        out = []
        for d in days(max(shift(net.today, -13), utc_day(info["created_at"])), end):
            n, u = by_day.get(d, (0, 0))
            out += [Row("github", repo, total, d, n), Row("github", repo, uniques, d, u)]
        return out

    def popular(path, prefix, key):
        return [Row("github", repo, f"{prefix}:{x[key]}", net.today, x["count"]) for x in api(net, f"repos/{repo}/traffic/popular/{path}")]

    def releases():
        got = api(net, f"repos/{repo}/releases?per_page=100")
        if not got:
            return []
        return [Row("github", repo, "release_downloads", net.today, sum(a["download_count"] for r in got for a in r["assets"]))]

    part("star history", lambda: stars(net, repo, info["stargazers_count"], utc_day(info["created_at"])))
    part("views", lambda: traffic("views", "views", "visitors"))
    if not any("no views" in n and repo in n for n in net.notes):
        part("clones", lambda: traffic("clones", "clones", "cloners"))
        part("referrers", lambda: popular("referrers", "referrer", "referrer"))
        part("popular pages", lambda: popular("paths", "page", "path"))
    part("releases", releases)
    return rows
