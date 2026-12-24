"""One SQLite file: a row per project, source, thing, metric and day, so fetching twice changes nothing."""
import json, os, sqlite3

from .model import Post, Project, Row, series

SCHEMA = """
create table if not exists numbers (project text, source text, thing text, metric text, date text, value real,
    primary key (project, source, thing, metric, date));
create table if not exists posts (project text, url text, source text, title text, date text, points integer, comments integer,
    by_hand integer, primary key (project, url));
create table if not exists meta (key text primary key, value text);
"""


class Store:
    def __init__(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def add(self, project, items, by_hand=False):
        with self.db:
            for x in items:
                if isinstance(x, Row):
                    # the best position of the day is the one worth keeping
                    keep = "min(value, excluded.value)" if x.metric == "front_page" else "excluded.value"
                    self.db.execute(f"insert into numbers values (?,?,?,?,?,?) on conflict do update set value = {keep}", (project, *x))
                else:
                    self.db.execute(
                        "insert into posts values (?,?,?,?,?,?,?,?) on conflict do update set "
                        "title = case when posts.by_hand and not excluded.by_hand then posts.title else excluded.title end, "
                        "date = case when posts.by_hand and not excluded.by_hand then posts.date else excluded.date end, "
                        "points = coalesce(excluded.points, posts.points), comments = coalesce(excluded.comments, posts.comments), "
                        "by_hand = max(posts.by_hand, excluded.by_hand)",
                        (project, x.url, x.source, x.title, x.date, x.points, x.comments, by_hand))

    def remove_post(self, url):
        with self.db:
            return self.db.execute("delete from posts where url = ?", (url,)).rowcount

    def projects(self, names=None):
        """The stored projects in the order given; a post added without a project shows on all of them."""
        if names is None:
            names = [r[0] for r in self.db.execute("select distinct project from numbers union select distinct project from posts where project != ''")]
        out = []
        for name in names:
            rows = [Row(*r) for r in self.db.execute(
                "select source, thing, metric, date, value from numbers where project = ? order by source, thing, metric, date", (name,))]
            posts = {}
            for r in self.db.execute("select source, title, url, date, points, comments from posts where project in (?, '') order by date, project", (name,)):
                posts[r[2]] = Post(*r)
            out.append(Project(name, series(rows), sorted(posts.values(), key=lambda p: p.date)))
        return out

    def get(self, key, default=None):
        got = self.db.execute("select value from meta where key = ?", (key,)).fetchone()
        return json.loads(got[0]) if got else default

    def set(self, key, value):
        with self.db:
            self.db.execute("insert into meta values (?,?) on conflict do update set value = excluded.value", (key, json.dumps(value)))
