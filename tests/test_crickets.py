"""No test here touches the network: every source is given invented answers in the shape of the real ones."""
import email.message, io, json, re, subprocess, sys, threading, urllib.error
from pathlib import Path

import pytest

from crickets import __version__, cli, config, demo, fetch, model, sources, view
from crickets.config import Job
from crickets.model import Post, Row, Series
from crickets.net import Failed, Net, NotFound, RateLimited
from crickets.store import Store
from crickets.view import App

TODAY = "2026-03-20"
DATA = Path(__file__).parent / "data"


def data(name):
    return json.loads((DATA / name).read_text())


class Fake(Net):
    """A Net that answers from a table: a part of the URL or command -> a value or an exception."""

    def __init__(self, answers):
        super().__init__(TODAY)
        self.answers, self.asked = answers, []

    def find(self, what):
        self.asked.append(what)
        for part, value in self.answers.items():
            if part in what:
                if isinstance(value, Exception):
                    raise value
                return value
        raise NotFound("not found")

    def get(self, url, headers=None, body=None, private=False):
        self.sent = {"headers": headers, "body": body, "private": private}
        return self.find(url)

    def run(self, args, check=True, timeout=15):
        value = self.find(" ".join(args))
        code, out, err = value if isinstance(value, tuple) else (0, json.dumps(value), "")
        return subprocess.CompletedProcess(args, code, out, err)


def days(rows, metric):
    return {r.date: r.value for r in rows if r.metric == metric}


def test_a_missing_day_is_unknown_not_zero():
    s = Series("npm", "x", "downloads", {"2026-03-10": 4, "2026-03-12": 0})
    assert s.over("2026-03-10", "2026-03-12") is None
    assert s.over("2026-03-12", "2026-03-12") == 0
    assert model.week(s, TODAY) is None             # the newest number is too old to call it this week


def test_a_total_changes_only_between_two_recorded_days_and_may_go_down():
    s = Series("docker", "x", "pulls_total", {"2026-03-10": 100, "2026-03-11": 90, "2026-03-13": 95})
    assert s.change("2026-03-11") == -10
    assert s.change("2026-03-13") is None and s.change("2026-03-10") is None
    assert model.week_sentence(s, {"to": "2026-03-13", "this": -5, "before": None}) == "95 Docker Hub pulls, all time on 13 Mar, down 5 in a week"


def test_before_and_after_a_post_needs_every_day_and_says_when_it_is_too_early():
    s = Series("github", "r", "views", {d: 1 if d < "2026-03-10" else 10 for d in model.days("2026-03-01", "2026-03-19")})
    assert model.around(s, "2026-03-10", TODAY) == {"before": 3, "after": 30, "waiting": False}
    assert model.around(s, "2026-03-18", TODAY) == {"before": 30, "after": None, "waiting": True}
    del s.values["2026-03-08"]
    assert model.around(s, "2026-03-10", TODAY)["before"] is None


def test_days_are_utc():
    assert model.utc_day("2026-03-01T23:30:00-05:00") == "2026-03-02"
    assert model.utc_day("2026-03-02T00:30:00+01:00") == "2026-03-01"
    assert model.utc_day("2026-03-01T23:59:59Z") == "2026-03-01"
    assert model.utc_day(0) == "1970-01-01"


def test_headline_says_after_and_never_because():
    for p in demo.projects():
        said = model.headline(p.series, p.posts, demo.TODAY)
        assert "because" not in said.lower()
    assert "after" in model.headline(demo.projects()[0].series, demo.projects()[0].posts, demo.TODAY).lower()
    assert model.headline([], [], TODAY) == "Nothing recorded yet"


def quiet(**values):
    """14 days up to yesterday, as GitHub gives them."""
    axis = model.days("2026-03-07", "2026-03-19")
    return [Series("github", "r", metric, dict(zip(axis, v))) for metric, v in values.items()]


