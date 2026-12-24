"""The pictures: one project as a stack of charts on one time axis, or every project as a row. Nothing here knows about terminals."""
import functools, re

from PIL import Image, ImageDraw, ImageFont

from . import model
from .model import nice_day, number, plural, shift

BACK = (25, 25, 25)
CARD, EDGE, GRID = (38, 38, 40), (70, 70, 74), (50, 50, 52)
TEXT, SOFT, FAINT = (236, 236, 232), (165, 165, 160), (112, 112, 108)
POST = (232, 232, 226)
COLORS = {"visits": (86, 156, 240), "installs": (48, 184, 132), "stars": (232, 172, 40), "other": (164, 148, 244)}
UP, DOWN = (72, 190, 130), (236, 112, 98)


@functools.lru_cache(maxsize=64)
def font(size):
    return ImageFont.load_default(size)


def plain(text):
    """Text the built-in font can draw: emoji and other scripts would come out as boxes."""
    return re.sub(r"  +", " ", "".join(c for c in text if " " <= c <= "\u024f" or c in "‘’“”…–—•€")).strip()


class Canvas:
    """An image drawn in logical units, so a sharp screen only changes the scale."""

    def __init__(self, width, height, u):
        self.u = u
        self.w, self.h = width / u, height / u
        self.im = Image.new("RGB", (width, height), BACK)
        self.g = ImageDraw.Draw(self.im)

    def px(self, *v):
        return [round(x * self.u) for x in v]

    def font(self, size):
        return font(max(8, round(size * self.u)))

    def length(self, text, size):
        return self.g.textlength(text, self.font(size)) / self.u

    def fit(self, text, size, room):
        text = plain(text)
        if self.length(text, size) <= room:
            return text
        while text and self.length(text + "…", size) > room:
            text = text[:-1]
        return text.rstrip() + "…" if text else ""

    def wrap(self, text, size, room, lines):
        out, line = [], ""
        for word in plain(text).split():
            if line and self.length(line + " " + word, size) > room:
                out.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        out.append(line)
        if len(out) > lines:
            out[lines - 1:] = [" ".join(out[lines - 1:])]
        return [self.fit(t, size, room) for t in out]

    def text(self, x, y, text, size=12, color=TEXT, anchor="la"):
        self.g.text(tuple(self.px(x, y)), plain(text), color, self.font(size), anchor=anchor)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, r=0):
        box = self.px(x0, y0, x1, y1)
        box[2], box[3] = max(box[2], box[0] + 1), max(box[3], box[1] + 1)
        self.g.rounded_rectangle(box, round(r * self.u), fill=fill, outline=outline, width=max(1, round(self.u)))

    def line(self, x0, y0, x1, y1, color, width=1):
        self.g.line(self.px(x0, y0, x1, y1), color, max(1, round(width * self.u)))

    def smooth(self, box, runs, color, width=2):
        """Lines with soft edges: drawn three times as large on a mask, then shrunk."""
        x0, y0, x1, y1 = box
        pad = 4
        ox, oy = self.px(x0 - pad, y0 - pad)
        w, h = self.px(x1 - x0 + 2 * pad, y1 - y0 + 2 * pad)
        if w <= 0 or h <= 0:
            return
        k = 3
        mask = Image.new("L", (w * k, h * k))
        g = ImageDraw.Draw(mask)
        t = max(1, round(width * self.u * k))
        for run in runs:
            pts = [((x * self.u - ox) * k, (y * self.u - oy) * k) for x, y in run]
            if len(pts) > 1:
                g.line(pts, 255, t, "curve")
            for x, y in (pts if len(pts) == 1 else []):
                g.ellipse((x - t, y - t, x + t, y + t), 255)
        self.im.paste(color, (ox, oy), mask.resize((w, h), Image.LANCZOS))


def mix(color, amount):
    return tuple(round(b + (c - b) * amount) for c, b in zip(color, BACK))


