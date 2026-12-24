"""The only way a source reaches the outside: HTTP, a command, and secrets that never get printed."""
import json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

from .model import utc_day

AGENT = "crickets/0.1"
TIMEOUT = 15


class Failed(Exception):
    pass


class NotFound(Failed):
    pass


class RateLimited(Failed):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def q(text, safe=""):
    return urllib.parse.quote(str(text), safe=safe)


class Net:
    def __init__(self, today=None):
        self.today = today or utc_day(time.time())
        self.secrets, self.notes = set(), []

    def note(self, message):
        self.notes.append(self.redact(message))

    def redact(self, text):
        for s in sorted(self.secrets, key=len, reverse=True):
            text = text.replace(s, "[secret]")
        return text

    def secret(self, settings, name="key"):
        """The value of $<key_env>, or the macOS keychain item <key_keychain>. None if the config names neither."""
        env, chain = settings.get(f"{name}_env"), settings.get(f"{name}_keychain")
        got = os.environ.get(env, "") if env else ""
        if not got and chain and sys.platform == "darwin":
            r = self.run(["security", "find-generic-password", "-s", chain, "-w"], check=False)
            got = r.stdout.strip() if r.returncode == 0 else ""
        if not got:
            if env or chain:
                raise Failed("no secret found in " + " or ".join(filter(None, [env and f"${env}", chain and f"keychain item {chain}"])))
            return None
        self.secrets.add(got)
        return got

    def run(self, args, check=True, timeout=TIMEOUT):
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        except FileNotFoundError:
            raise Failed(f"the {args[0]} command isn't installed")
        except subprocess.TimeoutExpired:
            raise Failed(f"{args[0]} gave no answer in {timeout}s")
        if check and r.returncode:
            raise Failed(self.redact((r.stderr or r.stdout).strip().splitlines()[-1][:160] if (r.stderr or r.stdout).strip() else f"{args[0]} failed"))
        return r

    def open(self, url, data=None, headers=None, private=False):
        req = urllib.request.Request(url, data=data, headers={"User-Agent": AGENT, "Accept": "application/json", **(headers or {})})
        # a request carrying a key never follows a redirect, which could take the key somewhere else
        opener = urllib.request.build_opener(NoRedirect) if private else urllib.request.build_opener()
        with opener.open(req, timeout=TIMEOUT) as r:
            return r.read(20_000_000)

    def get(self, url, headers=None, body=None, private=False):
        """The JSON at a URL. A body makes it a POST."""
        data = None
        headers = dict(headers or {})
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        host = urllib.parse.urlsplit(url).netloc.rsplit("@", 1)[-1]
        try:
            return json.loads(self.open(url, data, headers, private))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound("not found")
            if e.code == 429 or e.code == 403 and e.headers and e.headers.get("X-RateLimit-Remaining") == "0":
                raise RateLimited(f"{host} says slow down; try again later")
            if e.code in (401, 403):
                raise Failed(f"{host} refused access ({e.code})")
            raise Failed(f"{host} answered {e.code}")
        except ValueError:
            raise Failed(f"{host} sent something that isn't JSON")
        except (OSError, urllib.error.URLError) as e:
            raise Failed(self.redact(f"couldn't reach {host}: {getattr(e, 'reason', e)}"))
