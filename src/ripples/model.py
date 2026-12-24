"""Numbers, posts, and the sums worth showing. Nothing here fetches, stores or draws.

Days are UTC days, as the registries count them. A day that isn't recorded is unknown, never zero.
"""
import datetime as dt
import re
from typing import NamedTuple


class Row(NamedTuple):
    source: str
    thing: str
    metric: str
    date: str           # YYYY-MM-DD, UTC
    value: float


class Post(NamedTuple):
    source: str
    title: str
    url: str
    date: str           # YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ, UTC
    points: int | None = None
    comments: int | None = None


# metric: (kind, lane, words). The kind says what the number means:
#   daily   what happened that day; days add up
#   total   a running total or a level; a day's change needs that day and the one before
#   rolling the site's own "last N days"; never added up or subtracted
#   rank    a position, where smaller is better
METRICS = {
    "views": ("daily", "visits", "views"),
    "visitors": ("daily", "visits", "visitors"),
    "downloads": ("daily", "installs", "downloads"),
    "clones": ("daily", "installs", "clones"),
    "cloners": ("daily", "installs", "cloners"),
    "new_stars": ("daily", "stars", "new stars"),
    "downloads_total": ("total", "installs", "downloads, all time"),
    "release_downloads": ("total", "installs", "release downloads"),
    "installs_total": ("total", "installs", "installs, all time"),
    "pulls_total": ("total", "installs", "pulls, all time"),
    "users": ("total", "installs", "daily users"),
    "stars": ("total", "stars", "stars"),
    "likes": ("total", "stars", "likes"),
    "forks": ("total", "other", "forks"),
    "dependents": ("total", "other", "packages depending on it"),
    "ratings": ("total", "other", "ratings"),
    "rating": ("total", "other", "average rating"),
    "members": ("total", "other", "members"),
    "downloads_7d": ("rolling", "installs", "downloads, last 7 days"),
    "downloads_30d": ("rolling", "installs", "downloads, last 30 days"),
    "downloads_90d": ("rolling", "installs", "downloads, last 90 days"),
    "installs_30d": ("rolling", "installs", "installs, last 30 days"),
    "installs_365d": ("rolling", "installs", "installs, last 365 days"),
    "front_page": ("rank", "other", "front page position"),
}

SOURCE_NAMES = {
    "github": "GitHub", "npm": "npm", "pypi": "PyPI", "crates": "crates.io", "homebrew": "Homebrew", "docker": "Docker Hub",
    "rubygems": "RubyGems", "packagist": "Packagist", "nuget": "NuGet", "hex": "Hex", "conda": "conda", "vscode": "VS Code",
    "openvsx": "Open VSX", "jetbrains": "JetBrains", "firefox": "Firefox", "huggingface": "Hugging Face", "appstore": "App Store",
    "discord": "Discord", "dependents": "Dependents", "hackernews": "Hacker News", "lobsters": "Lobsters", "devto": "dev.to",
    "stackoverflow": "Stack Overflow", "grafana": "Grafana", "plausible": "Plausible", "umami": "Umami", "vercel": "Vercel",
}

# Download counts that machines inflate. PyPI is asked for numbers without mirrors, but CI still counts.
INFLATED = {"npm", "pypi", "crates", "docker", "rubygems", "packagist", "nuget", "hex", "conda", "huggingface"}
SIDEKICKS = {"views": "visitors", "clones": "cloners"}       # shown beside the main number, not charted
LANES = ("visits", "installs", "stars", "other")


def kind(metric):
    if metric.startswith("count:"):
        return "daily"
    if metric.startswith("gauge:"):
        return "total"
    if metric.startswith(("referrer:", "page:")):
        return "rolling"
    return METRICS.get(metric, ("total",))[0]


def lane(metric):
    return METRICS.get(metric, ("", "other"))[1]


def words(metric):
    if ":" in metric:
        return metric.split(":", 1)[1]
    return METRICS[metric][2] if metric in METRICS else metric.replace("_", " ")


def inflated(source, metric):
    if metric in ("clones", "cloners", "release_downloads"):
        return True
    return source in INFLATED and lane(metric) == "installs"


ONE = ("view", "visitor", "download", "clone", "cloner", "star", "install", "pull", "fork", "rating", "member", "like", "user")


def noun(words, v):
    """The words for this many: "views" for 2, "view" for 1."""
    if v == 1:
        for one in ONE:
            words = re.sub(rf"\b{one}s\b", one, words, count=1)
    return words