def bars(c, box, s, axis, top, color, today):
    """Daily counts. A recorded zero leaves a short mark on the baseline; an unrecorded day leaves nothing."""
    x0, y0, x1, y1 = box
    step = (x1 - x0) / len(axis)
    gap = min(2.0, step * 0.25)
    for i, day in enumerate(axis):
        v = s.values.get(day)
        if v is None:
            continue
        x = x0 + i * step
        h = max((y1 - y0) * v / top, 1.5) if v > 0 else 1.0
        fill = color if v > 0 else mix(color, 0.45)
        if day >= today:
            fill = mix(color, 0.5)              # the day isn't over
        c.rect(x + gap / 2, y1 - h, x + step - gap / 2, y1, fill=fill, r=min(2, step / 4) if h > 4 else 0)


def path(c, box, s, axis, low, top, color):
    """A total over time. The line breaks wherever a day is missing."""
    x0, y0, x1, y1 = box
    step = (x1 - x0) / len(axis)
    runs, run = [], []
    for i, day in enumerate(axis):
        v = s.values.get(day)
        if v is None:
            run and runs.append(run)
            run = []
        else:
            run.append((x0 + (i + 0.5) * step, y1 - (y1 - y0) * (v - low) / ((top - low) or 1)))
    run and runs.append(run)
    c.smooth(box, runs, color)


def axis_for(today, span, series):
    """The days to show: up to `span`, but no more empty days in front than the data needs."""
    first = min((min(s.values) for s in series if s.values), default=today)
    start = max(shift(today, 1 - span), min(first, shift(today, -13)))
    return model.days(start, today)


def week_words(s, today):
    """The line beside a chart's title."""
    w = model.week(s, today)
    day, last = s.latest()
    if s.kind == "total":
        out = [(f"{number(last)} on {nice_day(day)}", SOFT)]
        if w and w["this"] is not None:
            out.append((f"{'+' if w['this'] >= 0 else '-'}{number(abs(w['this']))} in a week" if w["this"] else "no change in a week", UP if w["this"] > 0 else DOWN if w["this"] < 0 else SOFT))
        return out
    if not w or w["this"] is None:
        return [(f"{number(last)} on {nice_day(day)}", SOFT)]
    out = [(f"{number(w['this'])} in the week to {nice_day(w['to'])}", SOFT)]
    if w["before"] is not None:
        d = w["this"] - w["before"]
        out.append((f"was {number(w['before'])}", UP if d > 0 else DOWN if d < 0 else SOFT))
    return out


def latest_words(project):
    """Numbers without a chart: what they are right now."""
    charted = {(s.source, s.thing, s.metric) for s in model.charts(project.series)}
    out, referrers = [], []
    stars = model.stars_now(project.series)
    if stars is not None:
        out.append(plural(stars, "star"))
    for s in project.series:
        if (s.source, s.thing, s.metric) in charted or s.kind not in ("total", "rolling") or s.metric == "stars":
            continue
        if s.metric.startswith("referrer:"):
            referrers.append((s.latest()[1], s.metric[9:]))
        elif not s.metric.startswith("page:"):
            name, v = model.SOURCE_NAMES.get(s.source, s.source), number(s.latest()[1])
            if s.metric == "dependents":
                out.append(f"{v} package{' depends' if s.latest()[1] == 1 else 's depend'} on {s.thing.split('/', 1)[-1]}")
            else:
                out.append(f"{name} {model.words(s.metric)} {v}")
    ranks = [s for s in project.series if s.kind == "rank"]
    out = [f"#{number(s.latest()[1])} on the Hacker News front page, {nice_day(s.latest()[0])}" for s in ranks] + out
    lines = []
    if out:
        lines.append(("Now", "  ·  ".join(out)))
    if referrers:
        lines.append(("Visitors came from", "  ·  ".join(f"{name} {number(v)}" for v, name in sorted(referrers, reverse=True)[:5]) + "  (GitHub, last 14 days)"))
    return lines


def tooltip(c, x, y, rows):
    """A card of (text, color, size) rows near the pointer, kept inside the picture."""
    w = min(c.w - 16, max(c.length(plain(t), s) for t, _, s in rows) + 24)
    h = sum(s + 7 for _, _, s in rows) + 14
    left = x + 16 if x + 16 + w < c.w - 8 else x - 16 - w
    left = min(max(8, left), c.w - 8 - w)
    top = min(max(8, y - 20), c.h - 8 - h)
    c.rect(left, top, left + w, top + h, fill=CARD, outline=EDGE, r=8)
    yy = top + 9
    for text, color, size in rows:
        c.text(left + 12, yy, c.fit(text, size, w - 24), size, color)
        yy += size + 7