def test_a_headline_never_leads_with_zero_or_a_change_of_one_or_two():
    views = [0, 0, 0, 0, 0, 0, 0, 0, 0, 17, 1, 2, 1]
    small = quiet(views=views, new_stars=[0] * 13)
    assert model.headline(small, [], TODAY) == "A quiet week: 21 GitHub views, most on 16 Mar"
    one_star = quiet(new_stars=[0] * 12 + [1])
    assert model.headline(one_star, [], TODAY) == "A quiet week: 1 GitHub new star, on 19 Mar"
    assert model.headline(quiet(new_stars=[0] * 13), [], TODAY) == "A quiet stretch: nothing new in the 13 days recorded"
    early = quiet(views=[9] + [0] * 12)
    assert model.headline(early, [], TODAY) == "Busiest day: 9 GitHub views on 7 Mar"
    projects = [model.Project("a", one_star, []), model.Project("b", quiet(views=[8] * 13), [])]
    assert model.overview_headline(projects, TODAY) == "b had the most visits: 56 GitHub views in the week to 19 Mar"


def test_one_of_something_is_singular(capsys):
    s = Series("github", "r", "clones", {"2026-03-19": 1})
    assert s.amount(1) == "1 GitHub clone" and s.amount(2) == "2 GitHub clones"
    text = model.as_text(demo.projects(), demo.TODAY)
    assert "1 GitHub views" not in text and "1 stars" not in text


def test_fetching_twice_changes_nothing_and_the_best_rank_is_kept(tmp_path):
    store = Store(str(tmp_path / "a.db"))
    for rank in (9, 4, 12):
        store.add("p", [Row("npm", "x", "downloads", TODAY, 5), Row("hackernews", "u", "front_page", TODAY, rank),
                        Post("hackernews", "T", "https://example.com/1", "2026-03-01T00:00:00Z", rank, 1)])
    p, = store.projects()
    assert {s.metric: s.values[TODAY] for s in p.series} == {"downloads": 5, "front_page": 4}
    assert len(p.posts) == 1 and p.posts[0].points == 12


def test_a_post_marked_by_hand_keeps_its_title_and_gains_the_points(tmp_path):
    store = Store(str(tmp_path / "a.db"))
    store.add("", [Post("hackernews", "mine", "https://example.com/1", "2026-03-01")], by_hand=True)
    store.add("p", [Row("npm", "x", "downloads", TODAY, 5)])
    store.add("", [Post("hackernews", "theirs", "https://example.com/1", "2026-03-02T00:00:00Z", 3, 0)])
    got, = store.projects(["p"])
    assert (got.posts[0].title, got.posts[0].date, got.posts[0].points) == ("mine", "2026-03-01", 3)
    assert store.remove_post("https://example.com/1") == 1


def test_npm_leaves_out_days_not_counted_yet():
    rows = sources.load("npm")({"name": "tidepool"}, Fake({"downloads/range": data("npm.json")}))
    assert days(rows, "downloads") == {"2026-03-11": 12, "2026-03-12": 0, "2026-03-13": 30, "2026-03-18": 44}


def test_crates_adds_versions_and_fills_the_days_it_reports():
    net = Fake({"/downloads": data("crates.json"), "include=": {"crate": {"downloads": 900}}})
    rows = sources.load("crates")({"name": "tidepool"}, net)
    assert days(rows, "downloads") == {"2026-03-15": 14, "2026-03-16": 0, "2026-03-17": 0, "2026-03-18": 3}


def test_hacker_news_matches_the_url_itself_and_reports_the_front_page():
    net = Fake({"algolia": data("hn.json"), "topstories": [7, 101, 9]})
    got = sources.load("hackernews")({"url": "github.com/example/tidepool"}, net)
    assert [x.title for x in got if isinstance(x, Post)] == ["Show HN: Tidepool"]
    assert [x.value for x in got if isinstance(x, Row)] == [2]


def test_grafana_sums_series_dates_each_point_to_the_day_it_covers_and_keeps_the_token_in_one_header(monkeypatch):
    monkeypatch.setenv("G_TOKEN", "s3cret")
    net = Fake({"/api/ds/query": data("grafana.json")})
    settings = {"url": "https://g.example.com/", "datasource": "u", "query": "q", "label": "sign-ups", "kind": "count", "key_env": "G_TOKEN"}
    rows = sources.load("grafana")(settings, net)
    assert days(rows, "count:sign-ups") == {"2026-03-16": 7, "2026-03-18": 5}
    assert net.sent["private"] and net.sent["headers"] == {"Authorization": "Bearer s3cret"}
    assert "s3cret" not in json.dumps(net.sent["body"]) and net.redact("bad s3cret") == "bad [secret]"


