"""Invented numbers for `crickets --demo` and the picture in the README. No real project or person."""
import math

from .model import Post, Project, Row, days, series, shift

TODAY = "2026-03-20"


def wobble(i, seed):
    return 1 + 0.25 * math.sin(i * 1.7 + seed) + 0.15 * math.sin(i * 0.6 + 2 * seed)


def make(axis, base, seed, bumps=(), weekend=1.0, today=0.4):
    """A daily count with a lift after each post that fades over a few days."""
    out = []
    for i, day in enumerate(axis):
        v = base * wobble(i, seed)
        if (i + 5) % 7 in (0, 1):
            v *= weekend
        for at, height, fade in bumps:
            since = i - axis.index(at)
            if since >= 0:
                v += height * math.exp(-since / fade)
        out.append(round(v * (today if day == TODAY else 1)))
    return out


def rows(source, thing, metric, axis, values):
    return [Row(source, thing, metric, d, v) for d, v in zip(axis, values)]


def projects():
    axis = days(shift(TODAY, -44), TODAY)
    first, second = shift(TODAY, -19), shift(TODAY, -6)

    repo = "example/tidepool"
    views = make(axis, 22, 1, [(first, 260, 2.2), (second, 640, 2.0)])
    stars = make(axis, 1.2, 2, [(first, 24, 2.0), (second, 70, 2.2)])
    downloads = make(axis, 90, 3, [(shift(first, 1), 130, 4), (shift(second, 1), 420, 4)], weekend=0.55)
    a = rows("github", repo, "views", axis, views) + rows("github", repo, "visitors", axis, [round(v * 0.6) for v in views])
    a += rows("github", repo, "new_stars", axis, stars) + [Row("github", repo, "stars", TODAY, 214 + sum(stars))]
    a += rows("pypi", "tidepool", "downloads", axis[:-1], downloads[:-1])
    a += rows("github", repo, "clones", axis, make(axis, 9, 4, [(second, 40, 2)]))
    a += [Row("github", repo, "forks", TODAY, 23), Row("homebrew", "tidepool", "installs_30d", TODAY, 610),
          Row("dependents", "pypi/tidepool", "dependents", TODAY, 7), Row("discord", "Tidepool", "members", TODAY, 182),
          Row("github", repo, "referrer:news.ycombinator.com", TODAY, 912), Row("github", repo, "referrer:google.com", TODAY, 141),
          Row("github", repo, "referrer:lobste.rs", TODAY, 96), Row("hackernews", repo, "front_page", second, 9)]
    a_posts = [
        Post("hackernews", "Show HN: Tidepool, a tide table for your terminal", "https://example.com/hn/1", first + "T15:02:00Z", 61, 24),
        Post("lobsters", "Tidepool 2.0: offline predictions", "https://example.com/l/2", second + "T13:40:00Z", 48, 17),
    ]

    other = "example/kelp"
    kviews = make(axis, 40, 5, [(shift(TODAY, -12), 90, 2)], weekend=0.7)
    kstars = make(axis, 0.8, 6, [(shift(TODAY, -12), 8, 2)])
    b = rows("plausible", "kelp.example", "views", axis, kviews) + rows("plausible", "kelp.example", "visitors", axis, [round(v * 0.45) for v in kviews])
    b += rows("npm", "kelp-cli", "downloads", axis[:-2], make(axis, 310, 7, [(shift(TODAY, -12), 160, 3)], weekend=0.4)[:-2])
    b += rows("github", other, "new_stars", axis, kstars) + [Row("github", other, "stars", TODAY, 96 + sum(kstars))]
    b_posts = [Post("devto", "How kelp caches a build", "https://example.com/d/3", shift(TODAY, -12) + "T09:00:00Z", 33, 5)]

    late = axis[-24:]
    c = rows("docker", "example/anemone", "pulls_total", late, [4100 + 37 * i + round(20 * math.sin(i)) for i in range(len(late))])
    c = [r for r in c if r.date not in (late[9], late[10])]          # two days when nothing was fetched
    c += rows("github", "example/anemone", "views", axis, make(axis, 7, 8))
    c += [Row("github", "example/anemone", "stars", TODAY, 41)]

    # a small, quiet project: 14 days of traffic, one busy day, no new stars
    short = axis[-14:]
    quiet = "example/limpet"
    d = rows("github", quiet, "views", short, [0, 0, 1, 0, 0, 0, 0, 0, 17, 1, 0, 1, 1, 0])
    d += rows("github", quiet, "visitors", short, [0, 0, 1, 0, 0, 0, 0, 0, 3, 1, 0, 1, 1, 0])
    d += rows("github", quiet, "clones", short, [0] * 8 + [1] + [0] * 5)
    d += rows("github", quiet, "new_stars", short, [0] * 14) + [Row("github", quiet, "stars", TODAY, 1)]

    return [Project("tidepool", series(a), a_posts), Project("kelp", series(b), b_posts), Project("anemone", series(c), []), Project("limpet", series(d), [])]
