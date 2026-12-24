"""The picture: each project is a line of water. People who looked are above it, people who installed are below it,
stars float on it, and a post is a pin that drops in. Every project is drawn to the same scale."""
import math, time

from . import model
from .canvas import AQUA, BACK, BLUE, DIM, INK, LINE, SOFT, YELLOW, Canvas, fit, length, mix, wrap

SPANS = {"1": 30, "2": 90, "3": 365}
NICE = [n * 10 ** p for p in range(9) for n in (1, 2, 5)]
LOOKED, TOOK, STARRED = BLUE, AQUA, YELLOW
FOOT = 7                                                    # rows at the bottom for what the mouse is on


def pick(series, lane):
    return next((s for s in model.charts(series) if model.lane(s.metric) == lane), None)


def by_day(s, days):
    """{day: how many} for the days that are known. A total only says something for a day after another recorded one."""
    if s is None:
        return {}
    if s.kind == "daily":
        return {d: s.values[d] for d in days if d in s.values}
    return {d: s.change(d) for d in days if s.change(d) is not None}


def thing(s):
    """What one of these is, short: "GitHub views", "npm downloads"."""
    return s.title.split(",")[0] if s else ""


class Lane:
    """One project's numbers for the days on screen."""

    def __init__(self, project, days, looked=None, took=None):
        self.project = project
        self.looked = looked or pick(project.series, "visits")
        self.took = took or pick(project.series, "installs")
        self.starred = pick(project.series, "stars")
        self.up, self.down, self.stars = (by_day(s, days) for s in (self.looked, self.took, self.starred))
        self.posts = sorted((p for p in project.posts if days[0] <= p.date[:10] <= days[-1]), key=lambda p: p.date)