def test_plausible_and_umami_and_vercel(monkeypatch):
    monkeypatch.setenv("K", "s3cret")
    plausible = {"results": [{"dimensions": ["2026-03-18"], "metrics": [9, 4]}], "meta": {"time_labels": ["2026-03-17", "2026-03-18", "2026-03-19"]}}
    rows = sources.load("plausible")({"name": "example.com", "key_env": "K"}, Fake({"/api/v2/query": plausible}))
    assert days(rows, "views") == {"2026-03-18": 9, "2026-03-19": 0}
    umami = {"pageviews": [{"x": "2026-03-16T00:00:00Z", "y": 3}, {"x": "2026-03-18 00:00:00", "y": 1}], "sessions": []}
    rows = sources.load("umami")({"name": "id", "key_env": "K"}, Fake({"api.umami.is/v1/websites/id/pageviews": umami}))
    assert days(rows, "views") == {"2026-03-16": 3, "2026-03-17": 0, "2026-03-18": 1}
    vercel = {"data": [{"timestamp": f"2026-03-{d}T00:00:00Z", "vercel_analytics_pageview_count_sum": d} for d in (16, 17, 18)]}
    assert days(sources.load("vercel")({"name": "site"}, Fake({"vercel metrics": vercel})), "views") == {"2026-03-17": 17, "2026-03-18": 18}


def github_answers(**changes):
    star = lambda d: {"starred_at": f"2026-03-{d}T10:00:00Z", "user": {}}
    answers = {
        "traffic/views": {"views": [{"timestamp": "2026-03-17T00:00:00Z", "count": 8, "uniques": 5}]},
        "traffic/clones": {"clones": []},
        "popular/referrers": [{"referrer": "news.ycombinator.com", "count": 40, "uniques": 30}],
        "popular/paths": [],
        "stargazers": [star(16), star(18), star(18)],
        "releases": [{"assets": [{"download_count": 4}, {"download_count": 6}]}],
        "repos/example/tidepool": {"stargazers_count": 3, "forks_count": 1, "created_at": "2026-03-15T00:00:00Z"},
    }
    return {**answers, **changes}


def test_github_keeps_stars_by_day_and_traffic():
    rows = sources.load("github")({"name": "example/tidepool"}, Fake(github_answers()))
    assert days(rows, "new_stars") == {"2026-03-15": 0, "2026-03-16": 1, "2026-03-17": 0, "2026-03-18": 2, "2026-03-19": 0, "2026-03-20": 0}
    assert days(rows, "views") == {"2026-03-15": 0, "2026-03-16": 0, "2026-03-17": 8, "2026-03-18": 0}
    assert days(rows, "release_downloads") == {TODAY: 10}
    assert days(rows, "referrer:news.ycombinator.com") == {TODAY: 40}


def test_github_without_push_access_still_gives_what_it_can():
    denied = (1, "", "gh: Must have push access to repository (HTTP 403)")
    net = Fake(github_answers(**{"traffic/views": denied, "stargazers": (1, "", "gh: Not Found (HTTP 404)")}))
    rows = sources.load("github")({"name": "example/tidepool"}, net)
    assert days(rows, "stars") == {TODAY: 3} and not days(rows, "views") and not days(rows, "new_stars")
    assert any("needs push access" in n for n in net.notes) and any("people with access" in n for n in net.notes)


