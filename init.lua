-- Rex plugin: adds "Ripples" to the command palette.
--
--   require("plugins.ripples").setup{ key = "cmd+shift+l" }
--
-- Options:
--   key      a key that opens it (default: none)
--   ratio    the share of the pane it takes, from 0 to 1 (default: 0.6)
--   command  how to run ripples, if it isn't on your shell's PATH (default: "ripples")
local M = {}

function M.setup(opts)
  opts = opts or {}

  rex.action{
    name        = "ripples",
    title       = "Ripples",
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
          label   = "Ripples",
          options = { command = { opts.command or "ripples" } },
        },
      }
      if not result then error(err, 0) end
    end,
  }

  if opts.key then rex.bind(opts.key, "ripples") end
end

return M
