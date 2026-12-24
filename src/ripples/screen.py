"""The terminal: pictures out through the kitty graphics protocol, the mouse and keys in. Adapted from inkback."""
import base64, codecs, fcntl, os, re, select, signal, struct, sys, termios, threading, time, tty, unicodedata, zlib
from multiprocessing import shared_memory

from .draw import BACK

TOKEN = re.compile(rb"\x1b_G([^\x1b]*)\x1b\\|\x1b\[<(\d+);(-?\d+);(-?\d+)([Mm])|\x1b\[200~(.*?)\x1b\[201~|\x1b[\[O]([0-9;?$]*)([A-Za-z~])|(\x1b)|([\x00-\x1f\x7f])|([^\x00-\x1f\x7f\x1b]+)", re.S)
CUT_OFF = re.compile(rb"\x1b(_[^\x1b]*\x1b?|\[200~.*|\[[<0-9;?$]*|O)?$", re.S)       # an escape sequence whose end hasn't arrived yet
KEYS = {b"\r": "enter", b"\n": "enter", b"\t": "tab", b"\x03": "quit"}
ARROWS = {b"A": "up", b"B": "down", b"C": "right", b"D": "left"}
HEAD, FOOT = 1, 2


def width(c):
    return 0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1


def clip(text, cols):
    """As much of the text as fits, with nothing that could act on the terminal."""
    out, used = [], 0
    for c in filter(str.isprintable, text):
        used += width(c)
        if used > cols:
            break
        out.append(c)
    return "".join(out)


class Screen:
    def __init__(self, fd, out):
        self.fd, self.out, self.n, self.shown, self.names = fd, out, 0, 0, {}
        self.decode = codecs.getincrementaldecoder("utf-8")("ignore").decode
        self.held, self.sent = b"", None
        got = self.ask(b"\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\\x1b[?1016$p\x1b[c")
        self.pictures = b"_Gi=31;OK" in got
        self.pixels = bool(re.search(rb"\?1016;[1-4]\$y", got))         # the mouse can be reported in pixels
        self.shared = not os.environ.get("SSH_CONNECTION") and sys.version_info >= (3, 13)

    def write(self, data):
        view = memoryview(data)
        while view:
            view = view[os.write(self.out, view):]

    def ask(self, question):
        self.write(question)
        got, end = b"", time.monotonic() + 1.5
        while time.monotonic() < end and not re.search(rb"\x1b\[\?[\d;]*c", got):
            if select.select([self.fd], [], [], 0.05)[0]:
                got += os.read(self.fd, 4096)
        return got

    def start(self):
        # 1003 reports the pointer moving with no button held, which is what hovering needs
        self.write(b"\x1b[?1049h\x1b[?25l\x1b[?1003h\x1b[?1006h" + (b"\x1b[?1016h" if self.pixels else b""))

    def stop(self):
        for m in self.names.values():
            self.unlink(m)
        self.write(b"\x1b_Ga=d,d=A,q=2\x1b\\" + (b"\x1b[?1016l" if self.pixels else b"") + b"\x1b[?1006l\x1b[?1003l\x1b[?25h\x1b[?1049l")

    def fit(self, view):
        rows, cols, w, h = struct.unpack("HHHH", fcntl.ioctl(self.out, termios.TIOCGWINSZ, b"\0" * 8))
        cell = (w / cols, h / rows) if w and h else (8, 16)
        size = rows, cols, *cell
        if getattr(self, "size", None) == size:
            return False
        self.size, self.rows, self.cols, self.cell = size, rows, cols, cell
        view.resize(round(cols * cell[0]), round((rows - HEAD - FOOT) * cell[1]), max(1.0, cell[1] / 18))
        return True

    # ---- out

    def draw(self, view):
        im = view.draw()
        self.n += 1
        new = 1 + self.n % 2
        head = f"a=T,i={new},p=1,s={im.width},v={im.height},c={self.cols},r={self.rows - HEAD - FOOT},z=-1,C=1".encode()
        if self.shared:
            data = im.convert("RGBA").tobytes()
            m = shared_memory.SharedMemory(name=f"rp{os.getpid()}-{self.n}", create=True, size=len(data), track=False)
            m.buf[:len(data)] = data
            m.close()
            self.names[new] = m
            image = b"\x1b_G%s,f=32,t=s;%s\x1b\\" % (head, base64.b64encode(b"/" + m.name.lstrip("/").encode()))
        else:
            data = base64.b64encode(zlib.compress(im.tobytes(), 1))
            parts = [data[i:i + 4096] for i in range(0, len(data), 4096)]
            image = b"".join(b"\x1b_G%sm=%d;%s\x1b\\" % (head + b",f=24,o=z," if i == 0 else b"", i < len(parts) - 1, p) for i, p in enumerate(parts))
        gone = b"\x1b_Ga=d,d=I,i=%d,q=2\x1b\\" % self.shown if self.shown else b""
        self.write(b"\x1b[?2026h" + self.words(view) + b"\x1b[%d;1H" % (HEAD + 1) + image + gone + b"\x1b[?2026l")
        self.shown, self.sent = new, time.monotonic()

    def words(self, view):
        back = "\x1b[48;2;%d;%d;%dm" % BACK
        out, room = [f"\x1b[1;1H{back}\x1b[2K "], self.cols - 2
        for text, on in view.header():
            text = clip(text, room)
            room -= sum(map(width, text))
            out.append(("\x1b[1;38;2;240;240;240m" if on else "\x1b[22;38;2;140;140;140m") + text)
        said, keys = view.footer()
        for row in range(HEAD + 1, self.rows - FOOT + 1):
            out.append(f"\x1b[{row};1H{back}\x1b[2K")
        out.append(f"\x1b[{self.rows - 1};1H\x1b[2K \x1b[22;38;2;190;190;186m" + clip(said, self.cols - 2))
        out.append(f"\x1b[{self.rows};1H\x1b[2K \x1b[38;2;130;130;126m" + clip(keys, self.cols - 2) + "\x1b[0m")
        return "".join(out).encode()

    def unlink(self, m):
        try:
            m.unlink()
        except OSError:
            pass

    def reply(self, text):
        """The terminal's answer about a picture: i=<id>;OK, or what went wrong."""
        m = re.match(rb"i=(\d+)[^;]*;(.*)", text)
        if not m:
            return
        self.sent = None
        memory = self.names.pop(int(m[1]), None)
        if m[2] != b"OK" and memory:
            self.unlink(memory)
            self.shared = False                 # send the bytes through the terminal instead
            return True

    def waiting(self):
        if self.sent and time.monotonic() - self.sent > 1:
            self.sent = None
        return self.sent is not None

    # ---- in

    def feed(self, data, view):
        """Act on input. True if the screen has to be drawn again."""
        data, self.held = self.held + data, b""
        cut = CUT_OFF.search(data)
        if cut:
            data, self.held = data[:cut.start()], data[cut.start():]
        dirty = False
        for m in TOKEN.finditer(data):
            if m[1] is not None:
                dirty |= bool(self.reply(m[1]))
            elif m[2]:
                dirty |= self.mouse(int(m[2]), int(m[3]), int(m[4]), m[5] == b"M", view)
            else:
                dirty = True
                if m[8] in ARROWS:
                    view.key(ARROWS[m[8]])
                elif m[9]:
                    view.key("escape")
                elif m[10] in KEYS:
                    view.key(KEYS[m[10]])
                elif m[11]:
                    for c in self.decode(m[11]):
                        view.key(c)
            if view.done:
                break
        return dirty

    def mouse(self, b, x, y, down, view):
        if not self.pixels:                     # the middle of the character cell
            x, y = (x - 0.5) * self.cell[0], (y - 0.5) * self.cell[1]
        y -= HEAD * self.cell[1]
        if b & 64:
            down and b & 3 < 2 and view.wheel(not b & 1)
        elif b & 32:
            return view.move(x, y)
        elif down and b & 3 == 0:
            view.click(x, y)
        else:
            return False
        return True


