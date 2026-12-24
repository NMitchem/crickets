"""The picture: one chart where every square is a real visit, download or star, and under it a table that says the same in
numbers. Colors are projects, everywhere. It never touches the terminal, the network or the disk."""
import datetime as dt, math, re, time

from . import model
from .canvas import AQUA, BACK, BLUE, DIM, GREEN, INK, LINE, ORANGE, PINK, RED, SOFT, VIOLET, YELLOW, Canvas, fit, length, mix, wrap

COLORS = [BLUE, ORANGE, AQUA, YELLOW, PINK, GREEN, VIOLET, RED]
GREY, GOOD = (122, 122, 122), (92, 178, 255)
LANES = {"visits": "visit", "installs": "download", "stars": "star"}
SPANS = {"1": 30, "2": 90, "3": 365}
UNITS = [n * 10 ** p for p in range(9) for n in (1, 2, 5)]


def pick(series, lane):
    return next((s for s in model.charts(series) if model.lane(s.metric) == lane), None)


def by_day(s):
    """{day: how many} for the days that are known. A total only says something for a day after another recorded one."""
    if s is None:
        return {}
    if s.kind == "daily":
        return dict(s.values)
    return {d: max(0, s.change(d)) for d in s.values if s.change(d) is not None}


def many(v, word):
    return f"{model.number(v)} {word}{'' if v == 1 else 's'}"


def day_name(day):
    d = dt.date.fromisoformat(day)
    return f"{d:%A} {d.day} {d:%B}"


def times(now, before):
    """How two paces compare, in words."""
    if not before:
        return "up from none"
    r = now / before
    for low, high, said in ((1.9, 2.25, "twice"), (2.7, 3.3, "three times"), (3.7, 4.4, "four times")):
        if low <= r <= high:
            return f"{said} as many"
    return f"{r:.0f} times as many" if r > 4.4 else f"{'up' if r > 1 else 'down'} from {pace(before)}"


def pace(v):
    return f"{v:.0f}" if v >= 10 else f"{v:.1f}".removesuffix(".0")


def compare(days, today):
    """(a day in the last seven recorded days, a day in up to seven before), or None if there are too few to compare."""
    known = sorted(d for d in days if d < today)
    if not known or known[-1] < model.shift(today, -4):
        return None
    end = known[-1]
    now = [days[d] for d in known if d > model.shift(end, -7)]
    before = [days[d] for d in known if model.shift(end, -14) < d <= model.shift(end, -7)]
    return (sum(now) / len(now), sum(before) / len(before)) if len(now) >= 5 and len(before) >= 4 else None


def place(page):
    """A page's address as words: "/me/shop/issues/9" is "shop, issue 9"."""
    p = page.strip("/").split("/")
    if len(p) < 2 or "." in p[0]:
        return page
    repo, rest = p[1], p[2:]
    if not rest:
        return repo
    if rest[0] in ("blob", "tree") and len(rest) > 2:
        return f"{repo}, {rest[-1]}"
    if len(rest) > 1 and rest[0] in ("issues", "pull", "discussions"):
        return f"{repo}, {dict(issues='issue', pull='pull request', discussions='discussion')[rest[0]]} {rest[1]}"
    named = {"tree": "files", "commit": "a commit", "releases": "release " + rest[-1] if "tag" in rest else "releases", "pulls": "pull requests"}
    return f"{repo}, {named.get(rest[0], rest[0])}"