class App:
    def __init__(self, projects, today, notes=(), news=(), fetched=None, can_fetch=True, open_url=lambda url: None, note=""):
        self.projects, self.today, self.notes, self.news = projects, today, list(notes), list(news)
        self.fetched, self.can_fetch, self.open_url, self.note = fetched, can_fetch, open_url, note
        self.chosen, self.span, self.hover, self.first = 0, 30, None, 0
        self.open = len(projects) == 1
        self.done = self.wants_fetch = self.fetching = False
        self.canvas = None
        self.resize(106, 60, (8, 16))

    # ---- drawing

    def resize(self, cols, rows, cell):
        self.cols, self.rows, self.cell = cols, rows, cell

    def draw(self):
        c = self.canvas = Canvas(self.cols, self.rows, self.cell)
        if not self.projects:
            c.write(self.rows // 2, 2, "Fetching your numbers…" if self.fetching else "Nothing recorded yet. Press r to fetch.", SOFT)
        elif self.open:
            self.page(c)
        else:
            self.board(c)
        c.write(self.rows - 1, 1, self.keys(), DIM, room=self.cols - 2)
        return c

    def keys(self):
        out = ["click a post: read it"] if self.open else ["click a project: open"]
        if self.open:
            out += ["1 2 3: 30, 90, 365 days"] + (["←→: project", "Esc: all"] if len(self.projects) > 1 else [])
        else:
            out += ["↑↓: select"]
        return "   ".join(out + (["r: fetch"] if self.can_fetch else []) + ["q: close"])

    def when(self):
        if self.fetching:
            return "fetching…"
        if not self.fetched:
            return self.note
        ago = time.time() - self.fetched
        return ("fetched just now" if ago < 90 else f"fetched {ago / 60:.0f} min ago" if ago < 5400
                else f"fetched {ago / 3600:.0f} h ago" if ago < 129600 else f"fetched {ago / 86400:.0f} days ago")

    def head(self, c, title, more=""):
        """The one sentence worth reading, on as many as two rows. Returns the next free row."""
        aside = c.right(0, self.cols - 1, self.when(), DIM) if self.when() else self.cols
        col = c.write(0, 1, more + "  ", DIM) if more else 1
        lines = wrap(title, aside - col - 2, 1)
        if lines[0].endswith("…"):
            lines = wrap(title, aside - col - 2, 2)
        for i, line in enumerate(lines):
            c.write(i, col if i == 0 else 1, line, INK, True, None if i else aside - col - 1)
        row = len(lines)
        if self.news:
            c.write(row, 1, "Since you last looked: " + ", ".join(self.news), YELLOW)
            row += 1
        return row

    def legend(self, c, row, scale, looked="visits", took="downloads or clones"):
        each = lambda n, what: f"{what}, one a square" if n == 1 else f"{what}, up to {n:,} a square"
        items = [(LOOKED, "above: " + each(scale[0], looked)), (TOOK, "below: " + each(scale[1], took)), (STARRED, "new stars")]
        col = 1
        for color, text in items:
            if col > 1 and col + length(text) + 2 > self.cols - 1:
                row, col = row + 1, 1
            if color == STARRED:
                r = self.cell[1] * 0.24
                x, y = c.x(col) + r + 1, c.y(row + 0.5)
                c.g.ellipse((x - r, y - r, x + r, y + r), color)
                c.write(row, col + 2, text, SOFT)
            else:
                c.key(row, col, color)
                c.write(row, col + 2, text, SOFT)
            col += length(text) + 5
        return row + 1

    def sides(self):
        """Columns for the names on the left and the numbers on the right."""
        return (16, 24) if self.cols >= 92 else (13, 20) if self.cols >= 60 else (11, 0)

    def frame(self, left, right, span):
        """Where the days go: (days, x of the first, width of one, squares in a row, size of a square)."""
        days = model.days(model.shift(self.today, 1 - span), self.today)
        x0, x1 = self.canvas.x(left), self.canvas.x(self.cols - right)
        step = (x1 - x0) / span
        unit = self.cell[1] / 28
        gap = 1 if unit < 1 else 2
        across = max(1, round((step - gap) / (9 * unit)))
        size = max(1, int((step - gap) / across))
        return days, x0, step, across, size

    def heights(self, lanes, room, frame):
        """The same scale for all of them: the finest one that fits, then the biggest squares. (frame, (up, down), [(rows above, rows below)])."""
        top, low = max((v for a in lanes for v in a.up.values()), default=0), max((v for a in lanes for v in a.down.values()), default=0)
        days, x0, step, widest, _ = frame
        gap, best = 1 if self.cell[1] < 28 else 2, None
        fixed = sum(1 + self.labels(a) + 1 for a in lanes)

        def rows(values, n, across, size):
            return max(1, math.ceil(math.ceil(math.ceil(max(values.values(), default=0) / n) / across) * size / self.cell[1]))

        for across in range(widest, 0, -1):
            size = max(1, int((step - gap) / across))
            for tall in range(24, 0, -1):                   # rows the tallest column may take
                most, half = (max(1, int(max(1, t) * self.cell[1] / size)) * across for t in (tall, tall * 0.6))
                scale = tuple(next(n for n in NICE if math.ceil(v / n) <= m) for v, m in ((top, most), (low, half)))
                need = [(rows(a.up, scale[0], across, size), rows(a.down, scale[1], across, size)) for a in lanes]
                if fixed + sum(u + d for u, d in need) <= room or tall == 1:
                    break
            if best and (scale[0] > best[1][0] or scale[1] > best[1][1] or size > self.cell[1] * 0.6 or fixed + sum(u + d for u, d in need) > room):
                break
            best = (days, x0, step, across, size), scale, need
        return best

    def labels(self, a):
        """Rows for the names of the posts above a lane."""
        return min(2, len(a.posts)) if self.cols >= 60 else 0

    def lane(self, c, row, a, up, down, scale, frame, left, chosen=False, titles=True):
        """One line of water, `up` rows above it and `down` below. Returns the row after it."""
        days, x0, step, across, size = frame
        rows_of_labels = self.labels(a) if titles else 0
        water = row + rows_of_labels + up
        y0, y1 = round(c.y(water)), round(c.y(water + 1))
        most_stars = max(a.stars.values(), default=0)
        for i, day in enumerate(days):
            x = x0 + i * step
            lit = self.hover and self.hover[1] == day and self.hover[0] == a.project.name
            if lit:
                c.box(round(x), c.y(row + rows_of_labels), round(x + step), c.y(water + 1 + down), (44, 44, 47))
            for values, n, color, way in ((a.up, scale[0], LOOKED, -1), (a.down, scale[1], TOOK, 1)):
                if day not in values:
                    continue
                edge = y0 if way < 0 else y1
                c.box(round(x), edge - (1 if way < 0 else 0), round(x + step) + 1, edge + (0 if way < 0 else 1), (74, 74, 78))      # known days only
                if day == self.today:
                    color = mix(color, BACK, 0.45)                                      # not over yet
                for k in range(math.ceil(max(0, values[day]) / n)):
                    sx, sy = round(x) + 1 + k % across * size, k // across * size + 2
                    top = edge - sy - size + 1 if way < 0 else edge + sy
                    c.box(sx, top, sx + max(1, size - 1), top + max(1, size - 1), color)
            c.spot(x, c.y(row + rows_of_labels), x + step, c.y(water + 1 + down), ("day", a.project.name, day))
        for i, day in enumerate(days):
            v = a.stars.get(day, 0)
            if v > 0:                                       # area says how many, from one to the most any day had
                r = max(self.cell[1] * 0.12, self.cell[1] * 0.62 * math.sqrt(v / max(most_stars, 12)))
                x, y = x0 + (i + 0.5) * step, (y0 + y1) / 2
                c.g.ellipse((x - r - 2, y - r - 2, x + r + 2, y + r + 2), BACK)
                c.g.ellipse((x - r, y - r, x + r, y + r), YELLOW if day != self.today else mix(YELLOW, BACK, 0.3))
        self.pins(c, row, rows_of_labels, y0, a, frame, titles)
        return water + 1 + down

    def pins(self, c, row, rows, y0, a, frame, titles):
        """A post: a line down to the water on its day, with its title at the top."""
        days, x0, step, *_ = frame
        taken = [0] * max(1, rows)
        for p in a.posts:
            x = x0 + (days.index(p.date[:10]) + 0.5) * step
            col = int(x // self.cell[0])
            lit = self.hover and self.hover[0] == "post" and self.hover[1] == p.url
            line = next((r for r in range(rows) if taken[r] <= col), None) if titles else None
            top = c.y(row + (line if line is not None else rows)) + (self.cell[1] * 0.2)
            c.box(round(x), top, round(x) + max(1, round(self.cell[1] / 14)), y0, INK if lit else SOFT)
            if line is None:
                continue
            following = [int((x0 + (days.index(q.date[:10]) + 0.5) * step) // self.cell[0]) for q in a.posts if q.date > p.date]
            room = min([self.cols - 1 - col - 2] + ([n - col - 3 for n in following[:1]] if line == rows - 1 else []))
            text = p.title
            if p.points is not None and length(text) + 12 <= room:
                text += "  " + model.plural(p.points, "point")
            if room < 18 and col - frame[1] // self.cell[0] > 24:                   # near the right edge, the words go to the left of the pin
                text = fit(text, int(min(48, col - frame[1] // self.cell[0] - 1)))
                at = col - 1 - length(text)
            else:
                text, at = fit(text, max(0, room)), col + 2
            c.write(row + line, at, text, INK if lit else SOFT)
            c.spot(c.x(at), c.y(row + line), c.x(at + length(text)), c.y(row + line + 1), ("post", p.url))
            taken[line] = at + length(text) + 1

    def numbers(self, c, row, a, right, days):
        """What the days on screen add up to, beside the lane."""
        if not right:
            return
        col = self.cols - right + 1
        for color, s, values in ((LOOKED, a.looked, a.up), (TOOK, a.took, a.down), (STARRED, a.starred, a.stars)):
            if s is None or not values:
                continue
            total = sum(values.values())
            what = {LOOKED: model.words(s.metric).split(",")[0], TOOK: model.words(s.metric).split(",")[0], STARRED: "stars"}[color]
            text = f"{'+' if color == STARRED and total > 0 else ''}{model.number(total)} {model.noun(what, total)}"
            c.key(row, col, color)
            c.write(row, col + 2, text, INK if total else DIM)
            row += 1

    def axis(self, c, row, frame, left, right):
        days, x0, step, *_ = frame
        last = self.cols - right
        c.right(row, last, "today", DIM)
        gap = next(g for g in (7, 14, 30, 60, 90, 180) if g * step >= 11 * self.cell[0]) if step * 180 >= 11 * self.cell[0] else 180
        for back in range(gap, len(days), gap):
            col = int((x0 + (len(days) - 1 - back) * step) // self.cell[0])
            text = model.nice_day(days[-1 - back])
            if col >= left - 1 and col + length(text) < last - 6:
                c.write(row, col, text, DIM)

    def weekends(self, c, frame, y0, y1):
        days, x0, step, *_ = frame
        if len(days) > 100:
            return
        for i, d in enumerate(days):
            if model.dt.date.fromisoformat(d).weekday() >= 5:
                c.box(round(x0 + i * step), y0, round(x0 + (i + 1) * step), y1, (30, 30, 32))

    def board(self, c):
        row = self.head(c, model.overview_headline(self.projects, self.today)) + 1
        left, right = self.sides()
        frame = self.frame(left, right, 30)
        lanes = [Lane(p, frame[0]) for p in self.projects]
        shown = [a for a in lanes if any(a.up.values()) or any(a.down.values()) or any(a.stars.values()) or a.posts]
        quiet = [a for a in lanes if a not in shown]
        foot = FOOT if self.rows >= 34 else 0
        room = self.rows - 1 - foot - (row + 3) - 2 - (2 if quiet else 0)
        shown, hidden = self.fitting(shown, room)
        frame, scale, need = self.heights(shown, room, frame) if shown else (frame, (1, 1), [])
        row = self.legend(c, row, scale) + 1
        spare = max(0, room - sum(u + d + 2 + self.labels(a) for (u, d), a in zip(need, shown)))
        between = 1 + min(2, spare // max(1, len(shown)))
        end = row + sum(u + d + 1 + between + self.labels(a) for (u, d), a in zip(need, shown))
        self.weekends(c, frame, c.y(row), c.y(end))
        for a, (up, down) in zip(shown, need):
            i = lanes.index(a) if a in lanes else 0
            water = row + self.labels(a) + up
            tall = up + 1 + down + self.labels(a)
            if i == self.chosen:
                c.box(0, c.y(row), max(2, self.cell[0] / 5), c.y(row + tall), INK)
            c.spot(0, c.y(row), c.w, c.y(row + tall), ("project", i))
            c.write(water, 1, a.project.name, INK, True, left - 2)
            stars = model.stars_now(a.project.series)
            if stars is not None:
                c.write(water + 1, 1, model.plural(stars, "star"), DIM, room=left - 2)
            self.lane(c, row, a, up, down, scale, frame, left)
            self.numbers(c, min(water - 1, row + tall - 3) if tall >= 3 else row, a, right, frame[0])
            row += tall + between
        self.axis(c, row, frame, left, right)
        row += 2
        if quiet or hidden:
            names = [a.project.name for a in quiet]
            text = "Nothing in 30 days: " + ", ".join(names) if names else ""
            if hidden:
                text += ("   " if text else "") + f"{hidden} more: press ↓ or make the pane taller"
            c.write(row, 1, text, DIM, room=self.cols - 2)
        if foot:
            self.foot(c, self.rows - 1 - foot, lanes[self.chosen] if lanes else None)

    def fitting(self, lanes, room):
        """The lanes that fit when each is as low as it can be, scrolled so the chosen one is among them."""
        most = max(1, room // 5)
        if len(lanes) <= most:
            self.first = 0
            return lanes, 0
        names = [a.project.name for a in lanes]
        now = self.projects[self.chosen].name
        if now in names:
            self.first = max(min(self.first, names.index(now)), names.index(now) - most + 1)
        self.first = min(self.first, len(lanes) - most)
        return lanes[self.first:self.first + most], len(lanes) - most

    def foot(self, c, row, a):
        """What the mouse is on: a day, a post, or else the chosen project."""
        c.box(c.x(1), c.y(row) + self.cell[1] // 2, c.x(self.cols - 1), c.y(row) + self.cell[1] // 2 + 1, LINE)
        row += 1
        kind = self.hover[0] if self.hover else None
        if kind == "post":
            p = next((p for x in self.projects for p in x.posts if p.url == self.hover[1]), None)
            project = next((x for x in self.projects if p in x.posts), None)
            if p:
                return self.about_post(c, row, p, Lane(project, [self.today]), True)
        if kind and kind != "post":
            project = next((p for p in self.projects if p.name == kind), None)
            if project:
                return self.about_day(c, row, project, self.hover[1])
        if a is None:
            return
        c.write(row, 1, a.project.name, INK, True)
        for i, line in enumerate(wrap(model.headline(a.project.series, a.project.posts, self.today), self.cols - 2, 2)):
            c.write(row + 1 + i, 1, line, SOFT)
        if a.took and model.inflated(a.took.source, a.took.metric):
            c.write(row + 3, 1, f"{model.words(a.took.metric).split(',')[0].capitalize()} include bots and CI.", DIM)
        if self.notes:
            c.write(row + 4, 1, self.notes[0] + (f"  (and {len(self.notes) - 1} more: ripples notes)" if len(self.notes) > 1 else ""), DIM, room=self.cols - 2)

    def about_day(self, c, row, project, day):
        when = model.dt.date.fromisoformat(day)
        col = c.write(row, 1, project.name, INK, True)
        c.write(row, col + 2, f"{when:%A} {when.day} {when:%b}" + (", so far" if day == self.today else ""), DIM)
        row += 1
        for lane, color in (("visits", LOOKED), ("installs", TOOK), ("stars", STARRED)):
            got = []
            for s in project.series:
                v = s.values.get(day) if s.kind == "daily" else s.change(day) if s.kind == "total" else None
                if v is not None and model.lane(s.metric) == lane and not (s.metric == "stars" and got):
                    got.append(f"{s.amount(v)}" + (" more" if s.kind == "total" else ""))
            c.key(row, 1, color)
            c.write(row, 3, ",  ".join(got) if got else "not recorded", INK if got else DIM, room=self.cols - 4)
            row += 1
        for p in [p for p in project.posts if p.date[:10] == day][:2]:
            c.write(row, 3, f"{model.SOURCE_NAMES.get(p.source, p.source)}: {p.title}", SOFT, room=self.cols - 4)
            row += 1

    def about_post(self, c, row, p, a, whole=False):
        """A post and what the three days after it did, against the three before."""
        lit = whole or self.hover and self.hover[0] == "post" and self.hover[1] == p.url
        score = [model.plural(p.points, "point")] if p.points is not None else []
        score += [model.plural(p.comments, "comment")] if p.comments else []
        aside = c.right(row, self.cols - 1, ", ".join(score), DIM) if score else self.cols
        col = c.write(row, 1, model.nice_day(p.date), DIM)
        col = c.write(row, 9, model.SOURCE_NAMES.get(p.source, p.source), DIM)
        c.write(row, col + 2, p.title, INK if lit else SOFT, whole, room=aside - col - 4)
        c.spot(0, c.y(row), c.w, c.y(row + 2), ("post", p.url))
        col = 9
        for color, s in ((LOOKED, a.looked), (TOOK, a.took), (STARRED, a.starred)):
            if s is None:
                continue
            x = model.around(s, p.date[:10], self.today)
            if x["after"] is None or x["before"] is None:
                text = "three days not over yet" if x["waiting"] else "days missing"
                if color != LOOKED:
                    continue
            else:
                text = f"{model.number(x['before'])} → {model.number(x['after'])} {model.words(s.metric).split(',')[0]}"
            if col + length(text) + 2 >= self.cols:
                break
            c.key(row + 1, col, color)
            col = c.write(row + 1, col + 2, text, SOFT) + 3

    def page(self, c):
        project = self.projects[self.chosen]
        row = self.head(c, model.headline(project.series, project.posts, self.today), project.name) + 1
        left, right = 1, self.sides()[1]
        frame = self.frame(left, right, self.span)
        a = Lane(project, frame[0])
        rest = [s for s in model.charts(project.series) if s not in (a.looked, a.took, a.starred) and model.lane(s.metric) in ("visits", "installs")][:3]
        froms = sorted(((s.latest()[1], model.words(s.metric)) for s in project.series if s.metric.startswith("referrer:")), reverse=True)[:6]
        pages = sorted(((s.latest()[1], model.words(s.metric)) for s in project.series if s.metric.startswith("page:")), reverse=True)[:6]
        other = self.others(project, a, rest)
        posts = sorted(project.posts, key=lambda p: p.date, reverse=True)[:max(1, (self.rows - 34) // 4)] if self.rows >= 34 else []
        lists = max(len(froms), len(other)) + 2 if (froms or other) and self.rows >= 30 else 0
        below = (len(posts) * 3 + 1 if posts else 0) + lists + 1
        room = max(6, self.rows - row - 4 - below - (5 * len(rest) if self.rows >= 50 else 0))
        rest = rest if self.rows >= 50 else []
        frame, scale, need = self.heights([a], room, frame)
        row = self.legend(c, row, scale, thing(a.looked) or "visits", thing(a.took) or "downloads") + 1
        up, down = need[0]
        self.weekends(c, frame, c.y(row), c.y(row + self.labels(a) + up + 1 + down))
        self.numbers(c, max(row, row + self.labels(a) + up - 1), a, right, frame[0])
        row = self.lane(c, row, a, up, down, scale, frame, left)
        self.axis(c, row, frame, left, right)
        row += 2
        for s in rest:                                      # more counts of the same kind, each on its own scale, which is said
            row = self.small(c, row, s, frame, right)
        if posts:
            c.write(row, 1, "Posts", INK, True)
            c.write(row, 9, "the three days before → the three days from it on", DIM)
            row += 1
            for p in posts:
                self.about_post(c, row, p, a)
                row += 3
        elif self.rows >= 34:
            c.write(row, 1, "No posts yet. Mark one with: ripples post URL TITLE", DIM, room=self.cols - 2)
            row += 2
        if lists and row + 2 < self.rows - 2:
            self.lists(c, row, froms or pages, "Where visits came from, last 14 days" if froms else "Pages, last 14 days", other)

    def others(self, project, a, rest):
        """The numbers that have no chart: rolling counts, forks, members."""
        drawn = [(s.source, s.thing, s.metric) for s in (a.looked, a.took, a.starred, *rest) if s]
        out = []
        for s in project.series:
            if (s.source, s.thing, s.metric) in drawn or s.metric.startswith(("referrer:", "page:")) or s.kind == "daily":
                continue
            v = s.latest()[1]
            if v:
                out.append((model.number(v) if s.kind != "rank" else f"#{v:.0f}", model.words(s.metric) if s.source == "dependents" else s.title))
        return out[:6]

    def lists(self, c, row, bars, title, other):
        """Ranked bars on the left, plain numbers on the right."""
        half = self.cols // 2 if bars and other and self.cols >= 80 else self.cols - 1
        if bars:
            c.write(row, 1, title, INK, True, half - 2)
            most, wide = bars[0][0] or 1, max(length(w) for _, w in bars)
            wide = min(wide, half // 2)
            for i, (v, words) in enumerate(bars):
                if row + 1 + i >= self.rows - 2:
                    break
                c.write(row + 1 + i, 1, words, SOFT, room=wide)
                x = c.x(wide + 2)
                room = c.x(half - 8) - x
                c.box(x, c.y(row + 1 + i) + self.cell[1] * 0.3, x + max(2, room * v / most), c.y(row + 1 + i) + self.cell[1] * 0.7, LOOKED)
                c.write(row + 1 + i, wide + 3 + int(room * v / most / self.cell[0]), model.number(v), INK)
        if other and (not bars or half < self.cols - 1):
            col = half + 2 if bars else 1
            c.write(row, col, "Also", INK, True)
            for i, (v, words) in enumerate(other):
                if row + 1 + i < self.rows - 2:
                    c.right(row + 1 + i, col + 7, v, INK)
                    c.write(row + 1 + i, col + 9, words, SOFT)

    def small(self, c, row, s, frame, right):
        days, x0, step, *_ = frame
        got = by_day(s, days)
        most = max(got.values(), default=0) or 1
        color = LOOKED if model.lane(s.metric) == "visits" else TOOK
        floor, tall = round(c.y(row + 3)), self.cell[1] * 2
        for i, d in enumerate(days):
            if d in got:
                x = round(x0 + i * step)
                c.box(x, floor - 1, round(x + step) + 1, floor, (74, 74, 78))
                c.box(x + 1, floor - round(tall * max(0, got[d]) / most), max(x + 2, round(x + step) - 1), floor, mix(color, BACK, 0.45 if d == self.today else 0))
        c.write(row, 1, thing(s), SOFT)
        c.write(row, length(thing(s)) + 3, f"most in a day: {model.number(most)}", DIM)
        if right:
            c.write(row + 2, self.cols - right + 3, f"{model.number(sum(got.values()))} in all", INK)
        return row + 5

    # ---- acting

    def move(self, x, y):
        """The mouse moved. True if the screen has to be drawn again."""
        got = self.canvas.at(x, y) if self.canvas else None
        now = None
        if got and got[0] == "day":
            now = got[1], got[2]
        elif got and got[0] == "post":
            now = got
        chosen = self.chosen
        if not self.open and got:
            name = got[1] if got[0] == "day" else None
            self.chosen = got[1] if got[0] == "project" else next((i for i, p in enumerate(self.projects) if p.name == name), self.chosen)
        changed = now != self.hover or chosen != self.chosen
        self.hover = now
        return changed

    def press(self, x, y):
        got = self.canvas.at(x, y) if self.canvas else None
        if not got:
            return
        if got[0] == "post":
            self.open_url(got[1])
        elif not self.open:
            self.chosen = got[1] if got[0] == "project" else next(i for i, p in enumerate(self.projects) if p.name == got[1])
            self.open, self.hover = True, None

    def wheel(self, x, y, up):
        if not self.open:
            self.key("up" if up else "down")

    def key(self, name):
        if name in ("q", "quit"):
            self.done = True
        elif name == "escape":
            if self.open and len(self.projects) > 1:
                self.open, self.hover = False, None
            else:
                self.done = True
        elif name == "r" and self.can_fetch and not self.fetching:
            self.wants_fetch = True
        elif name in SPANS and self.open:
            self.span, self.hover = SPANS[name], None
        elif not self.projects:
            return
        elif name == "enter":
            self.open, self.hover = True, None
        elif name in ("up", "k", "left", "h", "down", "j", "right", "l", "tab"):
            step = -1 if name in ("up", "k", "left", "h") else 1
            self.chosen, self.hover = (self.chosen + step) % len(self.projects), None