def run(view, fetch=None, store=None):
    """Show the view until it is closed. fetch() runs in the background; store(result) saves it and returns (projects, notes)."""
    fd, out = sys.stdin.fileno(), sys.stdout.fileno()
    if not os.isatty(fd) or not os.isatty(out):
        sys.exit("ripples needs a terminal; use --text or --json")
    before = termios.tcgetattr(fd)
    rd, wr = os.pipe()
    os.set_blocking(wr, False)
    signal.set_wakeup_fd(wr)
    signal.signal(signal.SIGWINCH, lambda *_: None)
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, lambda *_: sys.exit(3))
    screen, got, worker = None, [], None

    def work():
        try:
            got.append(fetch())
        except Exception as e:
            got.append(e)
        try:
            os.write(wr, b"\0")
        except OSError:
            pass

    try:
        tty.setraw(fd)
        screen = Screen(fd, out)
        if not screen.pictures:
            screen = None
            termios.tcsetattr(fd, termios.TCSADRAIN, before)
            sys.exit("ripples needs a terminal that can show pictures (the kitty graphics protocol), such as Rex, Ghostty, kitty or WezTerm. "
                     "Or use --text.")
        screen.start()
        dirty = True
        while not view.done:
            if view.wants_fetch and fetch and not (worker and worker.is_alive()):
                view.wants_fetch, view.fetching, dirty = False, True, True
                worker = threading.Thread(target=work, daemon=True)
                worker.start()
            if got:
                result = got.pop()
                view.fetching, dirty = False, True
                if isinstance(result, Exception):
                    view.notes = [f"Couldn't fetch: {result}"]
                else:
                    store(result, view)
            dirty |= screen.fit(view)
            if dirty and not screen.waiting():
                screen.draw(view)
                dirty = False
            ready = select.select([fd, rd], [], [], 0.05 if screen.held or dirty else None)[0]
            if rd in ready:
                os.read(rd, 512)
            if fd in ready:
                data = os.read(fd, 65536)
                if not data:
                    return
                dirty |= screen.feed(data, view)
            elif screen.held == b"\x1b":        # nothing followed: it was the Esc key
                screen.held = b""
                view.key("escape")
                dirty = True
    finally:
        try:
            if screen:
                screen.stop()
        except OSError:
            pass
        termios.tcsetattr(fd, termios.TCSADRAIN, before)
