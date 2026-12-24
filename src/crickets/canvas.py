"""A pane: shapes in pixels, with words over them in the terminal's own font."""
import functools, unicodedata

from PIL import Image, ImageDraw, ImageFont

BACK, INK, SOFT, DIM, LINE = (25, 25, 25), (238, 238, 238), (178, 178, 178), (124, 124, 124), (56, 56, 58)
# Eight hues that stay apart for color-blind readers, in this order, on this background.
BLUE, ORANGE, AQUA, YELLOW, PINK, GREEN, VIOLET, RED = ((51, 140, 237), (231, 102, 36), (0, 168, 136), (210, 142, 5), (226, 77, 139), (10, 172, 35),
                                                        (152, 135, 239), (235, 98, 99))


def width(c):
    return 0 if unicodedata.combining(c) or c in "\u200b\u200d\ufe0f" else 2 if unicodedata.east_asian_width(c) in "WF" else 1


def length(text):
    return sum(map(width, text))


def fit(text, room):
    """The text, cut with an ellipsis if it is wider than the room."""
    text = "".join(c for c in text if c.isprintable())
    if length(text) <= room:
        return text
    out, used = "", 0
    for c in text:
        used += width(c)
        if used > room - 1:
            break
        out += c
    return out.rstrip() + "…" if room > 0 else ""


def wrap(text, room, most=99):
    """Lines of at most `room` cells. What doesn't fit in `most` lines is cut with an ellipsis."""
    lines, words = [""], " ".join(text.split()).split(" ")
    for i, w in enumerate(words):
        if lines[-1] and length(lines[-1]) + 1 + length(w) > room:
            if len(lines) == most:
                lines[-1] = fit(lines[-1] + " " + " ".join(words[i:]), room)
                break
            lines.append("")
        lines[-1] = fit(f"{lines[-1]} {w}".strip(), room)
    return lines


def mix(a, b, t):
    """The color between a and b."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


@functools.lru_cache(8)
def display(size):
    for path, index in (("/System/Library/Fonts/HelveticaNeue.ttc", 1), ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0)):
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            continue
    return ImageFont.load_default(size)


class Canvas:
    def __init__(self, cols, rows, cell):
        self.cols, self.rows, self.cell = cols, rows, cell
        self.w, self.h = round(cols * cell[0]), round(rows * cell[1])
        self.im = Image.new("RGB", (max(1, self.w), max(1, self.h)), BACK)
        self.g = ImageDraw.Draw(self.im)
        self.cells, self.spots = {}, []         # (row, col) -> (character, color, bold); (x0, y0, x1, y1, value)

    def x(self, col):
        return col * self.cell[0]

    def y(self, row):
        return row * self.cell[1]

    def write(self, row, col, text, color=INK, bold=False, room=None):
        """Words from a cell on. Returns the column after them."""
        text = fit(text, min(self.cols - col, self.cols if room is None else room))
        if not 0 <= row < self.rows:
            return col + length(text)
        for c in text:
            if width(c) and col >= 0:
                self.cells[row, col] = c, color, bold
            col += width(c)
        return col

    def right(self, row, col, text, color=INK, bold=False, room=None):
        """Words that end just before a column."""
        text = fit(text, col if room is None else room)
        self.write(row, col - length(text), text, color, bold)
        return col - length(text)

    def box(self, x0, y0, x1, y1, fill=None, line=None, wide=1, r=0):
        if x1 > x0 and y1 > y0:
            at = (x0, y0, max(x0, x1 - 1), max(y0, y1 - 1))
            if r:
                self.g.rounded_rectangle(at, r, fill, line, wide)
            else:
                self.g.rectangle(at, fill, line, wide)

    def big(self, x, y, text, size, color=INK):
        """A number too large for the terminal's own letters. Returns its width."""
        f = display(round(size))
        self.g.text((x, y), text, color, f, anchor="lt")
        return self.g.textlength(text, f)

    def key(self, row, col, color, hollow=False):
        """A small square that stands for a color, in the space of one character and a half."""
        s, (w, h) = round(self.cell[1] * 0.42), self.cell
        x, y = round(self.x(col) + 1), round(self.y(row) + (h - s) / 2)
        self.box(x, y, x + s, y + s, None if hollow else color, color if hollow else None, max(1, round(h / 16)))
        return col + 2

    def card(self, row, col, rows, cols, fill=(44, 44, 47)):
        """A panel over whatever is there."""
        for r in range(row, row + rows):
            for c in range(col - 1, col + cols):
                self.cells.pop((r, c), None)
        self.box(self.x(col), self.y(row), self.x(col + cols), self.y(row + rows), fill, (84, 84, 88), r=round(self.cell[1] / 4))

    def spot(self, x0, y0, x1, y1, value):
        self.spots.append((x0, y0, x1, y1, value))

    def at(self, x, y):
        return next((s[4] for s in reversed(self.spots) if s[0] <= x < s[2] and s[1] <= y < s[3]), None)

    def text(self):
        """The words as terminal output."""
        out, last = ["\x1b[0;48;2;%d;%d;%dm" % BACK], None
        out += [f"\x1b[{r + 1};1H\x1b[2K" for r in range(self.rows)]
        for (row, col), (c, color, bold) in sorted(self.cells.items()):
            if last != (row, col):
                out.append(f"\x1b[{row + 1};{col + 1}H")
            style = "\x1b[%d;38;2;%d;%d;%dm" % (1 if bold else 22, *color)
            if out[-1] != style and (last is None or style != before):
                out.append(style)
            before, last = style, (row, col + width(c))
            out.append(c)
        return "".join(out) + "\x1b[0m"

    def picture(self):
        """Shapes and words as one image, for documentation and for looking at without a terminal."""
        im = self.im.copy()
        g, fonts = ImageDraw.Draw(im), {}
        for (row, col), (c, color, bold) in self.cells.items():
            if bold not in fonts:
                try:
                    fonts[bold] = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", round(self.cell[0] / 0.602), index=int(bold))
                except OSError:
                    fonts[bold] = ImageFont.load_default(round(self.cell[0] / 0.602))
            g.text((self.x(col), self.y(row + 0.73)), c, color, fonts[bold], anchor="ls")
        return im