@pytest.mark.parametrize("name,answer,expected", [
    ("pypi", {"data": [{"category": "without_mirrors", "date": "2026-03-19", "downloads": 3}]}, {"downloads": 3}),
    ("homebrew", {"analytics": {"install": {"30d": {"a": 3, "a --HEAD": 1}}}}, {"installs_30d": 4}),
    ("docker", {"pull_count": 9, "star_count": 2}, {"pulls_total": 9, "likes": 2}),
    ("rubygems", {"downloads": 5}, {"downloads_total": 5}),
    ("packagist", {"package": {"downloads": {"total": 5}, "dependents": 2, "favers": 1}}, {"downloads_total": 5, "dependents": 2, "likes": 1}),
    ("nuget", {"data": [{"totalDownloads": 5}]}, {"downloads_total": 5}),
    ("hex", {"downloads": {"all": 5, "recent": 2}}, {"downloads_total": 5, "downloads_90d": 2}),
    ("conda", {"files": [{"ndownloads": 5}, {"ndownloads": 1}]}, {"downloads_total": 6}),
    ("vscode", {"results": [{"extensions": [{"statistics": [{"statisticName": "install", "value": 7}]}]}]}, {"installs_total": 7}),
    ("openvsx", {"downloadCount": 7}, {"downloads_total": 7}),
    ("jetbrains", {"downloads": 7}, {"downloads_total": 7}),
    ("firefox", {"weekly_downloads": 1, "average_daily_users": 2, "ratings": {"count": 3}}, {"downloads_7d": 1, "users": 2, "ratings": 3}),
    ("huggingface", {"downloadsAllTime": 9, "downloads": 2, "likes": 1}, {"downloads_total": 9, "downloads_30d": 2, "likes": 1}),
    ("appstore", {"results": [{"trackName": "A", "userRatingCount": 3, "averageUserRating": 4.5}]}, {"ratings": 3, "rating": 4.5}),
    ("discord", {"approximate_member_count": 8, "guild": {"name": "G"}}, {"members": 8}),
])
def test_each_counter(name, answer, expected):
    rows = sources.load(name)({"name": "a/b" if name == "packagist" else "thing"}, Fake({"http": answer}))
    assert {r.metric: r.value for r in rows} == expected
    assert all(r.source == name and r.metric in model.METRICS for r in rows)


def test_dependents():
    f = sources.load("dependents")
    assert f({"name": "npm/a"}, Fake({"search": {"objects": [{"package": {"name": "a"}, "dependents": "12"}]}}))[0].value == 12
    assert f({"name": "cargo/a"}, Fake({"reverse_dependencies": {"meta": {"total": 3}}}))[0].value == 3
    versions = {"versions": [{"isDefault": True, "versionKey": {"version": "2.0"}}]}
    assert f({"name": "pypi/a"}, Fake({":dependents": {"dependentCount": 4}, "packages/a": versions}))[0].thing == "pypi/a@2.0"
    with pytest.raises(NotFound):       # zero from deps.dev often means not counted yet
        f({"name": "pypi/a"}, Fake({":dependents": {"dependentCount": 0}, "packages/a": versions}))


def test_posts_from_lobsters_devto_and_stack_overflow():
    story = {"title": "t", "url": "https://tidepool.example/post", "comments_url": "https://lobste.rs/s/a", "created_at": "2026-03-01T23:00:00-06:00",
             "score": 3, "comment_count": 1}
    post, = sources.load("lobsters")({"url": "tidepool.example"}, Fake({"domains/tidepool.example": [story]}))
    assert post.date == "2026-03-02T05:00:00Z"
    assert sources.load("lobsters")({"url": "nobody.example"}, Fake({})) == []
    post, = sources.load("devto")({"name": "u"}, Fake({"dev.to": [{"title": "t", "url": "u", "published_timestamp": "2026-03-01T10:00:00Z"}]}))
    assert post.date == "2026-03-01T10:00:00Z"
    post, = sources.load("stackoverflow")({"url": "x.example"}, Fake({"stackexchange": {"items": [
        {"title": "a &amp; b", "link": "u", "creation_date": 0, "score": 1, "answer_count": 2}]}}))
    assert post.title == "a & b"


def test_one_failure_never_blocks_the_rest_and_a_rate_limit_stops_that_source():
    net = Fake({"range/last-year/good": data("npm.json"), "range/last-year/slow-down": RateLimited("npm says slow down"),
                "range/last-year/later": data("npm.json"), "rubygems": {"downloads": 1}})
    jobs = [Job("p", "npm", {"name": n}) for n in ("gone", "good", "slow-down", "later")] + [Job("p", "rubygems", {"name": "g"})]
    got, notes = fetch.fetch(jobs, net=net)
    assert len(got) == 2
    assert notes == ["npm gone: not found", "npm slow-down: npm says slow down"]
    assert not any("later" in url for url in net.asked)