class Side:
    """One project and what is known about it."""

    def __init__(self, project, color, today):
        self.project, self.name, self.color, self.today = project, project.name, color, today
        self.series = {lane: pick(project.series, lane) for lane in LANES}
        self.days = {lane: by_day(s) for lane, s in self.series.items()}
        self.now = model.stars_now(project.series)

    def total(self, lane, first="", last="9"):
        got = [v for d, v in self.days[lane].items() if first <= d <= last]
        return sum(got) if got else None

    def says(self, lane):
        """One plain sentence for the table."""
        days, word = self.days[lane], LANES[lane]
        if lane == "stars":
            got = [d for d, v in days.items() if v]
            return f"newest star {model.nice_day(max(got))}" if got else "no stars yet"
        if not any(days.values()):
            return f"no {word}s"
        two = compare(days, self.today)
        if two and two[0] >= 1 and abs(two[0] - two[1]) >= max(0.5, 0.2 * two[1]):
            return f"{pace(two[0])} a day now, {times(*two)}"
        top = max(days, key=lambda d: (days[d], d))
        return f"busiest {model.nice_day(top)}, with {many(days[top], word)}" if days[top] > 2 else f"{many(sum(days.values()), word)} in all"

    def grew(self):
        """(how much, a sentence) if visits clearly rose, or None."""
        two = compare(self.days["visits"], self.today)
        if two and two[0] >= 1 and two[0] >= 1.2 * two[1]:
            much = times(*two)
            return two[0] - two[1], f"{self.name} gets {pace(two[0])} visits a day now, {much}" + (" as the week before" if much.endswith("many") else " the week before")

    def named(self, kind):
        """{words: how many} for where visitors came from ("referrer:") or what they opened ("page:")."""
        out = {}
        for s in self.project.series:
            if s.metric.startswith(kind):
                name = s.metric.split(":", 1)[1]
                name = place(name) if kind == "page:" else {"github.com": "GitHub", "news.ycombinator.com": "Hacker News"}.get(name, name)
                out[name] = out.get(name, 0) + s.latest()[1]
        return out