def plural(v, word):
    return f"{number(v)} {word}{'' if v == 1 else 's'}"


def utc_day(when):
    """The UTC day of a unix time, a date, or an ISO time with any offset."""
    if isinstance(when, (int, float)):
        return dt.datetime.fromtimestamp(when, dt.timezone.utc).date().isoformat()
    return utc_time(when)[:10]


def utc_time(when):
    if len(when) == 10:
        return dt.date.fromisoformat(when).isoformat()
    t = dt.datetime.fromisoformat(when)
    if t.tzinfo:
        t = t.astimezone(dt.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def shift(day, n):
    return (dt.date.fromisoformat(day) + dt.timedelta(days=n)).isoformat()


def days(first, last):
    out = []
    while first <= last:
        out.append(first)
        first = shift(first, 1)
    return out


def nice_day(day):
    d = dt.date.fromisoformat(day[:10])
    return f"{d.day} {d:%b}"


def number(v):
    if v is None:
        return "unknown"
    if abs(v) >= 1e9:
        return f"{v / 1e9:.1f}B"
    if abs(v) >= 1e6:
        return f"{v / 1e6:.1f}M"
    if abs(v) >= 1e4:
        return f"{v / 1e3:.0f}k"
    return f"{v:,.0f}" if v == int(v) else f"{v:,.1f}"


class Series(NamedTuple):
    source: str
    thing: str
    metric: str
    values: dict        # day: value, only the days that were recorded

    @property
    def kind(self):
        return kind(self.metric)

    @property
    def title(self):
        if self.source == "grafana":
            return words(self.metric)
        return f"{SOURCE_NAMES.get(self.source, self.source)} {words(self.metric)}"

    def amount(self, v):
        return f"{number(v)} {noun(self.title, v)}"

    def change(self, day):
        """What a total did on one day, if that day and the one before were both recorded."""
        a, b = self.values.get(shift(day, -1)), self.values.get(day)
        return None if a is None or b is None else b - a

    def over(self, first, last):
        """What happened from first to last, or None if any day needed for that is missing."""
        if self.kind == "daily":
            got = [self.values.get(d) for d in days(first, last)]
            return None if None in got else sum(got)
        a, b = self.values.get(shift(first, -1)), self.values.get(last)
        return None if a is None or b is None else b - a

    def latest(self):
        day = max(self.values)
        return day, self.values[day]


def series(rows):
    out = {}
    for r in rows:
        out.setdefault((r.source, r.thing, r.metric), {})[r.date] = r.value
    return [Series(*k, v) for k, v in out.items()]


def charts(all_series):
    """The series worth a chart of their own, visits first, then installs, stars and the rest."""
    have = {(s.source, s.thing, s.metric) for s in all_series}

    def wanted(s):
        if s.kind not in ("daily", "total") or len(s.values) < 2:
            return False
        if s.metric in SIDEKICKS.values():
            return False
        if s.metric == "stars" and (s.source, s.thing, "new_stars") in have:
            return False
        return s.metric not in ("forks", "ratings", "rating", "likes")

    def order(s):
        size = sum(s.values.values()) if s.kind == "daily" else max(s.values.values())
        # site analytics before the repository page, installs before clones, real days before totals
        return (LANES.index(lane(s.metric)), s.metric == "clones", s.kind != "daily", s.source == "github", -size)

    return sorted(filter(wanted, all_series), key=order)


def week(s, today):
    """The last seven complete days with data against the seven before. None if the data is older than that."""
    complete = [d for d in s.values if d < today]
    if not complete or max(complete) < shift(today, -4):
        return None
    end = max(complete)
    return {"to": end, "this": s.over(shift(end, -6), end), "before": s.over(shift(end, -13), shift(end, -7))}


def around(s, day, today):
    """Three days before a post against the post's day and the two after it. Only complete days count."""
    before = s.over(shift(day, -3), shift(day, -1))
    after = s.over(day, shift(day, 2)) if shift(day, 2) < today else None
    return {"before": before, "after": after, "waiting": shift(day, 2) >= today}


def stars_now(all_series):
    got = [s.latest()[1] for s in all_series if s.source == "github" and s.metric == "stars"]
    return int(sum(got)) if got else None


def real(now, before):
    """A difference worth a sentence: three or more, and a fifth of what was there."""
    return abs(now - before) >= max(3, 0.2 * abs(before))


def week_sentence(s, w):
    """What a week did, or None if it isn't fully recorded."""
    if not w or w["this"] is None:
        return None
    if s.kind == "total":
        level = f"{s.amount(s.values[w['to']])} on {nice_day(w['to'])}"
        change = w["this"]
        return f"{level}, {'up' if change > 0 else 'down'} {number(abs(change))} in a week" if change else level
    if w["before"] is None:
        return None
    return f"{s.amount(w['this'])} in the week to {nice_day(w['to'])}, {rose(w['this'], w['before'])} {number(w['before'])}"


def rose(a, b):
    return "up from" if a > b else "down from" if a < b else "the same as"


class Project(NamedTuple):
    name: str
    series: list
    posts: list


def post_effect(shown, posts, today):
    """(how big, sentence) for the newest post of the last 30 days that something clearly rose after, or None."""
    for p in sorted(posts, key=lambda p: p.date, reverse=True):
        day = p.date[:10]
        if day < shift(today, -30) or day > today:
            continue
        for s in shown:
            a = around(s, day, today)
            if a["before"] is None or a["after"] is None or a["after"] <= a["before"] or not real(a["after"], a["before"]):
                continue
            title = p.title if len(p.title) <= 40 else p.title[:39].rstrip() + "…"
            return ((a["after"] - a["before"]) / (a["before"] + 10),
                    f"In the three days after “{title}” ({nice_day(day)}): {s.amount(a['after'])}, up from {number(a['before'])}")


def recorded(s, today):
    """The complete days of the last 30 that have a number."""
    return {d: v for d, v in s.values.items() if shift(today, -30) <= d < today}


def plain_sentence(shown, today):
    """When nothing clearly changed: the busiest day, or how quiet it was. Needs no earlier week."""
    for s in shown:
        got = recorded(s, today)
        if s.kind != "daily" or not sum(got.values()):
            continue
        total, end = sum(got.values()), max(got)
        week_days = [d for d in got if d > shift(end, -7)]
        in_week = sum(got[d] for d in week_days)
        peak = max(got, key=lambda d: (got[d], d))
        current = len(week_days) == 7 and end >= shift(today, -4)
        spike_before = peak not in week_days and got[peak] >= 3 and got[peak] > in_week
        if current and in_week and not spike_before:
            if in_week >= 50:
                return f"{s.amount(in_week)} in the week to {nice_day(end)}"
            top = max(week_days, key=lambda d: (got[d], d))
            most = f", on {nice_day(top)}" if got[top] == in_week else f", most on {nice_day(top)}" if got[top] > 1 else ""
            return f"A quiet week: {s.amount(in_week)}{most}"
        if got[peak] >= 3:
            return f"Busiest day: {s.amount(got[peak])} on {nice_day(peak)}"
        return f"A quiet stretch: {s.amount(total)} in {len(got)} days"
    for s in shown:
        if s.kind == "total" and s.latest()[1]:
            day, v = s.latest()
            return f"{s.amount(v)} on {nice_day(day)}"


def headline(all_series, posts, today):
    """One true sentence about a project: a post's effect, then a real change, then the busiest day or a quiet week."""
    shown = charts(all_series)
    effect = post_effect(shown, posts, today)
    if effect:
        return effect[1]
    for s in shown:
        w = week(s, today)
        if not w or w["this"] is None:
            continue
        if s.kind == "total" and real(w["this"], 0) and s.values[w["to"]]:
            return week_sentence(s, w)
        if s.kind == "daily" and w["before"] is not None and w["this"] and real(w["this"], w["before"]):
            return week_sentence(s, w)
    said = plain_sentence(shown, today)
    if said:
        return said
    if shown:
        days_known = max(len(recorded(s, today)) for s in shown)
        return f"A quiet stretch: nothing new in the {days_known} days recorded" if days_known > 1 else "Not enough days recorded yet"
    if all_series:
        return "Today's numbers are recorded. Changes appear once there is a second day"
    return "Nothing recorded yet"


def overview_headline(projects, today):
    effects, rises, visits = [], [], []
    for p in projects:
        shown = charts(p.series)
        effect = post_effect(shown, p.posts, today)
        if effect:
            effects.append((effect[0], f"{p.name}: {effect[1][0].lower()}{effect[1][1:]}"))
        for s in [x for x in shown if x.kind == "daily"]:       # totals and levels don't compare as rises
            w = week(s, today)
            if w and w["this"] is not None and w["before"] is not None and w["this"] > w["before"] and real(w["this"], w["before"]):
                rises.append(((w["this"] - w["before"]) / (w["before"] + 10), f"{p.name} rose most: {week_sentence(s, w)}"))
        for s in [x for x in shown if x.kind == "daily" and lane(x.metric) == "visits"][:1]:
            got, w = recorded(s, today), week(s, today)
            if w and w["this"]:
                visits.append((w["this"], f"{p.name} had the most visits: {s.amount(w['this'])} in the week to {nice_day(w['to'])}"))
            elif sum(got.values()):
                visits.append((sum(got.values()), f"{p.name} had the most visits: {s.amount(sum(got.values()))} in {len(got)} days"))
    for found in (effects, rises, visits):
        if found:
            return max(found, key=lambda x: x[0])[1]
    for p in projects:
        said = plain_sentence(charts(p.series), today)
        if said:
            return f"{p.name}: {said[0].lower()}{said[1:]}"
    return "A quiet week across your projects" if any(p.series for p in projects) else "Nothing recorded yet"


def snapshot(projects):
    """What to remember so that the next look can say what changed."""
    return {p.name: {"stars": stars_now(p.series), "posts": [x.url for x in p.posts]} for p in projects}


def since(projects, seen):
    """New stars and posts since the snapshot, as short phrases. Empty if nothing is known to have changed."""
    stars, posts = 0, 0
    for p in projects:
        old = seen.get(p.name)
        if not old:
            continue
        now = stars_now(p.series)
        if now is not None and old.get("stars") is not None:
            stars += now - old["stars"]
        posts += len({x.url for x in p.posts} - set(old.get("posts", [])))
    out = []
    if stars:
        out.append(f"{stars:+d} star{'s' * (abs(stars) != 1)}")
    if posts:
        out.append(f"{posts} new post{'s' * (posts != 1)}")
    return out


def as_dict(projects, today, notes=()):
    out = []
    for p in projects:
        shown = charts(p.series)
        out.append({
            "name": p.name,
            "headline": headline(p.series, p.posts, today),
            "series": [{"source": s.source, "thing": s.thing, "metric": s.metric, "kind": s.kind,
                        "inflated_by_bots": inflated(s.source, s.metric), "latest_date": s.latest()[0], "latest": s.latest()[1],
                        "week": week(s, today) if s.kind in ("daily", "total") else None,
                        "days": dict(sorted(s.values.items()))} for s in p.series],
            "posts": [dict(x._asdict(), around={f"{s.source}/{s.thing}/{s.metric}": around(s, x.date[:10], today) for s in shown})
                      for x in p.posts],
        })
    return {"today": today, "days_are": "UTC", "headline": overview_headline(projects, today), "projects": out, "notes": list(notes)}


def as_text(projects, today, notes=()):
    """A short summary for an agent."""
    out = [overview_headline(projects, today) if len(projects) > 1 else ""]
    for p in projects:
        out.append(f"\n{p.name}: {headline(p.series, p.posts, today)}")
        for s in charts(p.series):
            w = week(s, today)
            last_day, last = s.latest()
            line = f"  {s.title} ({s.thing}): "
            if w and w["this"] is not None and s.kind == "total":
                line += f"{number(last)} on {last_day}, {w['this']:+,.0f} in the week to {w['to']}"
            elif w and w["this"] is not None:
                line += f"{number(w['this'])} in the week to {w['to']}" + (f", {number(w['before'])} the week before" if w["before"] is not None else "")
            else:
                line += f"{number(last)} on {last_day}; no full week recorded"
            out.append(line + ("  [counts bots, CI, mirrors]" if inflated(s.source, s.metric) else ""))
        charted = {(s.source, s.thing, s.metric) for s in charts(p.series)}
        now = [f"{plural(s.latest()[1], 'dependent')} of {s.thing}" if s.metric == "dependents" else f"{s.title} {number(s.latest()[1])}" for s in p.series
               if (s.source, s.thing, s.metric) not in charted and s.kind in ("total", "rolling") and not s.metric.startswith(("referrer:", "page:"))]
        if now:
            out.append("  Latest: " + "; ".join(now))
        for x in sorted(p.posts, key=lambda x: x.date, reverse=True)[:5]:
            score = f", {plural(x.points, 'point')}, {plural(x.comments or 0, 'comment')}" if x.points is not None else ""
            out.append(f"  Post {x.date[:10]} {SOURCE_NAMES.get(x.source, x.source)}: {x.title}{score} {x.url}")
    out += [f"Note: {n}" for n in notes]
    return "\n".join(out).strip()