def test_a_source_that_hangs_is_given_up_on():
    stuck = threading.Event()

    class Hang(Fake):
        def get(self, url, **kwargs):
            if "rubygems" in url:
                stuck.wait(30)
            return super().get(url, **kwargs)

    got, notes = fetch.fetch([Job("p", "rubygems", {"name": "g"}), Job("p", "nuget", {"name": "n"})],
                             deadline=0.2, net=Hang({"nuget": {"data": [{"totalDownloads": 5}]}}))
    stuck.set()
    assert len(got) == 1 and notes == ["rubygems g: no answer in 0s"]


@pytest.mark.parametrize("code,headers,error", [(404, {}, NotFound), (429, {}, RateLimited),
                                                (403, {"X-RateLimit-Remaining": "0"}, RateLimited), (500, {}, Failed)])
def test_http_errors_are_said_plainly(monkeypatch, code, headers, error):
    h = email.message.Message()
    for k, v in headers.items():
        h[k] = v

    def fail(*a, **k):
        raise urllib.error.HTTPError("u", code, "x", h, io.BytesIO())

    net = Net(TODAY)
    monkeypatch.setattr(net, "open", fail)
    with pytest.raises(error):
        net.get("https://example.com/x?key=abc")


def test_a_missing_secret_names_where_it_looked(monkeypatch):
    monkeypatch.delenv("NOPE", raising=False)
    with pytest.raises(Failed, match=r"\$NOPE"):
        Net(TODAY).secret({"key_env": "NOPE"})


def test_config_searches_the_projects_links_without_being_asked():
    names, jobs = config.parse({"project": [{"name": "t", "github": "example/tidepool", "urls": ["https://www.tidepool.example/"], "npm": ["a", "b"]}]})
    assert [j.settings["name"] for j in jobs if j.source == "npm"] == ["a", "b"]
    assert {j.settings["url"] for j in jobs if j.source == "hackernews"} == {"github.com/example/tidepool", "tidepool.example"}
    with pytest.raises(config.Bad, match="no source called"):
        config.parse({"project": [{"name": "t", "nmp": "a"}]})


def test_init_only_takes_packages_that_link_back_to_the_repository():
    import base64
    file = lambda text: {"content": base64.b64encode(text.encode()).decode()}
    net = Fake({
        "contents/package.json": file('{"name": "tidepool"}'),
        "contents/pyproject.toml": file('[project]\nname = "tidepool"'),
        "contents/Cargo.toml": file('[package]\nname = "no-such"'),
        "gh repo list": [{"nameWithOwner": "example/tidepool", "stargazerCount": 1, "pushedAt": "x", "homepageUrl": "https://tidepool.example"}],
        "contents/": (1, "", "HTTP 404"),
        "registry.npmjs.org": {"repository": {"url": "git+https://github.com/someone/else.git"}},
        "pypi.org": {"info": {"project_urls": {"Source": "https://github.com/Example/Tidepool"}}},
    })
    text = config.propose(net=net)
    lines = text.splitlines()
    assert 'pypi = "tidepool"' in lines and 'urls = ["https://tidepool.example"]' in lines
    assert any(x.startswith('# npm = "tidepool"') for x in lines) and "no-such" not in text
    assert config.parse(__import__("tomllib").loads(text))[0] == ["tidepool"]


def test_starting_with_github_only_asks_nobody_else():
    asked = []
    net = Fake({"gh repo list": [{"nameWithOwner": "example/tidepool", "stargazerCount": 1, "pushedAt": "x", "homepageUrl": ""}]})
    run = net.run
    net.run = lambda args, **kw: asked.append(args[:3]) or run(args, **kw)
    net.get = lambda url, *a, **kw: pytest.fail(f"asked {url}")
    text = config.propose(net=net, only_github=True)
    assert asked == [["gh", "repo", "list"]]
    assert [j.source for j in config.parse(__import__("tomllib").loads(text))[1]] == ["github"]