class App:
    def __init__(self, projects, today, notes=(), news=(), fetched=None, can_fetch=True, open_url=lambda url: None, note=""):
        self.today, self.notes, self.news = today, list(notes), list(news)
        self.fetched, self.can_fetch, self.open_url, self.note = fetched, can_fetch, open_url, note
        self.lane, self.spans, self.hover, self.inside, self.marked = "visits", {}, None, None, None
        self.done = self.wants_fetch = self.fetching = False
        self.canvas = None
        self.projects = projects
        if len(projects) == 1:
            self.inside = projects[0].name
        self.resize(90, 60, (8, 16))

    @property
    def projects(self):
        return self._projects

    @projects.setter
    def projects(self, projects):
        self._projects = projects
        self.sides = [Side(p, COLORS[i] if i < len(COLORS) else GREY, self.today) for i, p in enumerate(projects)]

    # ---- what is on screen

    def resize(self, cols, rows, cell):
        self.cols, self.rows, self.cell = cols, rows, cell

    def shown(self):
        return [s for s in self.sides if self.inside in (None, s.name)]

    def ranked(self):
        """Projects with anything to show, the most first."""
        size = lambda s: (s.total(self.lane) or 0, sum(s.total(x) or 0 for x in LANES))
        return sorted((s for s in self.sides if any(s.total(x) for x in LANES) or s.now), key=size, reverse=True)

    def frame(self, lane=None):
        """The days on the chart as [(first, last)]: single days, or weeks when there are many."""
        lane = lane or self.lane
        days = sorted({d for s in self.shown() for d in s.days[lane]})
        if not days:
            return []
        end = days[-1]
        if lane == "stars" or self.spans.get(lane):
            some = [d for s in self.shown() for d, v in s.days[lane].items() if v]
            start = min(some, default=model.shift(end, -13))
        else:
            start = days[0]
        span = self.spans.get(lane, 365 if lane == "stars" else 30)
        start = max(model.shift(end, 1 - span), min(start, model.shift(end, -6)))
        n = len(model.days(start, end))
        if n <= 45:
            return [(d, d) for d in model.days(start, end)]
        return [(model.shift(end, -7 * i - 6), model.shift(end, -7 * i)) for i in range(-(-n // 7) - 1, -1, -1)]

    def lit(self, name):
        """Whether a project keeps its color while the mouse is somewhere."""
        on = self.hover and self.hover[0] in ("row", "square") and self.hover[1] or self.marked
        return not on or on == name

    def on_day(self):
        return self.hover[2] if self.hover and self.hover[0] == "square" else self.hover[1] if self.hover and self.hover[0] == "day" else None

    # ---- drawing

    def draw(self):
        c = self.canvas = Canvas(self.cols, self.rows, self.cell)
        if not self.projects:
            c.write(self.rows // 2, 2, "Fetching your numbers…" if self.fetching else "Nothing recorded yet. Press r to fetch.", SOFT)
        else:
            self.board(c)
        self.foot(c)
        return c

    def foot(self, c):
        one = self.inside is not None
        out = ["click: go in"] if not one else ["Esc: back"] if len(self.sides) > 1 else []
        out += ["o: open on the web"] + (["r: fetch"] if self.can_fetch else []) + ["q: quit"]
        c.write(self.rows - 1, 1, "   ".join(out), DIM, room=self.cols - 2)

    def when(self):
        if self.fetching:
            return "fetching…"
        if not self.fetched:
            return self.note
        ago = time.time() - self.fetched
        return ("fetched just now" if ago < 90 else f"fetched {ago / 60:.0f} min ago" if ago < 5400
                else f"fetched {ago / 3600:.0f} h ago" if ago < 129600 else f"fetched {ago / 86400:.0f} days ago")

    def finding(self):
        """The one sentence worth reading."""
        if self.inside is not None:
            side = self.shown()[0]
            effect = model.post_effect(model.charts(side.project.series), side.project.posts, self.today)
            return effect[1] if effect else side.grew()[1] if side.grew() else f"{side.name}: {side.says('visits')}"
        best, said = 0, None
        for s in self.sides:
            effect = model.post_effect(model.charts(s.project.series), s.project.posts, self.today)
            if effect and effect[0] > best:
                best, said = effect[0], f"{s.name}: {effect[1][0].lower()}{effect[1][1:]}"
        if said:
            return said
        for s in self.sides:
            if s.grew() and s.grew()[0] > best:
                best, said = s.grew()
        return said or model.overview_headline(self.projects, self.today)

    def board(self, c):
        aside = c.right(0, self.cols - 1, self.when(), DIM) if self.when() else self.cols
        row = 0
        if self.inside is not None and len(self.sides) > 1:
            col = c.write(0, 1, "All projects", DIM)
            c.spot(0, 0, c.x(col + 1), c.y(1), ("back",))
            c.write(0, col, f" › {self.inside}", DIM)
            row = 1
        lines = wrap(self.finding(), (self.cols if row else aside) - 3, 2)
        for i, line in enumerate(lines):
            c.write(row + i, 1, line, INK, True)
        row += len(lines)
        if self.news:
            c.write(row, 1, "Since you last looked: " + ", ".join(self.news), GOOD, room=self.cols - 2)
            row += 1
        row = self.totals(c, row + 1)
        ranked = self.ranked()
        froms, pages = self.lists("referrer:"), self.lists("page:")
        if self.inside is None:
            under = 2 + 2 * len(ranked) + 1
            room = self.rows - row - 2
            lists = min(7, max(len(froms), len(pages))) + 2 if froms or pages else 0
            if room - under - lists < 14:
                lists = 0
            if room - under < 10:
                under = 2 + len(ranked) + 1 if room - len(ranked) - 3 >= 8 else 0
            row = self.chart(c, row, max(4, room - under - lists))
            if under:
                row = self.table(c, row + 1, ranked, 2 if under > 3 + len(ranked) else 1)
        else:
            lists = min(12, max(len(froms), len(pages))) + 2 if froms or pages else 0
            posts = self.posts()
            also = self.also()
            under = (len(posts) * 2 + 2 if posts else 0) + (2 if also else 0)
            room = self.rows - row - 2
            if room - under - lists < 8:
                lists = 0
            if room - under < 8:
                under, posts, also = 0, [], ""
            row = self.chart(c, row, max(4, room - under - lists)) + 1
            row = self.about_posts(c, row, posts)
            if also:
                c.write(row, 1, also, SOFT, room=self.cols - 2)
                row += 2
        if lists:
            half = self.cols // 2
            self.listing(c, row, 1, half - 2, "Where they came from", froms, lists - 2)
            self.listing(c, row, half + 1, self.cols - 1, "What they opened", pages, lists - 2)
        if self.notes and row + lists < self.rows - 1:
            c.write(self.rows - 2, 1, self.notes[0] + (f"  (and {len(self.notes) - 1} more: crickets notes)" if len(self.notes) > 1 else ""), DIM, room=self.cols - 2)

    def totals(self, c, row):
        """Three big numbers. Clicking one shows it on the chart."""
        wide, tall = (self.cols - 2) // 3, self.rows >= 30
        for i, (lane, word) in enumerate(LANES.items()):
            col, on = 1 + i * wide, lane == self.lane
            bins = self.frame(lane)
            first, last = (bins[0][0], bins[-1][1]) if bins else ("", "")
            v = sum(s.total(lane, first, last) or 0 for s in self.shown())
            days = {d for s in self.shown() for d in s.days[lane] if first <= d <= last}
            if lane == "stars":
                v = max(v, sum(s.now or 0 for s in self.shown()))
                label = "stars in all"
            else:
                label = f"{word}s in {len(days)} days" if days else f"no {word}s recorded"
            over = self.hover == ("lane", lane)
            ink = INK if on or over else DIM
            if tall:
                c.big(c.x(col), c.y(row), model.number(v), c.cell[1] * 2.1, ink)
                c.write(row + 2, col, label, SOFT if on or over else DIM, room=wide - 2)
                c.box(c.x(col), c.y(row + 3) + 4, c.x(col + wide - 2), c.y(row + 3) + 4 + (3 if on else 1), INK if on else LINE)
            else:
                end = c.write(row, col, model.number(v) + " ", ink, on)
                c.write(row, end, label, SOFT if on else DIM, room=wide - 2 - (end - col))
            c.spot(c.x(col), c.y(row), c.x(col + wide - 1), c.y(row + (4 if tall else 1)), ("lane", lane))
        return row + (4 if tall else 2)

    def explain(self, bins, unit):
        """The line over the chart: how to read it, or what the mouse is on."""
        word, day = LANES[self.lane], self.on_day()
        if day is not None and any(a <= day <= b for a, b in bins):
            a, b = next(x for x in bins if x[0] <= day <= x[1])
            got = [(s.total(self.lane, a, b), s.name) for s in self.shown()]
            known = sorted(((v, n) for v, n in got if v), reverse=True)
            when = day_name(a) if a == b else f"{model.nice_day(a)} to {model.nice_day(b)}"
            if a <= self.today <= b:
                when += ", so far"
            if all(v is None for v, _ in got):
                return f"{when}: not recorded"
            total = sum(v for v, _ in known)
            who = ", ".join(f"{n} {model.number(v)}" for v, n in known) if self.inside is None else ""
            return f"{when}: {many(total, word)}" + (f" ({who})" if who else "")
        each = f"Each square is {'one ' + word if unit == 1 else 'up to ' + many(unit, word)}."
        bots = self.lane == "installs" and any(s.series["installs"] and model.inflated(s.series["installs"].source, s.series["installs"].metric) for s in self.shown())
        clones = [s.series["installs"].metric == "clones" for s in self.shown() if s.series["installs"]]
        if bots:
            each += " These are copies of the code (git clones), and robots are counted too." if all(clones) else " Robots are counted too."
        return each

    def chart(self, c, row, rows):
        """Columns of squares, one column for each day or week. Returns the row after it."""
        bins, left, right = self.frame(), 1, self.cols - 1
        if not bins:
            c.write(row + rows // 2, left, f"No {LANES[self.lane]}s recorded", DIM)
            return row + rows
        posts = {}
        for s in self.shown():
            for p in s.project.posts:
                i = next((i for i, (a, b) in enumerate(bins) if a <= p.date[:10] <= b), None)
                if i is not None:
                    posts.setdefault(i, []).append((s, p))
        stacks = [[(s, s.total(self.lane, a, b)) for s in self.shown()] for a, b in bins]
        sums = [sum(v or 0 for _, v in st) for st in stacks]
        wide = (c.x(right) - c.x(left)) / len(bins)
        axis = 2 if len(bins) <= 16 and rows >= 9 else 1
        pins = min(3, len(posts)) if rows >= 10 else 0
        high = c.cell[1] * max(1, rows - 1 - 1 - axis - pins) - 3
        unit, k, size = self.squares(max(sums) or 1, wide * 0.86, high, max(4.0, c.cell[1] / 4.5))
        c.write(row, left, self.explain(bins, unit), INK if self.on_day() else SOFT, room=right - left - 16)
        self.choices(c, row, right)
        base, top = c.y(row + rows - axis), row + 1 + pins
        gap = 1 if size < 9 else 2
        for n, i in enumerate(sorted(posts)[-3:]):              # posts first, so that the squares stand in front of the line
            x = c.x(left) + (i + 0.5) * wide
            s, p = posts[i][0]
            text = fit(p.title + (f" and {len(posts[i]) - 1} more" if len(posts[i]) > 1 else ""), 40)
            col = round(x / c.cell[0])
            col = col + 1 if col + length(text) + 2 < right else max(left, col - length(text) - 1)
            c.g.line((x, c.y(row + 1 + n) + 4, x, base), fill=mix(BACK, INK, 0.35), width=max(1, round(c.cell[1] / 16)))
            c.write(row + 1 + n, col, text, INK, room=right - col)
            c.spot(c.x(col), c.y(row + 1 + n), c.x(col + length(text)), c.y(row + 2 + n), ("post", p.url))
        for i, (a, b) in enumerate(bins):
            x0 = c.x(left) + i * wide
            c.spot(x0, c.y(top), x0 + wide, base + c.cell[1], ("day", a))
            if self.on_day() == a:
                c.box(x0, c.y(top) - 2, x0 + wide, base, (36, 36, 38))
            known, so_far, j, cum = [v for _, v in stacks[i] if v is not None], a <= self.today <= b, 0, 0
            x1 = x0 + (wide - k * size) / 2
            for s, v in stacks[i]:
                cum += v or 0
                color = s.color if self.lit(s.name) and self.on_day() in (None, a) else mix(BACK, s.color, 0.3)
                color = mix(BACK, color, 0.6) if so_far else color
                first = j
                while j < math.ceil(cum / unit) and v:
                    x, y = x1 + (j % k) * size, base - 2 - (j // k + 1) * size
                    c.box(round(x), round(y), round(x + size) - gap, round(y + size) - gap, color)
                    j += 1
                if j > first:
                    c.spot(x1, base - 2 - ((j - 1) // k + 1) * size, x1 + k * size, base - 2 - (first // k) * size, ("square", s.name, a))
            tall = -(-j // k)
            if not known:
                c.write(row + rows - axis - 1, round((x0 + wide / 2) / c.cell[0] - 0.5), "?", DIM)
            elif sums[i] and (len(bins) <= 16 or sums[i] == max(sums)):
                text = model.number(sums[i])
                at = max(row + 1, math.floor((base - 2 - tall * size) / c.cell[1]) - 1)
                c.write(at, round((x0 + wide / 2) / c.cell[0] - length(text) / 2), text, INK if sums[i] == max(sums) or self.on_day() == a else DIM, sums[i] == max(sums))
        c.box(c.x(left), base, c.x(right), base + 2, (84, 84, 88))
        self.axis(c, row + rows - axis, bins, wide, left, axis)
        return row + rows

    def squares(self, most, wide, high, least):
        """(how many one square stands for, squares side by side, their size) so that the highest column fits."""
        for unit in UNITS:
            n, best = math.ceil(most / unit), (0, 1)
            for k in range(1, max(2, int(wide / least) + 1)):
                best = max(best, (min(wide / k, high / math.ceil(n / k), self.cell[1] * 1.6), -k))
            if best[0] >= least:
                return unit, -best[1], best[0]
        return unit, 1, max(1.0, best[0])

    def axis(self, c, row, bins, wide, left, rows):
        month = None
        end = 0
        for i, (a, b) in enumerate(bins):
            d = dt.date.fromisoformat(a)
            mid = (c.x(left) + (i + 0.5) * wide) / c.cell[0]
            if rows == 2:
                c.write(row, round(mid - 1.5), f"{d:%a}", SOFT if d.weekday() < 5 else DIM)
                text = f"{d.day} {d:%b}" if d.month != month else str(d.day)
                c.write(row + 1, round(mid - length(text) / 2), text, DIM)
            elif d.month != month if a != b else i % 7 == 0:
                text = f"{d:%B}" if a != b else f"{d.day} {d:%b}"
                col = round(mid - 0.5)
                if col > end and col + length(text) < self.cols:
                    end = c.write(row, col, text, DIM) + 1
            month = d.month

    def choices(self, c, row, right):
        """How far back to look, once there is more than a month."""
        known = sorted({d for s in self.shown() for d, v in s.days[self.lane].items() if v is not None})
        if self.lane == "stars" or len(known) <= 31:
            return
        now, col = self.spans.get(self.lane, 30), right
        for n, text in ((365, "year"), (90, "3 months"), (30, "month")):
            col = c.right(row, col, text, INK if n == now else DIM)
            c.spot(c.x(col), c.y(row), c.x(col + length(text)), c.y(row + 1), ("span", n))
            col -= 2

    # ---- the table

    def table(self, c, row, ranked, tall):
        day = self.on_day()
        bins = self.frame()
        a, b = next((x for x in bins if day and x[0] <= day <= x[1]), (None, None))
        end, each = self.cols - 1, 10
        lanes = list(LANES) if self.cols >= 64 else [self.lane]
        first = end - each * len(lanes)
        spark = (first - 20, first - 2) if self.cols >= 84 and tall > 1 else None
        what = {"visits": "Visits", "installs": "Downloads", "stars": "Stars"}
        if a:
            c.write(row, 4, f"On {day_name(a)}" if a == b else f"{model.nice_day(a)} to {model.nice_day(b)}", INK)
        elif spark:
            c.write(row, spark[0], f"{what[self.lane]} over time", DIM, room=20)
        for i, lane in enumerate(lanes):
            c.right(row, first + each * (i + 1) - 1, what[lane], SOFT if lane == self.lane else DIM)
        row += 1
        reach = {lane: (x[0][0], x[-1][1]) if (x := self.frame(lane)) else ("", "") for lane in lanes}
        value = lambda s, lane: s.total(lane, a, b) if a else (s.now if lane == "stars" and s.now is not None else s.total(lane, *reach[lane]))
        most = {lane: max([value(s, lane) or 0 for s in ranked] + [1]) for lane in lanes}
        for s in ranked:
            if row + tall > self.rows - 1:
                break
            on = self.hover and self.hover[0] in ("row", "square") and self.hover[1] == s.name or self.marked == s.name
            if on:
                c.box(0, c.y(row), c.w, c.y(row + tall), (42, 42, 44))
            c.key(row, 1, s.color)
            c.write(row, 4, s.name, INK, on, room=(spark[0] if spark else first) - 5)
            if tall > 1:
                c.write(row + 1, 4, s.says(self.lane), DIM, room=(spark[0] if spark else first) - 5)
            for i, lane in enumerate(lanes):
                v, x = value(s, lane), first + each * i
                if v:
                    c.box(c.x(x + 1), c.y(row) + 2, c.x(x + each) - 2, c.y(row + 1) - 1 + (c.cell[1] // 2 if tall > 1 else 0), mix(BACK, BLUE, 0.12 + 0.6 * math.sqrt(v / most[lane])), r=3)
                c.right(row, x + each - 1, "–" if v is None else model.number(v), INK if v else DIM)
            if spark:
                self.spark(c, s, bins, c.x(spark[0]), c.y(row) + 3, c.x(spark[1]), c.y(row + 1) + c.cell[1] * 0.6)
            c.spot(0, c.y(row), c.w, c.y(row + tall), ("row", s.name))
            row += tall
        quiet = [s.name for s in self.sides if s not in ranked]
        if quiet and row < self.rows - 1:
            c.write(row, 4, "Nothing yet: " + ", ".join(quiet), DIM, room=self.cols - 5)
            row += 1
        return row + 1

    def spark(self, c, s, bins, x0, y0, x1, y1):
        """The project's own shape, at its own scale."""
        got = [s.total(self.lane, a, b) for a, b in bins]
        most, wide = max([v or 0 for v in got] + [1]), (x1 - x0) / max(1, len(bins))
        for i, v in enumerate(got):
            high = (y1 - y0) * (v or 0) / most
            c.box(x0 + i * wide, y1 - max(1, high), x0 + (i + 1) * wide - (2 if wide > 5 else 0), y1, s.color if v else LINE)

    # ---- where they came from

    def lists(self, kind):
        """[(words, [(side, how many)])], the most first."""
        out = {}
        for s in self.shown():
            for name, v in s.named(kind).items():
                out.setdefault(name, []).append((s, v))
        return sorted(out.items(), key=lambda x: -sum(v for _, v in x[1]))

    def listing(self, c, row, left, right, title, items, most):
        c.write(row, left, title, SOFT)
        if not items:
            c.write(row + 1, left, "not recorded", DIM)
            return
        items = items[:most]
        name = min(max(length(n) for n, _ in items), (right - left) // 2)
        top = max(sum(v for _, v in who) for _, who in items)
        x0, room = c.x(left + name + 1), c.x(right - 5) - c.x(left + name + 1)
        size = c.cell[1] * 0.5
        unit = next(u for u in UNITS if math.ceil(top / u) * size <= room or u == UNITS[-1])
        for i, (words, who) in enumerate(items):
            r, x, done, cum = row + 1 + i, x0, 0, 0
            lit = any(self.lit(s.name) for s, _ in who)
            c.write(r, left, words, INK if lit else DIM, room=name)
            for s, v in who:
                cum += v
                while done < math.ceil(cum / unit):
                    y = c.y(r) + (c.cell[1] - size) / 2
                    c.box(round(x), round(y), round(x + size) - 2, round(y + size) - 2, s.color if self.lit(s.name) else mix(BACK, s.color, 0.3))
                    x += size
                    done += 1
            c.write(r, math.ceil(x / c.cell[0]) + 1, model.number(cum), INK if lit else DIM)

    # ---- one project

    def posts(self):
        return sorted(self.shown()[0].project.posts, key=lambda p: p.date, reverse=True)[:4]

    def also(self):
        """Numbers that don't have a chart."""
        out, s = [], self.shown()[0]
        for x in s.project.series:
            day, v = x.latest()
            if v and x not in s.series.values() and x.kind != "daily" and not x.metric.startswith(("referrer:", "page:")) and x.metric != "stars":
                out.append(x.amount(v).replace(", last ", " in ") if x.metric != "dependents" else f"{model.number(v)} packages use it")
        while out and length("Also: " + ", ".join(out)) > self.cols - 2:
            out.pop()
        return "Also: " + ", ".join(out) if out else ""

    def about_posts(self, c, row, posts):
        """Each post, and what the three days after it did against the three before."""
        if not posts:
            return row
        side = self.shown()[0]
        c.write(row, 1, "Three days before each post, and the three from it on", SOFT, room=self.cols - 2)
        row += 1
        for p in posts:
            on = self.hover == ("post", p.url)
            col = c.write(row, 1, f"{model.nice_day(p.date)}, {model.SOURCE_NAMES.get(p.source, p.source)}: ", DIM)
            c.write(row, col, p.title, INK, on, room=self.cols - col - 1)
            got = []
            for lane, word in LANES.items():
                x = side.series[lane] and model.around(side.series[lane], p.date[:10], self.today)
                if x and x["before"] is not None and x["after"] is not None:
                    got.append(f"{word}s {model.number(x['before'])} → {model.number(x['after'])}")
                elif x and x["waiting"] and lane == "visits":
                    got.append("the three days aren't over yet")
            c.write(row + 1, 3, "   ".join(got) or "those days weren't recorded", SOFT, room=self.cols - 4)
            c.spot(0, c.y(row), c.w, c.y(row + 2), ("post", p.url))
            row += 2
        return row + 1

    # ---- mouse and keys

    def move(self, x, y):
        now = self.canvas.at(x, y) if self.canvas else None
        if now == self.hover:
            return False
        self.hover = now
        return True

    def press(self, x, y):
        self.move(x, y)
        what = self.hover
        if not what:
            return True
        if what[0] == "lane":
            self.lane = what[1]
        elif what[0] in ("row", "square"):
            self.go(what[1])
        elif what[0] == "back":
            self.go(None)
        elif what[0] == "span":
            self.spans[self.lane] = what[1]
        elif what[0] == "post":
            self.open_url(what[1])
        return True

    def go(self, name):
        self.inside, self.marked = name if name or len(self.sides) > 1 else self.inside, None
        if self.hover and self.hover[0] != "lane":
            self.hover = None

    def wheel(self, x, y, up):
        return False

    def visit(self):
        """Opens the project the mouse is on, or the one we are in, in the browser."""
        name = self.hover[1] if self.hover and self.hover[0] in ("row", "square") else self.marked or self.inside
        if self.hover and self.hover[0] == "post":
            return self.open_url(self.hover[1])
        side = next((s for s in self.sides if s.name == name), None)
        repo = side and next((x.thing for x in side.project.series if x.source == "github" and re.fullmatch(r"[\w.-]+/[\w.-]+", x.thing)), None)
        if repo:
            self.open_url("https://github.com/" + repo)

    def key(self, name):
        if name in ("q", "quit"):
            self.done = True
        elif name in ("escape", "backspace", "b"):
            if self.inside is not None and len(self.sides) > 1:
                self.go(None)
            elif name == "escape":
                self.done = True
        elif name == "r" and self.can_fetch and not self.fetching:
            self.wants_fetch = True
        elif name == "o":
            self.visit()
        elif name in SPANS:
            self.spans[self.lane] = SPANS[name]
        elif not self.projects:
            return
        elif name == "enter" and self.marked:
            self.go(self.marked)
        elif name in ("left", "right", "h", "l", "tab"):
            lanes = list(LANES)
            self.lane = lanes[(lanes.index(self.lane) + (-1 if name in ("left", "h") else 1)) % 3]
        elif name in ("up", "k", "down", "j"):
            names = [s.name for s in self.ranked()]
            step = 1 if name in ("down", "j") else -1
            if self.inside is not None and len(names) > 1:
                self.inside = names[(names.index(self.inside) + step) % len(names)] if self.inside in names else names[0]
            elif names:
                self.marked = names[(names.index(self.marked) + step) % len(names)] if self.marked in names else names[0 if step > 0 else -1]
            self.hover = None
