-- What the Neovim viewer tells the watcher of the reviewer's focus (PUT /api/focus, viewer guide
-- 3.9): the file of the current window, or none, for the time per file. As the browser's web/focus.js:
-- none when Neovim loses the focus, or after opts.idle_ms with no key; the file again on the next key.
local M = {}

local GROUP = "difftate_focus"
local KEYS = vim.api.nvim_create_namespace(GROUP) -- what vim.on_key listens with
local NEVER = {} -- what was sent before the first report

--- Start reporting: file_here() is the file the reviewer has open now (nil: none), or (nil, true) to
--- keep the one before (a float over the file); send(file or nil) is called each time that changes.
--- Returns stop(), which reports none and ends it.
function M.start(file_here, send, idle_ms)
  -- present: the reviewer is in Neovim and not idle
  local file, sent, present, stopped = nil, NEVER, true, false
  local idle, idle_over = vim.uv.new_timer(), nil
  local function report()
    local now = present and file or nil
    if now == sent then
      return
    end
    sent = now
    send(now)
  end
  local function leave()
    if stopped then
      return
    end
    present = false
    idle:stop()
    report()
  end
  local function active()
    if stopped then
      return -- scheduled before stop()
    end
    present = true
    idle:stop()
    idle:start(idle_ms, 0, idle_over)
    report()
  end
  idle_over = vim.schedule_wrap(leave)
  local function follow()
    local now, keep = file_here()
    if not (stopped or keep) then
      file = now
      report()
    end
  end
  local group = vim.api.nvim_create_augroup(GROUP, { clear = true })
  -- On the next turn of the main loop: a window that opens is entered before its opener has set it up
  vim.api.nvim_create_autocmd({ "BufEnter", "WinEnter" }, { group = group, callback = function()
    vim.schedule(follow)
  end })
  vim.api.nvim_create_autocmd("FocusLost", { group = group, callback = leave })
  -- Only keys the reviewer typed, not ones a mapping or a plugin feeds. In on_key Neovim's state can't
  -- change: the report waits for the main loop.
  vim.on_key(function(_, typed)
    if typed ~= "" then
      vim.schedule(active)
    end
  end, KEYS)
  file = file_here()
  active()
  return function()
    stopped = true
    vim.on_key(nil, KEYS)
    vim.api.nvim_del_augroup_by_id(group)
    idle:stop()
    idle:close()
    file = nil
    report()
  end
end

return M