def post_card(project, post, today):
    rows = [(f"{model.SOURCE_NAMES.get(post.source, post.source)}, {nice_day(post.date)}", SOFT, 11), (post.title, TEXT, 13)]
    if post.points is not None:
        rows.append((f"{plural(post.points, 'point')}, {plural(post.comments or 0, 'comment')}", SOFT, 11))
    day = post.date[:10]
    compared = []
    for s in model.charts(project.series):
        a = model.around(s, day, today)
        if a["before"] is None and a["after"] is None:
            continue
        before = "unknown" if a["before"] is None else number(a["before"])
        after = "not over yet" if a["waiting"] else "unknown" if a["after"] is None else number(a["after"])
        color = TEXT
        if a["before"] is not None and a["after"] is not None:
            color = UP if a["after"] > a["before"] else DOWN if a["after"] < a["before"] else TEXT
        compared.append((f"{s.title}:  {before}, then {after}", color, 12))
    if compared:
        rows.append(("3 days before, then 3 days from the post", FAINT, 11))
        rows += compared[:6]
    else:
        rows.append(("Not enough recorded days to compare", FAINT, 11))
    rows.append(("Click to open", FAINT, 11))
    return rows


def current(c, project, y):
    """When there is nothing to chart: what is known now, as a tidy list."""
    pad, got = 16, [s for s in project.series if s.kind in ("total", "rolling") and not s.metric.startswith(("referrer:", "page:"))]
    cols = max(1, min(4, int((c.w - 2 * pad) // 230)))
    wide = (c.w - 2 * pad) / cols
    if got:
        c.text(pad, y, "Charts start once a second day is recorded. Today:", 12, SOFT)
        y += 30
    fits = max(1, int((c.h - y - 20) // 54)) * cols
    for i, s in enumerate(got[:fits]):
        x, top = pad + (i % cols) * wide, y + (i // cols) * 54
        c.text(x, top, number(s.latest()[1]), 20, TEXT)
        c.text(x, top + 28, c.fit(f"{s.title}, {s.thing}", 11, wide - 16), 11, FAINT)
    y += ((min(len(got), fits) + cols - 1) // cols) * 54 + 10
    for p in sorted(project.posts, key=lambda p: p.date, reverse=True):
        if y > c.h - 24:
            break
        c.text(pad, y, c.fit(f"{nice_day(p.date)}  {model.SOURCE_NAMES.get(p.source, p.source)}: {p.title}", 12, c.w - 2 * pad), 12, SOFT)
        y += 22


def detail(width, height, u, project, today, span=30, hover=None):
    """One project. Returns the image and where things are: {"posts": [(box, post)], "plot": box, "days": [...]}."""
    c = Canvas(width, height, u)
    pad = 16
    wide = c.w - 2 * pad
    y = 10
    for line in c.wrap(model.headline(project.series, project.posts, today), 17, wide, 2):
        c.text(pad, y, line, 17)
        y += 23
    shown = model.charts(project.series)
    axis = axis_for(today, span, shown)
    posts = [p for p in project.posts if axis[0] <= p.date[:10] <= today]
    x0, x1 = pad, c.w - pad
    step = (x1 - x0) / len(axis)
    middle = lambda day: x0 + (axis.index(day) + 0.5) * step

    foot = []
    for label, text in latest_words(project) if shown else []:
        room = wide - c.length(label, 11) - 10
        foot += [(label if i == 0 else "", line, c.length(label, 11)) for i, line in enumerate(c.wrap(text, 11, room, 2))]
    foot_h = len(foot) * 18 + 6
    # posts: a numbered flag over each one's day, with its title where there is room
    flags, labels_y = [], y + 4
    ends = [x0, x0]
    for n, p in enumerate(posts if shown else [], 1):
        x = middle(p.date[:10])
        after = next((middle(o.date[:10]) for o in posts[n:] if o.date[:10] > p.date[:10]), x1)
        room = min(420, max(150, after - x - 40))           # up to the next post, if that is far enough
        label = c.fit(p.title, 11, room)
        wanted = c.length(label, 11) + 22
        left = min(x - 8, x1 - wanted)
        row = next((r for r in (0, 1) if ends[r] <= left), None)
        if row is None:
            row = min((0, 1), key=lambda r: ends[r])
            left, label, wanted = max(x - 8, ends[row]), "", 18
        flags.append((n, p, x, left, labels_y + row * 20, label, wanted))
        ends[row] = left + wanted + 4
    posts_h = 0 if not flags else 20 * (2 if any(f[4] > labels_y for f in flags) else 1) + 6
    top = labels_y + posts_h
    axis_h = 20
    silent = [s for s in shown if s.kind == "daily" and any(d in s.values for d in axis) and not any(s.values.get(d) for d in axis)]
    drawn = [s for s in shown if s not in silent]
    room = c.h - top - axis_h - foot_h - 4 - 20 * len(silent)
    count = min(len(drawn), max(1, int(room // 74))) if drawn else 0
    where = {"posts": [], "days": axis, "plot": (x0, top, x1, c.h - foot_h - axis_h), "flags": flags}

    if not shown:
        current(c, project, top + 8)
    else:
        each = min(190, room / count) if count else 0
        bottom = top + count * each + 20 * len(silent)
        where["plot"] = (x0, top, x1, bottom)
        for i, s in enumerate(drawn[:count]):
            a = top + i * each
            color = COLORS[model.lane(s.metric)]
            title = s.title
            if sum(t.title == title for t in shown) > 1:
                title += f", {s.thing}"
            c.rect(x0, a + 7, x0 + 8, a + 15, fill=color, r=2)
            c.text(x0 + 14, a + 4, title, 13)
            x = x0 + 14 + c.length(title, 13) + 10
            for text, tint in week_words(s, today):
                c.text(x, a + 5, text, 11, tint)
                x += c.length(text, 11) + 8
            note = "counts bots and CI" if model.inflated(s.source, s.metric) else ""
            box = (x0, a + 24, x1, a + each - 8)
            where.setdefault("boxes", []).append((box[1] - 2, box[3]))
            values = [s.values[d] for d in axis if d in s.values]
            if not values:
                c.text(x0, (box[1] + box[3]) / 2, "nothing recorded in this range", 11, FAINT, "lm")
            elif s.kind == "daily":
                high = max(values) or 1
                bars(c, box, s, axis, high, color, today)
                peak = f"most in a day {number(max(values))}"
                note = f"{note}  ·  {peak}" if note else peak
            else:
                low, high = min(values), max(values)
                if low == high:
                    low, high = low - 1, high + 1
                path(c, box, s, axis, low, high, color)
                note = f"{number(min(values))} to {number(max(values))}"
            if note and x + 14 + c.length(note, 10) < x1:
                c.text(x1, a + 6, note, 10, FAINT, "ra")
            c.line(x0, box[3] + 0.5, x1, box[3] + 0.5, GRID)
        for i, s in enumerate(silent):
            a = top + count * each + i * 20
            known = sum(d in s.values for d in axis if d < today)
            what = model.words(s.metric) if sum(model.words(t.metric) == model.words(s.metric) for t in shown) == 1 else s.title
            when = f"in {len(axis)} days" if known >= len(axis) - 1 else f"in the {known} days recorded"
            c.rect(x0, a + 7, x0 + 8, a + 15, fill=mix(COLORS[model.lane(s.metric)], 0.5), r=2)
            c.text(x0 + 14, a + 4, f"No {what} {when}", 12, SOFT)
        # dates under the last chart
        every = max(1, round(len(axis) / max(2, wide // 90)))
        for i in range(len(axis) - 1, -1, -every):
            x = x0 + (i + 0.5) * step
            text = "today" if axis[i] == today else nice_day(axis[i])
            half = c.length(text, 10) / 2
            c.text(min(max(x, x0 + half), x1 - half), bottom + 4, text, 10, FAINT, "ma")

    bottom = where["plot"][3]
    for n, p, x, left, ly, label, w in flags:
        hot = hover and hover[0] == "post" and hover[1] == n - 1
        ink = POST if hot else mix(POST, 0.55)
        for a, b in [(ly + 17, top + 2), *where.get("boxes", [])]:     # through the plots, not through their titles
            yy = a
            while yy < b:                                        # dashed, so it never reads as data
                c.line(x, yy, x, min(yy + 4, b), ink, 1.6 if hot else 1)
                yy += 7
        if not left <= x <= left + 16:
            c.line(left + 8, ly + 16, x, ly + 24, ink)
        c.rect(left, ly, left + 16, ly + 16, fill=POST if hot else (200, 200, 194), r=8)
        c.text(left + 8, ly + 8, str(n), 10, BACK, "mm")
        if label:
            c.text(left + 21, ly + 2, label, 11, TEXT if hot else SOFT)
        where["posts"].append(((left - 2, ly - 2, left + w, ly + 18), p))

    yy = c.h - foot_h + 2
    for label, text, indent in foot:
        c.text(pad, yy, label, 11, FAINT)
        c.text(pad + indent + 10, yy, text, 11, SOFT)
        yy += 18

    if hover and hover[0] == "day" and shown and hover[1] < len(axis):
        day = axis[hover[1]]
        x = x0 + (hover[1] + 0.5) * step
        c.line(x, top, x, bottom, mix(TEXT, 0.35))
        rows = [(f"{nice_day(day)}{' (not over yet)' if day >= today else ''}", TEXT, 13)]
        for s in drawn[:count] + silent:
            v = s.values.get(day)
            if v is None:
                text = f"{s.title}: not recorded"
            elif s.kind == "daily":
                text = s.amount(v)
                side = model.SIDEKICKS.get(s.metric)
                other = next((t for t in project.series if (t.source, t.thing, t.metric) == (s.source, s.thing, side)), None)
                if other and day in other.values:
                    n = other.values[day]
                    text += f", {number(n)} {('person' if n == 1 else 'people') if side == 'visitors' else 'unique'}"
            else:
                d = s.change(day)
                text = f"{s.title}: {number(v)}" + ("" if d is None else f" ({'+' if d >= 0 else '-'}{number(abs(d))} that day)")
            rows.append((text, SOFT if v is None else COLORS[model.lane(s.metric)], 12))
        for n, p in enumerate(posts, 1):
            if p.date[:10] == day:
                rows.append((f"Post {n}: {p.title}", TEXT, 12))
        tooltip(c, x, hover[2], rows)
    if hover and hover[0] == "post" and hover[1] < len(where["posts"]):
        box, post = where["posts"][hover[1]]
        tooltip(c, box[0], box[3] + 30, post_card(project, post, today))
    return c.im, where


def columns(project):
    """For the overview: the main series of each lane."""
    shown = model.charts(project.series)
    return [next((s for s in shown if model.lane(s.metric) == lane), None) for lane in ("visits", "installs", "stars")]


def recent(s, today):
    return {d: v for d, v in s.values.items() if shift(today, -29) <= d <= today}


def overview(width, height, u, projects, today, chosen=0, first=0):
    c = Canvas(width, height, u)
    pad = 16
    y = 12
    for line in c.wrap(model.overview_headline(projects, today), 17, c.w - 2 * pad, 2):
        c.text(pad, y, line, 17)
        y += 23
    name_w = min(200, c.w * 0.2)
    col_w = min(170, (c.w - 2 * pad - name_w) * 0.19)
    spark_x = pad + name_w
    cols = [c.w - pad - (3 - i) * col_w for i in range(3)]
    spark_w = cols[0] - spark_x - 20
    y += 14
    leads = [next((s for s in [*columns(p), *model.charts(p.series)] if s and recent(s, today)), None) for p in projects]
    axis = axis_for(today, 30, [model.Series(s.source, s.thing, s.metric, recent(s, today)) for s in leads if s])
    gaps = any(s and any(d not in s.values for d in axis if d < today) for s in leads)
    c.text(spark_x, y, c.fit(f"Last {len(axis)} days" + (", dotted where not recorded" if gaps else ""), 11, spark_w), 11, FAINT)
    second = [columns(p)[1] for p in projects]
    clones = [s.metric == "clones" for s in second if s]
    heading = "Clones" if clones and all(clones) else "Installs or clones" if any(clones) else "Installs"
    for x, title in zip(cols, ("Visits, 7 days", f"{heading}, 7 days" if heading != "Installs or clones" or col_w >= 150 else heading, "Stars")):
        c.text(x + col_w, y, title, 11, FAINT, "ra")
    y += 20
    row_h = 64
    fits = max(1, int((c.h - y - 20) // row_h))
    first = min(max(first, chosen - fits + 1), chosen) if len(projects) > fits else 0
    where = {"rows": [], "first": first}
    for i in range(first, min(len(projects), first + fits)):
        p = projects[i]
        top = y + (i - first) * row_h
        if i == chosen:
            c.rect(pad - 8, top + 2, c.w - pad + 8, top + row_h - 4, fill=CARD, r=8)
        c.text(pad, top + 14, c.fit(p.name, 14, name_w - 14), 14)
        got = columns(p)
        lead = leads[i]
        if lead:
            c.text(pad, top + 33, c.fit(lead.title, 10, name_w - 14), 10, FAINT)
            box = (spark_x, top + 12, spark_x + spark_w, top + row_h - 14)
            values = [lead.values[d] for d in axis if d in lead.values]
            color = COLORS[model.lane(lead.metric)]
            if lead.kind == "daily":
                bars(c, box, lead, axis, max(values) or 1, color, today)
            else:
                path(c, box, lead, axis, min(values), max(values), color)
            for k, day in enumerate(axis):
                if day not in lead.values and day < today:
                    x = spark_x + (k + 0.5) * spark_w / len(axis)
                    c.rect(x - 1, box[3] - 2, x + 1, box[3], fill=FAINT)
            for post in p.posts:
                if post.date[:10] in axis:
                    x = spark_x + (axis.index(post.date[:10]) + 0.5) * spark_w / len(axis)
                    c.line(x, top + 7, x, top + row_h - 14, mix(POST, 0.6))
        else:
            c.text(spark_x, top + row_h / 2, "no day-by-day numbers yet", 11, FAINT, "lm")
        for k, (x, s) in enumerate(zip(cols, got)):
            value, change, tint = "-", "", SOFT
            if k == 2:
                stars = model.stars_now(p.series)
                if stars is not None:
                    value = number(stars)
                w = model.week(s, today) if s else None
                if w and w["this"]:
                    change = f"{'+' if w['this'] >= 0 else '-'}{number(abs(w['this']))} this week"
                    tint = UP if w["this"] > 0 else DOWN if w["this"] < 0 else FAINT
            elif s:
                w = model.week(s, today)
                if w and w["this"] is not None:
                    value = number(w["this"])
                    if s.kind == "total":
                        value = ("+" if w["this"] >= 0 else "") + value
                    if w["before"] is not None:
                        change = f"was {number(w['before'])}"
                        tint = UP if w["this"] > w["before"] else DOWN if w["this"] < w["before"] else FAINT
                    if k == 1:
                        what = model.words(s.metric).split(",")[0].split()[-1] if s.metric != "release_downloads" else "release downloads"
                        said = f"{what}, with bots" if model.inflated(s.source, s.metric) else what
                        c.text(x + col_w, top + (46 if change else 34), c.fit(said, 10, col_w - 4), 10, FAINT, "ra")
                else:
                    change = "no full week"
                    tint = FAINT
                    if k == 1:
                        said = model.words(s.metric).split(",")[0] + (", with bots" if model.inflated(s.source, s.metric) else "")
                        c.text(x + col_w, top + (46 if change else 34), c.fit(said, 10, col_w - 4), 10, FAINT, "ra")
            c.text(x + col_w, top + 12, value, 16, TEXT if value != "-" else FAINT, "ra")
            c.text(x + col_w, top + 34, c.fit(change, 10, col_w - 4), 10, tint, "ra")
        where["rows"].append(((pad - 8, top, c.w - pad + 8, top + row_h), i))
    hidden = len(projects) - min(len(projects), fits)
    if hidden:
        c.text(c.w / 2, c.h - 8, f"{hidden} more: scroll or use the arrow keys", 10, FAINT, "mb")
    return c.im, where
