# crickets: the details

Did anyone look, install it, or star it? crickets puts your launch numbers on one screen.

![Invented launch numbers: three big totals, a chart where every small square is one visit in its project's color, with posts marked on it, and a table with each project's trend and numbers](../assets/demo.png)

*Invented numbers: `crickets --demo`.*

- **Every square is one real visit**, download or star, in the color of its project. With very many, a square stands for a few,
  and it says so.
- **Your posts are marked on the same days**, so you see the post, then the visits. It says what came *after* a post, not what the
  post caused.
- **The table says the same in words and numbers:** "14 a day now, up from 5".
- **Below it, where people came from and what they opened.**

**Point** at a day or a project, and everything else on the screen follows. **Click** a project to go in, a big number to switch
the chart to it, and "All projects" to come back.

## Install

```sh
brew install uv
uv tool install git+https://github.com/NMitchem/crickets
```

The picture needs a terminal that can show pictures. I use it in [Rex](https://www.superlogical.com/rex). Ghostty, kitty and
WezTerm have the same graphics protocol, but I haven't tested them. `--text` and `--json` work anywhere.

## Set up

```sh
crickets               # the first time: press Enter to follow your GitHub repositories (needs gh)
crickets init          # or have it propose a config with packages too, and edit it
```

`init` adds an npm, PyPI, crates.io or Packagist package only if the published package links back to your repository.

It fetches only when you run it: on open if the numbers are over an hour old, and when you press `r`. Nothing runs in the
background or on a schedule. **GitHub keeps traffic for 14 days**, so run it at least that often or those days are gone.

```sh
crickets post URL "Title"      # a post it can't find itself (--date, --project)
crickets unpost URL
crickets --text                # a short summary for your agent
crickets --json                # every number, day and post
crickets notes                 # what failed last time
```

In Rex, for a palette action and a key:

```sh
git clone https://github.com/NMitchem/crickets ~/.config/rex/plugins/crickets
```

```lua
-- ~/.config/rex/init.lua, then run: rex config reload
require("plugins.crickets").setup{ key = "cmd+shift+l" }
```

## The config

`~/.config/crickets/config.toml`. One `[[project]]` per thing; each source takes a name, a list of names, or a table.

```toml
[[project]]
name = "tidepool"
github = "example/tidepool"
pypi = "tidepool"
npm = ["tidepool", "tidepool-cli"]
urls = ["https://tidepool.example"]     # also searched for posts
```

Hacker News, Lobsters and Stack Overflow are searched for the repository and `urls` with no setup (`talk = false` stops it).

| Source | Write | You get |
| --- | --- | --- |
| `github` | `owner/name` | stars by day, views, clones, referrers, popular pages, release downloads, forks |
| `npm` | package | downloads a day, a year back |
| `pypi` | package | downloads a day without mirrors, 180 days back |
| `crates` | crate | downloads a day, 90 days back; total |
| `homebrew` | core formula | installs, last 30 and 365 days |
| `docker` | `user/image` | pulls, stars |
| `rubygems`, `nuget`, `hex` | package | total downloads (`hex` also 90 days) |
| `packagist` | `vendor/package` | downloads, dependents, favourites |
| `conda` | `channel/package` | total downloads |
| `vscode`, `openvsx` | `publisher.name` | installs or downloads, ratings |
| `jetbrains` | plugin number | downloads |
| `firefox` | add-on slug | weekly downloads, daily users, ratings |
| `huggingface` | `owner/model` | downloads, likes |
| `dependents` | `npm/x`, `cargo/x`, `pypi/x` | how many packages depend on it |
| `appstore` | app id (and `country`) | rating, number of ratings |
| `discord` | invite code | members |
| `hackernews` | `{url = "site/path"}` | stories linking there, front page position |
| `lobsters` | username, or `{url = …}` | stories |
| `devto` | username | articles, reactions, comments |
| `stackoverflow` | `{url = …}` | questions linking there |

### With a key

Off until you add them. A key is read from an environment variable (`key_env`) or the macOS keychain (`key_keychain`, the
item's service name). It is never written to a file, printed or put in `--json`.

```toml
[[project.grafana]]
url = "https://grafana.example.com"
datasource = "the data source uid"
query = 'sum(increase(signups_total[1d]))'
label = "sign-ups"
kind = "count"                    # count: a number per day. gauge: a level.
key_env = "GRAFANA_TOKEN"         # leave out for anonymous access

[[project.plausible]]
name = "tidepool.example"
key_env = "PLAUSIBLE_KEY"

[[project.umami]]
name = "website-id"
key_keychain = "umami"            # add url = "https://…" if you host it yourself

[[project]]
name = "site"
vercel = "vercel-project-name"    # uses your vercel login
```

Grafana takes any Prometheus or Loki query, so any number you have can be a line on the chart. crickets asks for one point per day.

## What the numbers are worth

- **npm, PyPI, crates.io, other download counts and clones are not people.** CI, bots and mirrors are in them. They are
  labelled that way.
- A day that wasn't recorded is left blank, never drawn as zero. A total's change for a day needs that day and the one before.
- Days are UTC, as the registries count them. Today's bar is faded because the day isn't over.
- "Three days after" means the post's day and the next two, against the three before. It appears only when all six are recorded.
- Registries that only give a total get a chart from your second day of fetching.
- GitHub lists who starred a repository only to people with access to it. For other repositories you get the total.

## Add a source

One file in `src/crickets/sources/`. The file's name is the config key.

```python
"""All-time downloads of a thing."""
from ..model import Row
from ..net import q


def fetch(s, net):
    name = s["name"]                                    # s is the config entry
    got = net.get(f"https://registry.example/api/{q(name)}")
    return [Row("myregistry", name, "downloads_total", net.today, got["downloads"])]
```

Return `Row(source, thing, metric, date, value)` and `Post(source, title, url, date, points, comments)`. The metric names
and whether each is a daily count, a total or a rolling figure are in `model.METRICS`; `count:label` and `gauge:label` work
without adding one. Errors and time limits are handled for you.

## Not included

App Store Connect (sales and downloads), Search Console, Medium (no usable API), Reddit, Bluesky and X. Lobsters has no
search by URL, so a link is found only while it is among the newest for its domain: add older ones with `crickets post`.

## Tested how

Every no-key source and Grafana (against play.grafana.org) answered real requests for well-known packages. GitHub's traffic
shapes are checked against invented responses and the live API's field names. **Plausible, Umami and Vercel are written
from documented response shapes and have not been run against a real account.**

## Something bigger

[velocirepo](https://github.com/posit-dev/velocirepo) collects GitHub, PyPI, CRAN, Homebrew, Plausible, Open VSX and
YouTube numbers into files you can query with SQL. Use it if you want the data for your own analysis, or need CRAN or
YouTube. crickets is for looking at it, with posts on the same axis.

MIT license.