def test_json_text_and_post_from_the_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CRICKETS_HOME", str(tmp_path))
    with pytest.raises(SystemExit, match="crickets init"):
        cli.main(["--text"])
    (tmp_path / "config.toml").write_text('[[project]]\nname = "t"\nnpm = "t"\n')
    cli.main(["post", "https://news.ycombinator.com/item?id=1", "Hello", "--date", "2026-03-01T23:00-05:00"])
    cli.main(["--json", "--no-fetch"])
    out = capsys.readouterr().out
    got = json.loads(out[out.index("{"):])
    assert got["projects"][0]["posts"][0]["date"] == "2026-03-02T04:00:00Z"
    cli.main(["--demo", "--text"])
    assert "counts bots" in capsys.readouterr().out


def app(cols=106, rows=63, projects=None, **kw):
    got = App(projects or demo.projects(), demo.TODAY, **kw)
    got.resize(cols, rows, (14, 28))
    got.draw()
    return got


def words(a):
    rows = {}
    for (r, col), (ch, *_) in a.canvas.cells.items():
        rows.setdefault(r, {})[col] = ch
    return "\n".join("".join(row.get(i, " ") for i in range(a.cols)).rstrip() for _, row in sorted(rows.items()))


def middle(a, value):
    x0, y0, x1, y1, _ = next(s for s in a.canvas.spots if s[4] == value)
    return (x0 + x1) / 2, (y0 + y1) / 2


@pytest.mark.parametrize("size", [(90, 66), (106, 63), (68, 50), (200, 40), (80, 24), (40, 12), (12, 4)])
def test_it_draws_at_any_size(size):
    a = app(*size)
    for name in ("3", "down", "enter", "1", "right", "2", "right", "3", "down", "escape", "left"):
        a.key(name)
        c = a.draw()
        assert c.im.size == (size[0] * 14, size[1] * 28)
        assert all(0 <= r < size[1] and 0 <= col < size[0] for r, col in c.cells)


def squares(a, color, spot):
    """Pixels of a color in a spot on the picture."""
    x0, y0, x1, y1, _ = next(s for s in a.canvas.spots if s[4] == spot)
    return sum(a.canvas.im.getpixel((x, y)) == color for y in range(round(y0), round(y1)) for x in range(round(x0), round(x1)))


def test_every_visit_is_a_square():
    limpet = demo.projects()[3]
    a = app(projects=[limpet])
    day = model.shift(demo.TODAY, -5)
    assert "Each square is one visit." in words(a)
    one = squares(a, view.COLORS[0], ("square", "limpet", model.shift(demo.TODAY, -11)))
    assert one > 100 and round(squares(a, view.COLORS[0], ("square", "limpet", day)) / one) == 17


