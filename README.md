# crickets

You launched. Did anyone notice? See if anyone is using your open source projects: visits, stars and downloads on one
screen. In your terminal, with a key for [Rex](https://www.superlogical.com/rex).

![Invented launch numbers: three big totals, a chart where every small square is one visit in its project's color, with posts marked on it, and a table with each project's trend and numbers](assets/demo.gif)

GitHub dashboards stop at GitHub. crickets puts everything in one picture:

- **Every source:** GitHub, npm, PyPI, crates.io, Homebrew, Docker Hub, Grafana, Plausible and [more](docs/details.md#the-config).
- **What came after your post.** Hacker News and other posts are marked on the same days.
- **Every square is one real visit,** download or star. Point at a day or a project and the rest follows.
- **No server to run.** It fetches when you open it.

## Install

```sh
brew install nmitchem/tap/crickets
crickets --demo
```

Then run `crickets` and press Enter to follow your GitHub repositories (needs `gh`).

Or with [uv](https://docs.astral.sh/uv), much quicker on an Intel Mac: `uv tool install git+https://github.com/NMitchem/crickets`

Or tell Claude Code: *Install github.com/NMitchem/crickets and set it up for my repositories.*

## In Rex

```sh
git clone https://github.com/NMitchem/crickets ~/.config/rex/plugins/crickets
```

```lua
-- ~/.config/rex/init.lua, then run: rex config reload
require("plugins.crickets").setup{ key = "cmd+shift+l" }
```

With [Amber](https://github.com/rawnly/amber): `{ "NMitchem/crickets", opts = { key = "cmd+shift+l" } }`

GitHub keeps traffic for 14 days, so open it at least that often. Downloads include bots and CI. Settings, sources and limits:
[docs/details.md](docs/details.md).

MIT license.
