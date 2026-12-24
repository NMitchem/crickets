-- Rex plugin: adds "Crickets" to the command palette.
--
--   require("plugins.crickets").setup{ key = "cmd+shift+l" }
--
-- Options:
--   key      a key that opens it (default: none)
--   ratio    the share of the pane it takes, from 0 to 1 (default: 0.6)
--   command  how to run crickets, if it isn't on your shell's PATH (default: "crickets")
local M = {}

function M.setup(opts)
  opts = opts or {}

  rex.action{
    name        = "crickets",
    title       = "Crickets",
    description = "Visits, installs and stars for your projects, with your posts marked",
    category    = "Tools",
    keywords    = "stats downloads stars launch traffic hacker news",
    run         = function(ctx)
      local result, err = rex.session.new_split{
        anchor_id = ctx.block_id,
        direction = "horizontal",
        side      = "after",
        ratio     = 1 - (opts.ratio or 0.6),
        focus     = true,
        layout    = rex.layout.block{
          flavor  = "com.superlogical.terminal.shell",
          label   = "Crickets",
          options = { command = { opts.command or "crickets" } },
        },
      }
      if not result then error(err, 0) end
    end,
  }

  if opts.key then rex.bind(opts.key, "crickets") end
end

return M