@pytest.mark.parametrize("most, wide, high", [(35, 80, 700), (711, 36, 900), (1, 80, 700), (250_000, 30, 400), (0, 3, 10)])
def test_the_highest_column_always_fits(most, wide, high):
    unit, across, size = app().squares(most or 1, wide, high, 6)
    assert -(-(most or 1) // unit) <= across * int(high / size + 1e-6) and across * size <= wide + 1e-6 or size == 1


def test_the_first_screen_says_it_in_words():
    text = " ".join(words(app()).split())
    for part in ("1,330 GitHub views, up from 60", "visits in 30 days", "downloads in 30 days", "stars in all", "Show HN: Tidepool", "a day now", "Where they came from", "Hacker News", "click: go in"):
        assert part in text, part


def test_the_numbers_cover_the_days_on_the_chart():
    a = app()
    first, last = a.frame()[0][0], a.frame()[-1][1]
    assert len(a.frame()) == 30
    total = sum(s.total("visits", first, last) or 0 for s in a.sides)
    assert sum(s.total("visits", x, y) or 0 for s in a.sides for x, y in a.frame()) == total
    a.press(*middle(a, ("span", 365)))
    a.draw()
    assert a.frame()[0][0] < first and "visits in 45 days" in words(a)


def test_what_the_mouse_finds():
    opened = []
    a = app(open_url=opened.append)
    day = model.shift(demo.TODAY, -6)
    assert a.move(*middle(a, ("square", "tidepool", day))) and not a.move(*middle(a, ("square", "tidepool", day)))
    a.draw()
    assert "Saturday 14 March: 711 visits (tidepool 664" in words(a) and "On Saturday 14 March" in words(a)
    a.press(*middle(a, ("row", "kelp")))
    assert a.inside == "kelp"
    a.draw()
    post = a.projects[1].posts[0]
    a.press(*middle(a, ("post", post.url)))
    a.key("o")
    a.move(1, 1)
    a.hover = None
    a.key("o")
    assert opened == [post.url, post.url, "https://github.com/example/kelp"]
    a.press(*middle(a, ("back",)))
    assert a.inside is None
    a.draw()
    a.press(*middle(a, ("lane", "stars")))
    a.draw()
    assert a.lane == "stars" and "Each square is one star." in words(a)
    a.key("escape")
    assert a.done


def test_the_page_shows_what_followed_each_post():
    a = app()
    a.go("tidepool")
    a.draw()
    text = words(a)
    assert "14 Mar, Lobsters: Tidepool 2.0: offline predictions" in text and "visits 60 → 1,330   downloads 299 → 976" in text and "All projects › tidepool" in text


def test_a_day_nobody_recorded_is_not_a_zero():
    a = app(projects=[demo.projects()[2]])
    a.lane = "installs"
    a.draw()
    gap = model.shift(demo.TODAY, -14)
    assert "?" in words(a)
    a.move(*middle(a, ("day", gap)))
    a.draw()
    assert "not recorded" in words(a)


def test_paces_are_compared_in_words():
    assert [view.times(x, 2) for x in (4, 6, 8, 20, 2.6, 1)] == ["twice as many", "three times as many", "four times as many", "10 times as many", "up from 2", "down from 2"]
    assert view.times(3, 0) == "up from none"
    days = {model.shift(demo.TODAY, -i): 2 for i in range(1, 5)}
    assert view.compare(days, demo.TODAY) is None           # four days are too few to say anything


def test_a_page_is_named_in_words():
    assert [view.place(x) for x in ("/me/shop", "/me/shop/issues/9", "/me/shop/blob/main/docs/GUIDE.md", "/me/shop/releases/tag/v2", "/me/shop/pulls", "/pricing")] == \
        ["shop", "shop, issue 9", "shop, GUIDE.md", "shop, release v2", "shop, pull requests", "/pricing"]


def test_new_since_last_look():
    projects = demo.projects()
    seen = model.snapshot(projects)
    assert model.since(projects, seen) == []
    seen["kelp"] = {"stars": seen["kelp"]["stars"] - 3, "posts": []}
    assert model.since(projects, seen) == ["+3 stars", "1 new post"]


def test_the_first_time_it_offers_to_set_itself_up(monkeypatch, tmp_path, capsys):
    from crickets import cli, config
    from crickets.net import Failed
    path = tmp_path / "c" / "config.toml"
    monkeypatch.setattr(config, "config_path", lambda: str(path))
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.delenv("EDITOR", raising=False)
    asked = []
    monkeypatch.setattr("builtins.input", lambda text="": asked.append(text) or "")
    monkeypatch.setattr(config, "propose", lambda repos=(), only_github=False: (_ for _ in ()).throw(Failed("gh isn't signed in; run: gh auth login")))
    with pytest.raises(SystemExit) as e:
        cli.first_time()
    assert e.value.code == 1 and "gh auth login" in capsys.readouterr().out and "close" in asked[-1] and not path.exists()
    monkeypatch.setattr(config, "propose", lambda repos=(), only_github=False: asked.append(only_github) or '[[project]]\nname = "tidepool"\ngithub = "example/tidepool"\n')
    cli.first_time()
    assert config.load(str(path))[0] == ["tidepool"] and asked[-1] is True          # Enter asks nobody but GitHub
    path.unlink()
    monkeypatch.setattr("builtins.input", lambda text="": "a")
    cli.first_time()
    assert asked[-1] is False
    monkeypatch.setattr("builtins.input", lambda text="": "n")
    with pytest.raises(SystemExit) as e:
        cli.first_time()
    assert e.value.code == 0


def test_version():
    out = subprocess.run([sys.executable, "-m", "crickets", "--version"], capture_output=True, text=True).stdout
    assert out == f"crickets {__version__}\n"
