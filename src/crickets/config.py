"""The config file, and `crickets init`, which writes a first one from your public repositories."""
import base64, json, os, re, tomllib, urllib.parse
from typing import NamedTuple

from . import sources
from .net import Failed, Net, NotFound, q

TALK = ("hackernews", "lobsters", "stackoverflow")       # searched for every project's links, with no setup


class Job(NamedTuple):
    project: str
    source: str
    settings: dict

    @property
    def label(self):
        return str(self.settings.get("name") or self.settings.get("label") or self.settings.get("url") or "")


class Bad(Exception):
    pass


def home(kind):
    """The config or data folder. $CRICKETS_HOME moves both, which keeps tests away from the real ones."""
    if os.environ.get("CRICKETS_HOME"):
        return os.environ["CRICKETS_HOME"]
    env, default = {"config": ("XDG_CONFIG_HOME", "~/.config"), "data": ("XDG_DATA_HOME", "~/.local/share")}[kind]
    return os.path.join(os.environ.get(env) or os.path.expanduser(default), "crickets")


def config_path():
    return os.path.join(home("config"), "config.toml")


def db_path():
    return os.path.join(home("data"), "crickets.db")


def load(path=None):
    path = path or config_path()
    try:
        with open(path, "rb") as f:
            return parse(tomllib.load(f))
    except FileNotFoundError:
        raise Bad(f"No config yet. Run `crickets init` to make one at {path}, or `crickets --demo` to look around.")
    except tomllib.TOMLDecodeError as e:
        raise Bad(f"{path}: {e}")


def parse(data):
    """(project names, jobs) from the config."""
    names, jobs = [], []
    known = sources.names()
    for p in data.get("project", []):
        name = p.get("name")
        if not name:
            raise Bad("every [[project]] needs a name")
        names.append(name)
        links = list(p.get("urls", []))
        for key, value in p.items():
            if key in ("name", "urls", "talk"):
                continue
            if key not in known:
                raise Bad(f"{name}: there is no source called {key!r}. The sources are: {', '.join(known)}")
            for v in value if isinstance(value, list) else [value]:
                settings = v if isinstance(v, dict) else {"name": str(v)}
                jobs.append(Job(name, key, settings))
                if key == "github":
                    links.append("github.com/" + settings["name"])
        if p.get("talk", True):
            for link in links:
                link = re.sub(r"^https?://(www\.)?", "", link).rstrip("/")
                for source in TALK:
                    if source not in p:
                        jobs.append(Job(name, source, {"url": link}))
    return names, jobs


# ---- init

SAFE = re.compile(r"^(@[\w.-]+/)?[\w.-]+(/[\w.-]+)?$")


def repo_of(url):
    """owner/name, lowercased, if a URL points into a GitHub repository."""
    m = re.search(r"github\.com[/:]+([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/#?].*)?$", url or "")
    return f"{m[1]}/{m[2]}".lower() if m else None


def contents(net, repo, file):
    r = net.run(["gh", "api", f"repos/{repo}/contents/{file}"], check=False)
    if r.returncode:
        return None
    try:
        return base64.b64decode(json.loads(r.stdout)["content"]).decode("utf-8", "replace")
    except (ValueError, KeyError, TypeError):
        return None


def manifest_names(net, repo):
    """(source, package name) for the manifests at the top of a repository."""
    out = []
    for file, source, pick in (
            ("package.json", "npm", lambda t: None if json.loads(t).get("private") else json.loads(t).get("name")),
            ("pyproject.toml", "pypi", lambda t: tomllib.loads(t).get("project", {}).get("name")),
            ("Cargo.toml", "crates", lambda t: tomllib.loads(t).get("package", {}).get("name")),
            ("composer.json", "packagist", lambda t: json.loads(t).get("name"))):
        text = contents(net, repo, file)
        if not text:
            continue
        try:
            name = pick(text)
        except (ValueError, AttributeError):
            continue
        if isinstance(name, str) and SAFE.match(name):
            out.append((source, name))
    return out


def links_back(net, source, name, repo):
    """True if the registry's page for this package points at this repository, False if not, None if there is no such package."""
    try:
        if source == "npm":
            d = net.get(f"https://registry.npmjs.org/{q(name, '@')}/latest")
            r = d.get("repository")
            links = [r.get("url") if isinstance(r, dict) else r, d.get("homepage")]
        elif source == "pypi":
            d = net.get(f"https://pypi.org/pypi/{q(name)}/json")["info"]
            links = [d.get("home_page"), *(d.get("project_urls") or {}).values()]
        elif source == "crates":
            d = net.get(f"https://crates.io/api/v1/crates/{q(name)}")["crate"]
            links = [d.get("repository"), d.get("homepage")]
        else:
            links = [net.get(f"https://packagist.org/packages/{q(name, '/')}.json")["package"].get("repository")]
    except NotFound:
        return None
    return repo.lower() in [repo_of(x) for x in links if isinstance(x, str)]


def my_repos(net, limit=8):
    r = net.run(["gh", "repo", "list", "--source", "--visibility", "public", "--no-archived", "--limit", "100",
                 "--json", "nameWithOwner,stargazerCount,pushedAt,homepageUrl"], timeout=40)
    got = sorted(json.loads(r.stdout), key=lambda x: (x["stargazerCount"], x["pushedAt"]), reverse=True)
    return got[:limit], len(got)


def propose(repos=(), net=None, only_github=False):
    """The text of a first config. With only_github, nothing but GitHub is asked, now or later."""
    net = net or Net()
    if repos:
        if not all(re.fullmatch(r"[\w-]+/[\w.-]+", r) for r in repos):
            raise Bad("give repositories as owner/name")
        found, total = [], len(repos)
        for repo in repos:
            r = net.run(["gh", "api", f"repos/{repo}", "--jq", ".homepage // \"\""], check=False)
            found.append({"nameWithOwner": repo, "homepageUrl": r.stdout.strip() if r.returncode == 0 else ""})
    else:
        found, total = my_repos(net)
    out = ["# crickets: one [[project]] for each thing you want to follow. Delete what you don't want.",
           "# The README lists every source. Keys are never written here: name an environment variable or a keychain item."]
    if total > len(found):
        out.append(f"# These are the {len(found)} most starred of your {total} public repositories.")
    for r in found:
        repo = r["nameWithOwner"]
        out += ["", "[[project]]", f"name = {json.dumps(repo.split('/')[1])}", f"github = {json.dumps(repo)}"]
        page = r.get("homepageUrl") or ""
        if urllib.parse.urlsplit(page).netloc and repo_of(page) != repo.lower():
            host = urllib.parse.urlsplit(page).netloc.lower()
            if not re.search(r"(npmjs\.com|pypi\.org|crates\.io|packagist\.org)$", host):
                out.append(f"urls = [{json.dumps(page)}]")
        if only_github:
            out.append("talk = false        # delete this line to search Hacker News, Lobsters and Stack Overflow for links to it")
            continue
        for source, name in manifest_names(net, repo):
            try:
                ok = links_back(net, source, name, repo)
            except Failed as e:
                out.append(f"# {source} = {json.dumps(name)}   # couldn't check: {e}")
                continue
            if ok:
                out.append(f"{source} = {json.dumps(name)}")
            elif ok is False:
                out.append(f"# {source} = {json.dumps(name)}   # the published package doesn't link to this repository; is it yours?")
    return "\n".join(out) + "\n"
