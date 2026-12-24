"""Ask every configured source, one request at a time per service, and never let one hold up the rest."""
import threading, time

from . import sources
from .net import Failed, Net, RateLimited

DEADLINE = 40       # seconds for one thing from one source


def attempt(job, net, deadline):
    """Run one source function in a thread that can be abandoned."""
    got = {}

    def go():
        try:
            got["items"] = sources.load(job.source)(job.settings, net)
        except Exception as e:      # a source that breaks is a note, not a crash
            got["error"] = e

    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(deadline)
    if t.is_alive():
        return None, Failed(f"no answer in {deadline:.0f}s")
    return got.get("items"), got.get("error")


def fetch(jobs, today=None, deadline=DEADLINE, net=None):
    """[(project, items)] and the notes to show. A job has a project, a source and its settings."""
    net = net or Net(today)
    out, groups = [], {}
    for job in jobs:
        groups.setdefault(job.source, []).append(job)

    def work(source, mine):
        for job in mine:
            items, error = attempt(job, net, deadline)
            if error:
                why = str(error) if isinstance(error, Failed) else f"unexpected answer ({type(error).__name__}: {error})"
                net.note(f"{source} {job.label}: {why}")
                if isinstance(error, RateLimited):
                    break
            else:
                out.append((job.project, list(items)))

    threads = [threading.Thread(target=work, args=g, daemon=True) for g in groups.items()]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out, sorted(set(net.notes))


def refresh(store, jobs, **kwargs):
    got, notes = fetch(jobs, **kwargs)
    for project, items in got:
        store.add(project, items)
    store.set("fetched", time.time())
    store.set("notes", notes)
    return notes
