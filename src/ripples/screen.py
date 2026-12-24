"""The terminal: pictures out through the kitty graphics protocol, clicks and keys in. Adapted from inkback."""
import base64, codecs, fcntl, os, re, select, signal, struct, sys, termios, time, tty, zlib
from multiprocessing import shared_memory


TOKEN = re.compile(rb"\x1b_G([^\x1b]*)\x1b\\|\x1b\[<(\d+);(-?\d+);(-?\d+)([Mm])|\x1b[\[O]([0-9;?$]*)([A-Za-z~])|(\x1b)|([\x00-\x1f\x7f])|([^\x00-\x1f\x7f\x1b]+)", re.S)
CUT_OFF = re.compile(rb"\x1b(_[^\x1b]*\x1b?|\[[<0-9;?$]*|O)?$", re.S)       # an escape sequence whose end hasn't arrived yet
KEYS = {b"\r": "enter", b"\n": "enter", b"\x7f": "backspace", b"\x08": "backspace", b"\x03": "quit"}
ARROWS = {b"A": "up", b"B": "down", b"C": "right", b"D": "left"}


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
        self.write(b"\x1b[?1049h\x1b[?25l\x1b[?1003h\x1b[?1006h" + (b"\x1b[?1016h" if self.pixels else b""))

    def stop(self):
        for m in self.names.values():
            self.unlink(m)
        self.write(b"\x1b_Ga=d,d=A,q=2\x1b\\" + (b"\x1b[?1016l" if self.pixels else b"") + b"\x1b[?1006l\x1b[?1003l\x1b[?25h\x1b[?1049l")

    def fit(self, app):
        rows, cols, w, h = struct.unpack("HHHH", fcntl.ioctl(self.out, termios.TIOCGWINSZ, b"\0" * 8))
        cell = (w / cols, h / rows) if w and h else (8, 16)
        size = rows, cols, *cell
        if getattr(self, "size", None) == size:
            return False
        self.size, self.rows, self.cols, self.cell = size, rows, cols, cell
        app.resize(cols, rows, cell)
        return True

    # ---- out

    def draw(self, app):
        canvas = app.draw()
        im = canvas.im
        self.n += 1
        new = 1 + self.n % 2
        head = f"a=T,i={new},p=1,s={im.width},v={im.height},c={self.cols},r={self.rows},z=-1,C=1".encode()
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
        self.write(b"\x1b[?2026h" + canvas.text().encode() + b"\x1b[1;1H" + image + gone + b"\x1b[?2026l")
        self.shown, self.sent = new, time.monotonic()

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

    def feed(self, data, app):
        """Act on input. True if the screen has to be drawn again."""
        data, self.held = self.held + data, b""
        cut = CUT_OFF.search(data)
        if cut:
            data, self.held = data[:cut.start()], data[cut.start():]
        dirty = False
        for m in TOKEN.finditer(data):
            if m[1] is not None:
                dirty |= bool(self.reply(m[1]))
                continue
            if m[2]:
                dirty |= bool(self.mouse(int(m[2]), int(m[3]), int(m[4]), m[5] == b"M", app))
                continue
            dirty = True
            if m[7]:
                if m[7] == b"~":
                    name = {b"5": "pageup", b"6": "pagedown"}.get(m[6])
                else:
                    name = ARROWS.get(m[7])
                if name:
                    app.key(name)
            elif m[8]:
                app.key("escape")
            elif m[9]:
                m[9] in KEYS and app.key(KEYS[m[9]])
            elif m[10]:
                for c in self.decode(m[10]):
                    app.key(c)
            if app.done:
                break
        return dirty

    def mouse(self, b, x, y, down, app):
        if not self.pixels:                     # the middle of the character cell
            x, y = (x - 0.5) * self.cell[0], (y - 0.5) * self.cell[1]
        if b & 64:
            return down and b & 3 < 2 and app.wheel(x, y, not b & 1)
        if b & 32:
            return app.move(x, y)
        return down and b & 3 == 0 and app.press(x, y)


def run(app, wake, tick):
    """Show the picture until it is closed. `tick(app)` takes in news and does what was asked; True means draw again.

    `wake` is a pipe that has something to read when there is news. False if this terminal can't show pictures."""
    fd, out = sys.stdin.fileno(), sys.stdout.fileno()
    before = termios.tcgetattr(fd)
    rd, wr = wake
    os.set_blocking(wr, False)
    signal.set_wakeup_fd(wr)
    signal.signal(signal.SIGWINCH, lambda *_: None)
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, lambda *_: sys.exit(3))
    screen = None
    try:
        tty.setraw(fd)
        screen = Screen(fd, out)
        if not screen.pictures:
            screen = None
            return False
        screen.start()
        dirty = True
        while not app.done:
            dirty |= screen.fit(app)
            dirty |= bool(tick(app))
            if app.done:
                break
            if dirty and not screen.waiting():
                screen.draw(app)
                dirty = False
            ready = select.select([fd, rd], [], [], 0.05 if screen.held or dirty else 5)[0]
            if rd in ready:
                os.read(rd, 512)
            if fd in ready:
                data = os.read(fd, 65536)
                if not data:
                    break
                dirty |= screen.feed(data, app)
            elif screen.held == b"\x1b":        # nothing followed: it was the Esc key
                screen.held = b""
                app.key("escape")
                dirty = True
        return True
    finally:
        signal.set_wakeup_fd(-1)
        try:
            if screen:
                screen.stop()
        except OSError:
            pass
        termios.tcsetattr(fd, termios.TCSADRAIN, before)
