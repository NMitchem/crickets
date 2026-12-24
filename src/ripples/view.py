"""What is on screen and what keys and the mouse do to it. Draws through draw.py; the terminal is screen.py's job."""
import time

from . import draw

SPANS = {"1": 30, "2": 90, "3": 365}


class View:
    def __init__(self, projects, today, notes=(), news=(), fetched=None, can_fetch=True, open_url=lambda url: None):
        self.projects, self.today, self.notes, self.news = projects, today, list(notes), list(news)
        self.fetched, self.can_fetch, self.open_url = fetched, can_fetch, open_url
        self.chosen, self.span, self.hover, self.first = 0, 30, None, 0
        self.open = len(projects) == 1
        self.done = self.wants_fetch = self.fetching = False
        self.width, self.height, self.u, self.where = 1200, 800, 1.0, {}

    def resize(self, width, height, u):
        self.width, self.height, self.u = width, height, u

    def draw(self):
        if not self.projects:
            c = draw.Canvas(self.width, self.height, self.u)
            c.text(c.w / 2, c.h / 2 - 12, "Fetching…" if self.fetching else "Nothing recorded yet", 17, anchor="mm")
            c.text(c.w / 2, c.h / 2 + 16, "Press r to fetch, q to close", 12, draw.SOFT, "mm")
            return c.im
        if self.open:
            im, self.where = draw.detail(self.width, self.height, self.u, self.projects[self.chosen], self.today, self.span, self.hover)
        else:
            im, self.where = draw.overview(self.width, self.height, self.u, self.projects, self.today, self.chosen, self.first)
            self.first = self.where["first"]
        return im

    def header(self):
        """(text, highlighted) pieces for the top line."""
        out = [("All projects", not self.open)] if len(self.projects) > 1 else []
        for i, p in enumerate(self.projects):
            out += [("   " if out else "", False), (p.name, self.open and i == self.chosen)]
        return out

    def footer(self):
        said = []
        if self.fetching:
            said.append("Fetching…")
        elif self.fetched:
            ago = time.time() - self.fetched
            said.append("Fetched just now" if ago < 90 else f"Fetched {ago / 60:.0f} min ago" if ago < 5400
                        else f"Fetched {ago / 3600:.0f} h ago" if ago < 129600 else f"Fetched {ago / 86400:.0f} days ago")
        if self.news:
            said.append("Since you last looked: " + ", ".join(self.news))
        if self.notes:
            said.append(self.notes[0] + (f" (and {len(self.notes) - 1} more: ripples notes)" if len(self.notes) > 1 else ""))
        keys = ["hover: details", "1 2 3: range"] if self.open else ["click or Enter: open"]
        if self.open and len(self.projects) > 1:
            keys += ["← →: project", "Esc: all"]
        if self.can_fetch:
            keys.append("r: fetch")
        return "  ·  ".join(said), "  ·  ".join(keys + ["q: close"])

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
        elif name in SPANS:
            self.span, self.hover = SPANS[name], None
        elif not self.projects:
            return
        elif name == "enter":
            self.open, self.hover = True, None
        elif name in ("up", "k", "left", "h", "down", "j", "right", "l", "tab"):
            step = -1 if name in ("up", "k", "left", "h") else 1
            self.chosen, self.hover = (self.chosen + step) % len(self.projects), None

    def target(self, x, y):
        """What is under the pointer, in image pixels."""
        x, y = x / self.u, y / self.u
        inside = lambda b: b[0] <= x < b[2] and b[1] <= y < b[3]
        if not self.open:
            return next((("row", i) for box, i in self.where.get("rows", []) if inside(box)), None)
        for n, (box, _) in enumerate(self.where.get("posts", [])):
            if inside(box):
                return ("post", n)
        plot = self.where.get("plot")
        if plot and inside(plot):
            days = self.where["days"]
            return ("day", min(len(days) - 1, int((x - plot[0]) / (plot[2] - plot[0]) * len(days))), y)
        return None

    def move(self, x, y):
        """True if the picture has to change."""
        got = self.target(x, y)
        if not self.open:
            if got and got[1] != self.chosen:
                self.chosen = got[1]
                return True
            return False
        if got and got[0] == "day" and self.hover and self.hover[:2] == got[:2]:
            return False                # same day: don't redraw for every pixel
        changed, self.hover = got != self.hover, got
        return changed

    def click(self, x, y):
        got = self.target(x, y)
        if not got:
            return
        if got[0] == "row":
            self.chosen, self.open, self.hover = got[1], True, None
        elif got[0] == "post":
            self.open_url(self.where["posts"][got[1]][1].url)

    def wheel(self, up):
        self.key("up" if up else "down") if not self.open else None
