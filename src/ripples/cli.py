"""ripples: did anyone look, install it, or star it?

  ripples                 the picture (fetches first if the numbers are over an hour old)
  ripples init            write a config from your public repositories
  ripples post URL TITLE  mark a post by hand (--date, --project)
  ripples unpost URL      take one off
  ripples fetch           fetch now and say what failed
  ripples notes           what failed last time
  ripples --text          a short summary, for agents (the default when the output isn't a terminal)
  ripples --json          everything recorded
  ripples --demo          invented data, to look around
"""
import argparse, json, os, shlex, shutil, subprocess, sys, textwrap, time, urllib.parse

from . import config, demo, fetch, model
from .net import Failed
from .store import Store
from .view import View

STALE = 3600


def init(argv):
    ap = argparse.ArgumentParser(prog="ripples init", description="Write a first config from your public repositories, using your gh login.")
    ap.add_argument("repos", nargs="*", metavar="owner/name", help="these repositories instead of your most starred")
    ap.add_argument("--print", action="store_true", help="show the config without writing it")
    a = ap.parse_args(argv)
    path = config.config_path()
    if os.path.exists(path) and not a.print:
        sys.exit(f"{path} already exists. Edit it, or run `ripples init --print` to see what would be proposed now.")
    text = config.propose(a.repos)
    if a.print:
        print(text, end="")
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x") as f:
        f.write(text)
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if editor and sys.stdin.isatty() and sys.stdout.isatty():
        subprocess.run([*shlex.split(editor), path])
    else:
        print(text)
    print(f"Wrote {path}. Run `ripples` to fetch and look.")


def first_time():
    """Opened with a key before there is a config: offer to make one, and stay until any problem has been read."""
    wide = min(90, shutil.get_terminal_size().columns - 2)
    print("\nripples has nothing to follow yet.\n")
    print(textwrap.fill("It can list your public GitHub repositories with gh, and look up their packages on npm, PyPI, crates.io and Packagist. "
                        "After that, opening it also searches Hacker News, Lobsters and Stack Overflow for links to them.", wide) + "\n")
    try:
        if input("Set it up now? [Y/n] ").strip().lower() not in ("", "y", "yes"):
            sys.exit(0)
        print("\nLooking...")
        init([])
        input("\nPress Enter to fetch your numbers. ")
    except EOFError:
        sys.exit(0)
    except (config.Bad, Failed) as e:
        print(f"\n{e}")
        input("\nPress Enter to close. ")
        sys.exit(1)


def post(argv):
    ap = argparse.ArgumentParser(prog="ripples post", description="Mark a post on the time axis.")
    ap.add_argument("url")
    ap.add_argument("title")
    ap.add_argument("--date", help="when it went out, such as 2026-05-01 or 2026-05-01T21:00-07:00 (default: now)")
    ap.add_argument("--project", default="", help="which project it is about (default: all of them)")
    a = ap.parse_args(argv)
    if urllib.parse.urlsplit(a.url).scheme not in ("http", "https"):
        sys.exit("The URL has to start with http:// or https://")
    try:
        when = model.utc_time(a.date) if a.date else model.utc_time(model.dt.datetime.now(model.dt.timezone.utc).isoformat())
    except ValueError:
        sys.exit("I can't read that date. Use 2026-05-01 or 2026-05-01T21:00-07:00.")
    if a.project:
        names, _ = config.load()
        if a.project not in names:
            sys.exit(f"There is no project called {a.project}. You have: {', '.join(names)}")
    host = urllib.parse.urlsplit(a.url).netloc.lower().removeprefix("www.")
    source = {"news.ycombinator.com": "hackernews", "lobste.rs": "lobsters", "dev.to": "devto"}.get(host, host)
    store = Store(config.db_path())
    store.add(a.project, [model.Post(source, a.title, a.url, when)], by_hand=True)
    print(f"Marked {when[:10]} (UTC): {a.title}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv[:1] == ["init"]:
            return init(argv[1:])
        if argv[:1] == ["post"]:
            return post(argv[1:])
        if argv[:1] == ["unpost"]:
            if len(argv) != 2:
                sys.exit("usage: ripples unpost URL")
            print("Removed" if Store(config.db_path()).remove_post(argv[1]) else "No post with that URL")
            return
        return show(argv)
    except (config.Bad, Failed) as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)


def show(argv):
    ap = argparse.ArgumentParser(prog="ripples", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", choices=["fetch", "notes"])
    ap.add_argument("--json", action="store_true", help="everything recorded, as JSON")
    ap.add_argument("--text", action="store_true", help="a short summary")
    ap.add_argument("--no-fetch", action="store_true", help="only show what is already recorded")
    ap.add_argument("--demo", action="store_true", help="invented data")
    ap.add_argument("--png", metavar="FILE", help="save the picture instead of showing it")
    ap.add_argument("--size", default="1440x900", help="for --png, in pixels (default 1440x900)")
    ap.add_argument("--scale", type=float, default=1.5, help="for --png (default 1.5)")
    ap.add_argument("--project", help="for --png and the picture: start on this project")
    a = ap.parse_args(argv)
    store = None
    if a.demo:
        projects, today, notes, fetched, jobs = demo.projects(), demo.TODAY, [], None, []
    else:
        if not (a.text or a.json or a.png or a.command or os.path.exists(config.config_path())) and sys.stdin.isatty() and sys.stdout.isatty():
            first_time()
        names, jobs = config.load()
        store = Store(config.db_path())
        today = model.utc_day(time.time())
        fetched = store.get("fetched")
        notes = store.get("notes", [])
        if a.command == "notes":
            print("\n".join(notes) or "Nothing failed last time.")
            return
        plain = a.text or a.json or a.command == "fetch" or a.png or not sys.stdout.isatty()
        if a.command == "fetch" or plain and not a.no_fetch and time.time() - (fetched or 0) > STALE:
            notes, fetched = fetch.refresh(store, jobs), time.time()
        projects = store.projects(names)
        if a.command == "fetch":
            print("\n".join(notes) if notes else "Fetched everything.")
            return
    if a.json:
        print(json.dumps(model.as_dict(projects, today, notes), indent=1))
        return
    if a.text or not a.png and not sys.stdout.isatty():
        print(model.as_text(projects, today, notes))
        return

    seen = store.get("seen", {}) if store else {}
    view = View(projects, today, notes, model.since(projects, seen), fetched, can_fetch=not a.demo,
                open_url=lambda url: urllib.parse.urlsplit(url).scheme in ("http", "https") and
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", url],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    if a.project:
        found = [i for i, p in enumerate(projects) if p.name == a.project]
        if not found:
            sys.exit(f"There is no project called {a.project}")
        view.chosen, view.open = found[0], True
    if a.png:
        w, h = map(int, a.size.split("x"))
        view.resize(w, h, a.scale)
        view.draw().save(a.png)
        return

    from . import screen
    view.wants_fetch = bool(store) and not a.no_fetch and time.time() - (fetched or 0) > STALE

    def save(result, view):
        got, view.notes = result
        for project, items in got:
            store.add(project, items)
        view.fetched = time.time()
        store.set("fetched", view.fetched)
        store.set("notes", view.notes)
        view.projects = store.projects([p.name for p in projects])
        view.news = model.since(view.projects, seen)
        view.hover = None

    screen.run(view, fetch=(lambda: fetch.fetch(jobs)) if store else None, store=save)
    if store and any(p.series or p.posts for p in view.projects):
        store.set("seen", model.snapshot(view.projects))
