# ripples

Did anyone look, install it, or star it? Your launch numbers on one screen. A tool for
[Rex](https://www.superlogical.com/rex).

![Invented launch numbers: three big totals, a chart where every small square is one visit in its project's color, with posts marked on it, and a table with each project's trend and numbers](assets/demo.png)

Every square is one real visit, download or star, and your posts are marked on the same days. Point at a day or a project and
the rest follows. Click a project to go in.

## Install

```sh
brew install uv
uv tool install git+https://github.com/NMitchem/ripples
ripples --demo
```

Then run `ripples` and press Enter to follow your GitHub repositories (needs `gh`). It also reads npm, PyPI, crates.io,
Homebrew, Docker Hub, Hacker News, Grafana, Plausible and [more](docs/details.md#the-config).

## In Rex

```sh
git clone https://github.com/NMitchem/ripples ~/.config/rex/plugins/ripples
```

```lua
-- ~/.config/rex/init.lua, then run: rex config reload
require("plugins.ripples").setup{ key = "cmd+shift+l" }
```

With [Amber](https://github.com/rawnly/amber): `{ "NMitchem/ripples", opts = { key = "cmd+shift+l" } }`

GitHub keeps traffic for 14 days, so open it at least that often. Downloads include bots and CI. Settings, sources and limits:
[docs/details.md](docs/details.md).

MIT license.
